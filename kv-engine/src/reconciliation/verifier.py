from __future__ import annotations

import asyncio

import structlog

from src.memory.faiss_sidecar import FAISSSidecar
from src.memory.store import MemoryStore

log = structlog.get_logger(__name__)


class WriteVerifier:
    """Post-write verification that a memory node is queryable in GCS and FAISS."""

    def __init__(
        self,
        faiss_sidecar: FAISSSidecar,
        memory_store: MemoryStore,
        max_retry: int = 3,
        retry_delay_seconds: float = 1.0,
    ) -> None:
        self._faiss = faiss_sidecar
        self._store = memory_store
        self._max_retry = max_retry
        self._retry_delay = retry_delay_seconds

    async def verify_write(
        self,
        memory_id: str,
        scope: str,
        scope_id: str,
        agent_id: str,
    ) -> bool:
        """Verify a recently written memory is readable from GCS and present in FAISS.

        Retries up to *max_retry* times with exponential back-off before
        declaring verification failed.
        """
        attempt = 0
        last_gcs_ok = False
        last_faiss_ok = False

        while attempt <= self._max_retry:
            if attempt > 0:
                delay = self._retry_delay * (2 ** (attempt - 1))
                log.debug(
                    "verify_write_retry",
                    memory_id=memory_id,
                    attempt=attempt,
                    delay_s=delay,
                )
                await asyncio.sleep(delay)

            last_gcs_ok = await self._check_gcs(memory_id, scope, scope_id, agent_id)
            last_faiss_ok = self._check_faiss(memory_id, scope, scope_id, agent_id)

            if last_gcs_ok and last_faiss_ok:
                log.info(
                    "verify_write_passed",
                    memory_id=memory_id,
                    retries=attempt,
                )
                return True

            attempt += 1

        log.error(
            "verify_write_failed",
            memory_id=memory_id,
            retries=attempt - 1,
            gcs_ok=last_gcs_ok,
            faiss_ok=last_faiss_ok,
        )
        return False

    async def _check_gcs(
        self, memory_id: str, scope: str, scope_id: str, agent_id: str
    ) -> bool:
        """Load seed.json from GCS and confirm it parses correctly."""
        try:
            node = await self._store.load(memory_id, scope, scope_id, agent_id)
            return node.memory_id == memory_id
        except Exception:
            log.debug("verify_gcs_miss", memory_id=memory_id)
            return False

    def _check_faiss(
        self, memory_id: str, scope: str, scope_id: str, agent_id: str
    ) -> bool:
        """Confirm the memory_id exists in the FAISS id list for this scope."""
        key = (scope, scope_id, agent_id)
        state = self._faiss._indexes.get(key)
        if state is None:
            return False
        return memory_id in state.ids
