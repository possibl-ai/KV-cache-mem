from __future__ import annotations

import json
from typing import Optional

import redis
import structlog

from .store import MemoryNode

log = structlog.get_logger(__name__)


class RedisMemoryStore:
    """Redis-backed persistence for MemoryNode objects.

    Key pattern: memory:{scope}:{scope_id}:{agent_id}:{memory_id}
    """

    def __init__(self, host: str = "localhost", port: int = 6379, db: int = 0) -> None:
        self._redis = redis.Redis(host=host, port=port, db=db, decode_responses=True)

    def ping(self) -> bool:
        try:
            return self._redis.ping()
        except redis.ConnectionError:
            return False

    def _key(self, node: MemoryNode) -> str:
        return f"memory:{node.scope}:{node.scope_id}:{node.agent_id}:{node.memory_id}"

    def _serialize(self, node: MemoryNode) -> str:
        data = {
            "memory_id": node.memory_id,
            "scope": node.scope,
            "scope_id": node.scope_id,
            "agent_id": node.agent_id,
            "topic_id": node.topic_id,
            "topic_label": node.topic_label,
            "parent_topic_id": node.parent_topic_id,
            "seed": node.seed,
            "seed_tokens": node.seed_tokens,
            "embedding": node.embedding,
            "source_breadcrumbs": node.source_breadcrumbs,
            "created_at": node.created_at,
            "updated_at": node.updated_at,
        }
        return json.dumps(data, default=str)

    @staticmethod
    def _deserialize(raw: str) -> MemoryNode:
        data = json.loads(raw)
        emb = data.get("embedding")
        if emb is not None:
            data["embedding"] = [float(v) for v in emb]
        return MemoryNode(**data)

    def save(self, node: MemoryNode) -> None:
        self._redis.set(self._key(node), self._serialize(node))
        # Secondary index: memory_id -> full key (enables O(1) lookup)
        self._redis.set(f"idx:{node.memory_id}", self._key(node))

    def get(self, memory_id: str) -> Optional[MemoryNode]:
        # O(1) lookup via secondary index
        full_key = self._redis.get(f"idx:{memory_id}")
        if full_key:
            raw = self._redis.get(full_key)
            if raw is not None:
                return self._deserialize(raw)
        # Fallback to scan if index missing
        for key in self._redis.scan_iter(f"memory:*:*:*:{memory_id}"):
            raw = self._redis.get(key)
            if raw is not None:
                return self._deserialize(raw)
        return None

    def get_batch(self, memory_ids: list[str]) -> dict[str, MemoryNode]:
        """Batch fetch multiple nodes via pipeline. O(n) Redis round trips -> O(1)."""
        if not memory_ids:
            return {}
        pipe = self._redis.pipeline(transaction=False)
        for mid in memory_ids:
            pipe.get(f"idx:{mid}")
        idx_results = pipe.execute()

        full_keys = []
        valid_ids = []
        for mid, full_key in zip(memory_ids, idx_results):
            if full_key:
                full_keys.append(full_key)
                valid_ids.append(mid)

        if not full_keys:
            return {}

        pipe2 = self._redis.pipeline(transaction=False)
        for fk in full_keys:
            pipe2.get(fk)
        raw_results = pipe2.execute()

        nodes = {}
        for mid, raw in zip(valid_ids, raw_results):
            if raw is not None:
                nodes[mid] = self._deserialize(raw)
        return nodes

    def list_by_scope(
        self, scope: str, scope_id: str, agent_id: str
    ) -> list[MemoryNode]:
        pattern = f"memory:{scope}:{scope_id}:{agent_id}:*"
        nodes: list[MemoryNode] = []
        for key in self._redis.scan_iter(pattern):
            raw = self._redis.get(key)
            if raw is not None:
                nodes.append(self._deserialize(raw))
        return nodes

    def delete(self, memory_id: str) -> bool:
        for key in self._redis.scan_iter(f"memory:*:*:*:{memory_id}"):
            self._redis.delete(key)
            return True
        return False

    def all_nodes(self) -> dict[str, MemoryNode]:
        result: dict[str, MemoryNode] = {}
        for key in self._redis.scan_iter("memory:*"):
            raw = self._redis.get(key)
            if raw is not None:
                node = self._deserialize(raw)
                result[node.memory_id] = node
        return result
