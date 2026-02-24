"""
Structured audit logging for multi-tenant memory operations.

Designed to be called explicitly from route handlers (not as ASGI middleware)
so that callers control exactly when and what gets logged.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

import structlog

from src.config import Scope
from src.api.middleware.scoping import ScopeContext

logger = structlog.get_logger("kv_engine.audit")


class AuditLogger:
    """Emits structured audit events for memory access and cross-scope reads."""

    # ------------------------------------------------------------------
    # Cross-scope access
    # ------------------------------------------------------------------

    @staticmethod
    def log_cross_scope_access(
        requesting_tenant_id: str,
        requesting_user_id: str,
        accessed_scope: Scope,
        accessed_scope_id: str,
        agent_id: str,
        operation: str,
    ) -> None:
        """Log when a request reads from a scope above its own level.

        Typical triggers: a user-scoped request querying the platform or org
        FAISS index during a recall operation.
        """
        logger.info(
            "cross_scope_access",
            requesting_tenant_id=requesting_tenant_id,
            requesting_user_id=requesting_user_id,
            accessed_scope=accessed_scope.value,
            accessed_scope_id=accessed_scope_id,
            agent_id=agent_id,
            operation=operation,
        )

    # ------------------------------------------------------------------
    # Memory read / write
    # ------------------------------------------------------------------

    @staticmethod
    def log_memory_access(
        scope_context: ScopeContext,
        agent_id: str,
        memory_ids: List[str],
        operation: str,
    ) -> None:
        """Log every memory read or write for the request.

        Parameters
        ----------
        scope_context:
            The caller's identity / scope context.
        agent_id:
            Agent whose memories are being accessed.
        memory_ids:
            Identifiers of the memory objects involved.
        operation:
            Free-form label, e.g. ``"read"``, ``"write"``, ``"delete"``.
        """
        logger.info(
            "memory_access",
            org_id=scope_context.org_id,
            tenant_id=scope_context.tenant_id,
            user_id=scope_context.user_id,
            platform=scope_context.platform,
            agent_id=agent_id,
            memory_ids=memory_ids,
            memory_count=len(memory_ids),
            operation=operation,
        )
