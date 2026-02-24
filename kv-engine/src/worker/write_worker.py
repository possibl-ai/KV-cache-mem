from __future__ import annotations

import asyncio
import json
import os
import uuid
from datetime import datetime, timezone

import numpy as np
import structlog
from google.cloud import pubsub_v1

from src.memory.store import MemoryNode, MemoryStore
from src.memory.faiss_sidecar import FAISSSidecar
from src.inference.client import VLLMClient
from src.worker.compression import TopicExtractor, SeedGenerator, _extract_chunks

log = structlog.get_logger(__name__)


class WriteWorker:
    """Pub/Sub consumer that compresses breadcrumb exchanges into memory nodes.

    Receives breadcrumb-created events, runs topic extraction + seed generation,
    and persists updated memory nodes with single information-prioritized seeds.
    """

    def __init__(
        self,
        project_id: str,
        subscription_name: str,
        vllm_url: str,
        gcs_bucket: str,
        faiss_sidecar: FAISSSidecar,
    ) -> None:
        self._project_id = project_id
        self._subscription_name = subscription_name
        self._subscriber = pubsub_v1.SubscriberClient()
        self._subscription_path = self._subscriber.subscription_path(
            project_id, subscription_name
        )

        self._vllm = VLLMClient(vllm_url)
        self._store = MemoryStore(gcs_bucket)
        self._faiss = faiss_sidecar
        self._topic_extractor = TopicExtractor()
        self._seed_generator = SeedGenerator(vllm_url)

        log.info(
            "write_worker_init",
            project=project_id,
            subscription=subscription_name,
            bucket=gcs_bucket,
        )

    def run(self) -> None:
        """Blocking entry point -- subscribes to Pub/Sub and processes messages."""
        log.info("write_worker_starting", subscription=self._subscription_path)

        future = self._subscriber.subscribe(
            self._subscription_path,
            callback=self._on_message,
        )

        try:
            future.result()
        except KeyboardInterrupt:
            log.info("write_worker_shutting_down")
            future.cancel()
            future.result()

    def _on_message(self, message: pubsub_v1.subscriber.message.Message) -> None:
        """Synchronous Pub/Sub callback -- bridges into the async processor."""
        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(self.process_message(message))
        except Exception:
            log.exception("process_message_failed", message_id=message.message_id)
            message.nack()
        finally:
            loop.close()

    async def process_message(self, message) -> None:
        """Parse a breadcrumb event and update all affected memory nodes."""
        payload = json.loads(message.data.decode("utf-8"))

        agent_id: str = payload["agent_id"]
        tenant_id: str = payload["tenant_id"]
        user_id: str = payload.get("user_id", "")
        breadcrumb_id: str = payload.get("breadcrumb_id", message.message_id)

        response_meta: dict = payload.get("response_meta", {})
        exchange_text: str = response_meta.get("content", "")

        log.info(
            "processing_breadcrumb",
            agent_id=agent_id,
            tenant_id=tenant_id,
            breadcrumb_id=breadcrumb_id,
        )

        embeddings = await self._vllm.embed([exchange_text])
        exchange_embedding: list[float] = embeddings[0]

        scope = "user" if user_id else "tenant"
        scope_id = f"{tenant_id}/{user_id}" if user_id else tenant_id

        existing_nodes = await self._store.list_memories(
            scope=scope, scope_id=scope_id, agent_id=agent_id
        )

        topics = self._topic_extractor.identify_topics(
            response_meta=response_meta,
            exchange_text=exchange_text,
            exchange_embedding=exchange_embedding,
            existing_nodes=existing_nodes,
        )

        for topic_info in topics:
            node = await self.find_or_create_memory_node(
                tenant_id=tenant_id,
                agent_id=agent_id,
                topic=topic_info,
                scope=scope,
                scope_id=scope_id,
                exchange_embedding=exchange_embedding,
            )
            await self.update_node(
                node=node,
                new_exchange_text=exchange_text,
                breadcrumb_ids=[breadcrumb_id],
            )

        message.ack()
        log.info(
            "breadcrumb_processed",
            agent_id=agent_id,
            breadcrumb_id=breadcrumb_id,
            topics_updated=len(topics),
        )

    async def find_or_create_memory_node(
        self,
        tenant_id: str,
        agent_id: str,
        topic: dict,
        scope: str,
        scope_id: str,
        exchange_embedding: list[float],
    ) -> MemoryNode:
        """Return an existing node that matches the topic, or create a new one."""
        if topic.get("existing_node") is not None:
            return topic["existing_node"]

        results = self._faiss.search(
            scopes=[(scope, scope_id)],
            agent_id=agent_id,
            query_vectors=[exchange_embedding],
            k=5,
        )

        for result in results:
            if result.distance >= 0.7:
                try:
                    return await self._store.load(
                        memory_id=result.memory_id,
                        scope=scope,
                        scope_id=scope_id,
                        agent_id=agent_id,
                    )
                except Exception:
                    log.warning("failed_loading_candidate", memory_id=result.memory_id)

        node = MemoryNode(
            memory_id=str(uuid.uuid4()),
            scope=scope,
            scope_id=scope_id,
            agent_id=agent_id,
            topic_id=topic["topic_id"],
            topic_label=topic["topic_label"],
            parent_topic_id=None,
            seed="",
            seed_tokens=0,
            embedding=exchange_embedding,
            source_breadcrumbs=[],
        )

        log.info("memory_node_created", memory_id=node.memory_id, topic=node.topic_label)
        return node

    async def update_node(
        self,
        node: MemoryNode,
        new_exchange_text: str,
        breadcrumb_ids: list[str],
    ) -> None:
        """Compress the new exchange into the node's seed and persist everything."""
        old_key_chunks = _extract_chunks(node.seed, 3)

        new_seed = await self._seed_generator.generate_seed(
            topic_label=node.topic_label,
            existing_seed=node.seed or None,
            new_exchange=new_exchange_text,
        )

        node.seed = new_seed
        node.seed_tokens = len(new_seed.split())
        node.updated_at = datetime.now(timezone.utc).isoformat()

        embeddings = await self._vllm.embed([new_seed])
        node.embedding = embeddings[0]

        await self._store.save(node)

        if node.embedding is not None:
            self._faiss.add_vector(
                scope=node.scope,
                scope_id=node.scope_id,
                agent_id=node.agent_id,
                memory_id=node.memory_id,
                embedding=node.embedding,
            )

        for bid in breadcrumb_ids:
            if bid not in node.source_breadcrumbs:
                node.source_breadcrumbs.append(bid)

        new_key_chunks = _extract_chunks(node.seed, 3)
        if old_key_chunks and new_key_chunks != old_key_chunks and node.parent_topic_id:
            await self._trigger_cascade(node)

        log.info(
            "memory_node_updated",
            memory_id=node.memory_id,
            topic=node.topic_label,
            seed_tokens=node.seed_tokens,
            breadcrumbs=len(node.source_breadcrumbs),
        )

    async def _trigger_cascade(self, child_node: MemoryNode) -> None:
        """Re-generate a parent node's seed when a child's key facts change."""
        siblings = await self._store.list_memories(
            scope=child_node.scope,
            scope_id=child_node.scope_id,
            agent_id=child_node.agent_id,
        )
        children_of_parent = [
            n for n in siblings
            if n.parent_topic_id == child_node.parent_topic_id
            or n.topic_id == child_node.parent_topic_id
        ]

        children_seeds = [
            n.seed for n in children_of_parent if n.seed
        ]
        if not children_seeds:
            return

        parent_candidates = [
            n for n in siblings if n.topic_id == child_node.parent_topic_id
        ]
        if not parent_candidates:
            return

        parent = parent_candidates[0]
        parent_seed = await self._seed_generator.generate_cascade_seed(
            parent_label=parent.topic_label,
            children_seeds=children_seeds,
        )

        parent.seed = parent_seed
        parent.seed_tokens = len(parent_seed.split())
        parent.updated_at = datetime.now(timezone.utc).isoformat()

        embeddings = await self._vllm.embed([parent_seed])
        parent.embedding = embeddings[0]

        await self._store.save(parent)
        if parent.embedding is not None:
            self._faiss.add_vector(
                scope=parent.scope,
                scope_id=parent.scope_id,
                agent_id=parent.agent_id,
                memory_id=parent.memory_id,
                embedding=parent.embedding,
            )

        log.info("cascade_updated", parent_id=parent.memory_id, seed_tokens=parent.seed_tokens)


if __name__ == "__main__":
    project_id = os.environ["GCP_PROJECT_ID"]
    subscription = os.environ["PUBSUB_SUBSCRIPTION"]
    vllm_url = os.environ["VLLM_URL"]
    gcs_bucket = os.environ["GCS_BUCKET"]
    faiss_dim = int(os.environ.get("FAISS_DIMENSION", "2560"))

    sidecar = FAISSSidecar(dimension=faiss_dim)
    worker = WriteWorker(
        project_id=project_id,
        subscription_name=subscription,
        vllm_url=vllm_url,
        gcs_bucket=gcs_bucket,
        faiss_sidecar=sidecar,
    )
    worker.run()
