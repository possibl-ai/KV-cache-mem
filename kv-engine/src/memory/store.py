from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from functools import partial
from typing import Optional

import numpy as np
import structlog
from google.cloud import storage

log = structlog.get_logger(__name__)


@dataclass
class MemoryNode:
    memory_id: str
    scope: str  # "platform" | "org" | "tenant" | "user"
    scope_id: str
    agent_id: str
    topic_id: str
    topic_label: str
    parent_topic_id: Optional[str]
    seed: str = ""
    seed_tokens: int = 0
    content_type: str = "knowledge"  # calendar | email | task | goal | conversation | tool_result | knowledge
    source_type: str = "system"  # user | agent | system
    embedding: Optional[list[float]] = None
    source_breadcrumbs: list[str] = field(default_factory=list)
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    updated_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


def _scope_path(scope: str, scope_id: str) -> str:
    """Build the GCS path prefix for a given scope."""
    if scope == "platform":
        return "platform"
    if scope == "org":
        return f"orgs/{scope_id}"
    if scope == "tenant":
        return f"tenants/{scope_id}"
    if scope == "user":
        parts = scope_id.split("/", 1)
        tenant_id = parts[0]
        user_id = parts[1] if len(parts) > 1 else scope_id
        return f"users/{tenant_id}/{user_id}"
    raise ValueError(f"Unknown scope: {scope}")


def _memory_prefix(scope: str, scope_id: str, agent_id: str, memory_id: str) -> str:
    return f"{_scope_path(scope, scope_id)}/{agent_id}/memories/{memory_id}"


class MemoryStore:
    """GCS-backed persistence for MemoryNode objects."""

    def __init__(self, bucket_name: str) -> None:
        self._client = storage.Client()
        self._bucket = self._client.bucket(bucket_name)

    # -- public async API ---------------------------------------------------

    async def save(self, node: MemoryNode) -> None:
        prefix = _memory_prefix(node.scope, node.scope_id, node.agent_id, node.memory_id)
        seed_data = _node_to_seed(node)
        loop = asyncio.get_running_loop()

        await loop.run_in_executor(
            None, partial(self._upload_json, f"{prefix}/seed.json", seed_data)
        )

        if node.embedding is not None:
            embedding_bytes = np.array(node.embedding, dtype=np.float32).tobytes()
            await loop.run_in_executor(
                None,
                partial(
                    self._upload_bytes,
                    f"{prefix}/embedding.bin",
                    embedding_bytes,
                    "application/octet-stream",
                ),
            )

        log.info("memory_saved", memory_id=node.memory_id, scope=node.scope)

    def save_sync(self, node: MemoryNode) -> None:
        """Synchronous save — for use outside async contexts."""
        prefix = _memory_prefix(node.scope, node.scope_id, node.agent_id, node.memory_id)
        seed_data = _node_to_seed(node)
        self._upload_json(f"{prefix}/seed.json", seed_data)
        if node.embedding is not None:
            embedding_bytes = np.array(node.embedding, dtype=np.float32).tobytes()
            self._upload_bytes(f"{prefix}/embedding.bin", embedding_bytes, "application/octet-stream")

    async def load(
        self,
        memory_id: str,
        scope: str,
        scope_id: str,
        agent_id: str,
    ) -> MemoryNode:
        prefix = _memory_prefix(scope, scope_id, agent_id, memory_id)
        loop = asyncio.get_running_loop()

        seed_data = await loop.run_in_executor(
            None, partial(self._download_json, f"{prefix}/seed.json")
        )

        embedding: list[float] | None = None
        try:
            raw = await loop.run_in_executor(
                None, partial(self._download_bytes, f"{prefix}/embedding.bin")
            )
            embedding = np.frombuffer(raw, dtype=np.float32).tolist()
        except Exception:
            pass

        return MemoryNode(embedding=embedding, **seed_data)

    async def delete(
        self,
        memory_id: str,
        scope: str,
        scope_id: str,
        agent_id: str,
    ) -> None:
        prefix = _memory_prefix(scope, scope_id, agent_id, memory_id)
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, partial(self._delete_prefix, prefix))
        log.info("memory_deleted", memory_id=memory_id)

    async def list_memories(
        self,
        scope: str,
        scope_id: str,
        agent_id: str,
    ) -> list[MemoryNode]:
        prefix = f"{_scope_path(scope, scope_id)}/{agent_id}/memories/"
        loop = asyncio.get_running_loop()
        blobs: list[storage.Blob] = await loop.run_in_executor(
            None, partial(self._list_blobs, prefix)
        )

        memory_ids: set[str] = set()
        for blob in blobs:
            parts = blob.name.removeprefix(prefix).split("/")
            if parts:
                memory_ids.add(parts[0])

        nodes: list[MemoryNode] = []
        for mid in sorted(memory_ids):
            try:
                node = await self.load(mid, scope, scope_id, agent_id)
                nodes.append(node)
            except Exception:
                log.warning("memory_load_failed", memory_id=mid, scope=scope)
        return nodes

    # -- private sync helpers (run in executor) -----------------------------

    def _upload_json(self, path: str, data: dict) -> None:
        blob = self._bucket.blob(path)
        blob.upload_from_string(json.dumps(data), content_type="application/json")

    def _upload_bytes(self, path: str, data: bytes, content_type: str) -> None:
        blob = self._bucket.blob(path)
        blob.upload_from_string(data, content_type=content_type)

    def _download_json(self, path: str) -> dict:
        blob = self._bucket.blob(path)
        return json.loads(blob.download_as_bytes())

    def _download_bytes(self, path: str) -> bytes:
        blob = self._bucket.blob(path)
        return blob.download_as_bytes()

    def _delete_prefix(self, prefix: str) -> None:
        blobs = list(self._bucket.list_blobs(prefix=prefix))
        for blob in blobs:
            blob.delete()

    def _list_blobs(self, prefix: str) -> list[storage.Blob]:
        return list(self._bucket.list_blobs(prefix=prefix))


def _node_to_seed(node: MemoryNode) -> dict:
    """Serialise a MemoryNode to the seed.json dict (excludes embedding)."""
    d = asdict(node)
    d.pop("embedding", None)
    return d
