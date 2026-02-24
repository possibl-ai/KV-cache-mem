from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

import structlog

from src.memory.faiss_sidecar import FAISSSidecar
from src.memory.store import MemoryStore

log = structlog.get_logger(__name__)


@dataclass
class ScopeViolation:
    memory_id: str
    actual_scope_id: str
    expected_scope_id: str


@dataclass
class ScopeAuditResult:
    tenant_id: str
    agent_id: str
    total_checked: int
    violations: list[ScopeViolation] = field(default_factory=list)
    clean: bool = True


class ScopeAuditor:
    """Verify no cross-tenant data leakage exists between FAISS and GCS."""

    def __init__(
        self,
        faiss_sidecar: FAISSSidecar,
        memory_store: MemoryStore,
    ) -> None:
        self._faiss = faiss_sidecar
        self._store = memory_store

    async def audit_tenant(
        self,
        tenant_id: str,
        agent_id: str,
    ) -> ScopeAuditResult:
        """Check every vector in a tenant's FAISS index against its GCS seed.

        Any memory whose ``scope_id`` does not belong to *tenant_id* is
        flagged as a cross-tenant violation.
        """
        memory_ids = self._tenant_faiss_ids(tenant_id, agent_id)
        violations: list[ScopeViolation] = []

        for memory_id in memory_ids:
            violation = await self._check_ownership(
                memory_id, tenant_id, agent_id
            )
            if violation is not None:
                violations.append(violation)

        clean = len(violations) == 0
        result = ScopeAuditResult(
            tenant_id=tenant_id,
            agent_id=agent_id,
            total_checked=len(memory_ids),
            violations=violations,
            clean=clean,
        )

        log.info(
            "scope_audit_complete",
            tenant_id=tenant_id,
            agent_id=agent_id,
            total_checked=result.total_checked,
            violations=len(violations),
            clean=clean,
        )
        return result

    async def audit_all_tenants(
        self,
        tenant_ids: list[str],
        agent_ids: list[str],
    ) -> list[ScopeAuditResult]:
        """Run :meth:`audit_tenant` for every tenant/agent combination."""
        tasks = [
            self.audit_tenant(tid, aid)
            for tid in tenant_ids
            for aid in agent_ids
        ]
        return list(await asyncio.gather(*tasks))

    # -- private helpers -------------------------------------------------------

    def _tenant_faiss_ids(self, tenant_id: str, agent_id: str) -> list[str]:
        """Collect memory IDs from all FAISS indexes that belong to *tenant_id*.

        Tenant data may live under ``scope="tenant"`` keyed directly by
        *tenant_id*, or under ``scope="user"`` where the *scope_id* starts
        with the tenant prefix.
        """
        ids: list[str] = []
        for (scope, scope_id, aid), state in self._faiss._indexes.items():
            if aid != agent_id:
                continue
            if scope == "tenant" and scope_id == tenant_id:
                ids.extend(state.ids)
            elif scope == "user" and scope_id.startswith(f"{tenant_id}/"):
                ids.extend(state.ids)
        return ids

    async def _check_ownership(
        self,
        memory_id: str,
        expected_tenant_id: str,
        agent_id: str,
    ) -> ScopeViolation | None:
        """Load a memory's seed from GCS and verify its scope belongs to the tenant."""
        for (scope, scope_id, aid), state in self._faiss._indexes.items():
            if aid != agent_id or memory_id not in state.ids:
                continue

            try:
                node = await self._store.load(memory_id, scope, scope_id, agent_id)
            except Exception:
                log.warning(
                    "scope_audit_load_failed",
                    memory_id=memory_id,
                    scope=scope,
                    scope_id=scope_id,
                )
                continue

            if not self._scope_belongs_to_tenant(
                node.scope, node.scope_id, expected_tenant_id
            ):
                return ScopeViolation(
                    memory_id=memory_id,
                    actual_scope_id=node.scope_id,
                    expected_scope_id=expected_tenant_id,
                )
        return None

    @staticmethod
    def _scope_belongs_to_tenant(
        scope: str, scope_id: str, tenant_id: str
    ) -> bool:
        if scope == "platform":
            return True
        if scope == "tenant":
            return scope_id == tenant_id
        if scope == "user":
            return scope_id.startswith(f"{tenant_id}/")
        if scope == "org":
            return True
        return False
