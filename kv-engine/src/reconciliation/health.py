from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

import structlog

from src.memory.faiss_sidecar import FAISSSidecar
from src.memory.store import MemoryNode, MemoryStore
from src.inference.client import VLLMClient

log = structlog.get_logger(__name__)

_HEALTH_SCOPE = "platform"
_HEALTH_SCOPE_ID = "platform"
_HEALTH_AGENT = "__health_probe__"
_HEALTH_TOPIC = "health-check"


@dataclass
class CheckResult:
    name: str
    passed: bool
    latency_ms: float
    error: str | None = None


@dataclass
class HealthResult:
    status: str  # "healthy" | "degraded" | "unhealthy"
    checks: dict[str, CheckResult] = field(default_factory=dict)
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class HealthProbe:
    """End-to-end health probe for GCS, FAISS, and vLLM."""

    def __init__(
        self,
        memory_store: MemoryStore,
        faiss_sidecar: FAISSSidecar,
        vllm_client: VLLMClient,
    ) -> None:
        self._store = memory_store
        self._faiss = faiss_sidecar
        self._vllm = vllm_client

    # -- shallow probe --------------------------------------------------------

    async def probe_shallow(self) -> HealthResult:
        """Quick connectivity checks for every backing service."""
        checks: dict[str, CheckResult] = {}

        checks["gcs"] = await self._check_gcs_accessible()
        checks["faiss"] = self._check_faiss_loaded()
        checks["vllm"] = await self._check_vllm_health()

        return self._build_result(checks)

    # -- deep probe -----------------------------------------------------------

    async def probe_deep(self) -> HealthResult:
        """Full round-trip: write → search → generate → delete → verify gone."""
        checks: dict[str, CheckResult] = {}
        memory_id = f"health-{uuid.uuid4().hex[:12]}"

        checks["write"] = await self._step_write(memory_id)
        if not checks["write"].passed:
            return self._build_result(checks)

        checks["search"] = self._step_search(memory_id)

        checks["generate"] = await self._step_generate(memory_id)

        checks["delete"] = await self._step_delete(memory_id)
        if not checks["delete"].passed:
            return self._build_result(checks)

        checks["verify_deleted"] = self._step_verify_deleted(memory_id)

        return self._build_result(checks)

    # -- shallow helpers ------------------------------------------------------

    async def _check_gcs_accessible(self) -> CheckResult:
        t0 = time.perf_counter()
        try:
            await self._store.list_memories(
                _HEALTH_SCOPE, _HEALTH_SCOPE_ID, _HEALTH_AGENT
            )
            return CheckResult(
                name="gcs",
                passed=True,
                latency_ms=_elapsed_ms(t0),
            )
        except Exception as exc:
            return CheckResult(
                name="gcs",
                passed=False,
                latency_ms=_elapsed_ms(t0),
                error=str(exc),
            )

    def _check_faiss_loaded(self) -> CheckResult:
        t0 = time.perf_counter()
        has_index = len(self._faiss._indexes) > 0
        return CheckResult(
            name="faiss",
            passed=has_index,
            latency_ms=_elapsed_ms(t0),
            error=None if has_index else "no indexes loaded",
        )

    async def _check_vllm_health(self) -> CheckResult:
        t0 = time.perf_counter()
        try:
            ok = await self._vllm.health()
            return CheckResult(
                name="vllm",
                passed=ok,
                latency_ms=_elapsed_ms(t0),
                error=None if ok else "health endpoint returned non-200",
            )
        except Exception as exc:
            return CheckResult(
                name="vllm",
                passed=False,
                latency_ms=_elapsed_ms(t0),
                error=str(exc),
            )

    # -- deep-probe steps -----------------------------------------------------

    async def _step_write(self, memory_id: str) -> CheckResult:
        t0 = time.perf_counter()
        try:
            embedding = await self._vllm.embed([_HEALTH_TOPIC])
            node = MemoryNode(
                memory_id=memory_id,
                scope=_HEALTH_SCOPE,
                scope_id=_HEALTH_SCOPE_ID,
                agent_id=_HEALTH_AGENT,
                topic_id=_HEALTH_TOPIC,
                topic_label=_HEALTH_TOPIC,
                parent_topic_id=None,
                seed=_HEALTH_TOPIC,
                seed_tokens=1,
                embedding=embedding[0],
            )
            await self._store.save(node)
            self._faiss.add_vector(
                _HEALTH_SCOPE,
                _HEALTH_SCOPE_ID,
                _HEALTH_AGENT,
                memory_id,
                embedding[0],
            )
            return CheckResult(name="write", passed=True, latency_ms=_elapsed_ms(t0))
        except Exception as exc:
            return CheckResult(
                name="write",
                passed=False,
                latency_ms=_elapsed_ms(t0),
                error=str(exc),
            )

    def _step_search(self, memory_id: str) -> CheckResult:
        t0 = time.perf_counter()
        key = (_HEALTH_SCOPE, _HEALTH_SCOPE_ID, _HEALTH_AGENT)
        state = self._faiss._indexes.get(key)
        found = state is not None and memory_id in state.ids
        return CheckResult(
            name="search",
            passed=found,
            latency_ms=_elapsed_ms(t0),
            error=None if found else "memory_id not found in FAISS after write",
        )

    async def _step_generate(self, memory_id: str) -> CheckResult:
        t0 = time.perf_counter()
        try:
            result = await self._vllm.generate(
                messages=[
                    {
                        "role": "system",
                        "content": "You are a health-check assistant.",
                    },
                    {
                        "role": "user",
                        "content": (
                            f"Confirm health-check memory {memory_id} is "
                            "accessible. Reply with 'OK'."
                        ),
                    },
                ],
                max_tokens=8,
                temperature=0.0,
            )
            passed = result.get("text") is not None
            return CheckResult(
                name="generate",
                passed=passed,
                latency_ms=_elapsed_ms(t0),
                error=None if passed else "generate returned empty text",
            )
        except Exception as exc:
            return CheckResult(
                name="generate",
                passed=False,
                latency_ms=_elapsed_ms(t0),
                error=str(exc),
            )

    async def _step_delete(self, memory_id: str) -> CheckResult:
        t0 = time.perf_counter()
        try:
            await self._store.delete(
                memory_id, _HEALTH_SCOPE, _HEALTH_SCOPE_ID, _HEALTH_AGENT
            )
            self._faiss.remove_vector(
                _HEALTH_SCOPE, _HEALTH_SCOPE_ID, _HEALTH_AGENT, memory_id
            )
            return CheckResult(
                name="delete", passed=True, latency_ms=_elapsed_ms(t0)
            )
        except Exception as exc:
            return CheckResult(
                name="delete",
                passed=False,
                latency_ms=_elapsed_ms(t0),
                error=str(exc),
            )

    def _step_verify_deleted(self, memory_id: str) -> CheckResult:
        t0 = time.perf_counter()
        key = (_HEALTH_SCOPE, _HEALTH_SCOPE_ID, _HEALTH_AGENT)
        state = self._faiss._indexes.get(key)
        gone = state is None or memory_id not in state.ids
        return CheckResult(
            name="verify_deleted",
            passed=gone,
            latency_ms=_elapsed_ms(t0),
            error=None if gone else "memory_id still in FAISS after delete",
        )

    # -- result builder -------------------------------------------------------

    @staticmethod
    def _build_result(checks: dict[str, CheckResult]) -> HealthResult:
        all_passed = all(c.passed for c in checks.values())
        any_passed = any(c.passed for c in checks.values())

        if all_passed:
            status = "healthy"
        elif any_passed:
            status = "degraded"
        else:
            status = "unhealthy"

        return HealthResult(status=status, checks=checks)


def _elapsed_ms(t0: float) -> float:
    return round((time.perf_counter() - t0) * 1000, 2)
