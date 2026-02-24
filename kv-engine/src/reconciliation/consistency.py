from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

import structlog

from src.memory.faiss_sidecar import FAISSSidecar
from src.memory.kv_store import KVStore
from src.memory.store import MemoryStore

log = structlog.get_logger(__name__)


@dataclass
class ConsistencyReport:
    scope: str
    scope_id: str
    agent_id: str
    total_gcs: int
    total_faiss: int
    missing_from_index: list[str] = field(default_factory=list)
    orphaned_in_index: list[str] = field(default_factory=list)
    checked_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class ConsistencyChecker:
    """Periodic consistency check across GCS, FAISS, and KV storage."""

    def __init__(
        self,
        memory_store: MemoryStore,
        faiss_sidecar: FAISSSidecar,
        kv_store: KVStore,
    ) -> None:
        self._store = memory_store
        self._faiss = faiss_sidecar
        self._kv = kv_store

    async def check_scope(
        self,
        scope: str,
        scope_id: str,
        agent_id: str,
    ) -> ConsistencyReport:
        """Compare the set of memory IDs in GCS against FAISS for a single scope."""
        gcs_ids = await self._list_gcs_ids(scope, scope_id, agent_id)
        faiss_ids = self._list_faiss_ids(scope, scope_id, agent_id)

        gcs_set = set(gcs_ids)
        faiss_set = set(faiss_ids)

        missing_from_index = sorted(gcs_set - faiss_set)
        orphaned_in_index = sorted(faiss_set - gcs_set)

        report = ConsistencyReport(
            scope=scope,
            scope_id=scope_id,
            agent_id=agent_id,
            total_gcs=len(gcs_set),
            total_faiss=len(faiss_set),
            missing_from_index=missing_from_index,
            orphaned_in_index=orphaned_in_index,
        )

        log.info(
            "consistency_check_complete",
            scope=scope,
            scope_id=scope_id,
            agent_id=agent_id,
            total_gcs=report.total_gcs,
            total_faiss=report.total_faiss,
            missing=len(missing_from_index),
            orphaned=len(orphaned_in_index),
        )
        return report

    async def repair(self, report: ConsistencyReport) -> int:
        """Attempt to fix issues identified by a consistency check.

        - Missing from index: reload the node from GCS and re-add its
          embedding to FAISS.
        - Orphaned in index: remove stale vectors from FAISS.

        Returns the total number of repairs performed.
        """
        repaired = 0

        for memory_id in report.missing_from_index:
            try:
                node = await self._store.load(
                    memory_id, report.scope, report.scope_id, report.agent_id
                )
                if node.embedding is not None:
                    self._faiss.add_vector(
                        report.scope,
                        report.scope_id,
                        report.agent_id,
                        memory_id,
                        node.embedding,
                    )
                    repaired += 1
                    log.info("repair_reindexed", memory_id=memory_id)
                else:
                    log.warning(
                        "repair_skip_no_embedding", memory_id=memory_id
                    )
            except Exception:
                log.exception("repair_reindex_failed", memory_id=memory_id)

        for memory_id in report.orphaned_in_index:
            try:
                self._faiss.remove_vector(
                    report.scope,
                    report.scope_id,
                    report.agent_id,
                    memory_id,
                )
                repaired += 1
                log.info("repair_removed_orphan", memory_id=memory_id)
            except Exception:
                log.exception("repair_remove_orphan_failed", memory_id=memory_id)

        log.info(
            "repair_complete",
            scope=report.scope,
            scope_id=report.scope_id,
            agent_id=report.agent_id,
            repaired=repaired,
        )
        return repaired

    # -- private helpers -------------------------------------------------------

    async def _list_gcs_ids(
        self, scope: str, scope_id: str, agent_id: str
    ) -> list[str]:
        nodes = await self._store.list_memories(scope, scope_id, agent_id)
        return [n.memory_id for n in nodes]

    def _list_faiss_ids(
        self, scope: str, scope_id: str, agent_id: str
    ) -> list[str]:
        key = (scope, scope_id, agent_id)
        state = self._faiss._indexes.get(key)
        if state is None:
            return []
        return list(state.ids)
