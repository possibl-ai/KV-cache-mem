"""
Scope resolution and GCS path helpers for multi-tenant memory access.

The scope hierarchy (broadest → narrowest): Platform > Org > Tenant > User.
A request at a given level can read from its own scope and every scope above it,
but can only write at its own level (unless it holds platform-admin privileges).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

from src.config import Scope

SCOPE_HIERARCHY: List[Scope] = [
    Scope.PLATFORM,
    Scope.ORG,
    Scope.TENANT,
    Scope.USER,
]

GCS_MEMORY_ROOT = "memories"
GCS_INDEX_ROOT = "indexes/faiss"


@dataclass(frozen=True)
class ScopeContext:
    platform: bool
    org_id: str
    tenant_id: str
    user_id: str


class ScopeResolver:
    """Resolves accessible scopes and validates write permissions."""

    def __init__(self, scope_context: ScopeContext, agent_id: str) -> None:
        self.ctx = scope_context
        self.agent_id = agent_id

    # ------------------------------------------------------------------
    # Read-scope resolution
    # ------------------------------------------------------------------

    def resolve_accessible_scopes(self) -> List[Tuple[Scope, str]]:
        """Return every (scope_level, scope_id) the request may read from.

        A user-level request sees: platform + org + tenant + user.
        A tenant-level request (no user_id) sees: platform + org + tenant.
        And so on up the hierarchy.
        """
        scopes: List[Tuple[Scope, str]] = []

        if self.ctx.platform:
            scopes.append((Scope.PLATFORM, "platform"))
        if self.ctx.org_id:
            scopes.append((Scope.ORG, self.ctx.org_id))
        if self.ctx.tenant_id:
            scopes.append((Scope.TENANT, self.ctx.tenant_id))
        if self.ctx.user_id:
            scopes.append((Scope.USER, self.ctx.user_id))

        return scopes

    # ------------------------------------------------------------------
    # Write-scope validation
    # ------------------------------------------------------------------

    def validate_write_scope(self, target_scope: Scope, target_scope_id: str) -> None:
        """Raise if the caller is not allowed to write to *target_scope*.

        Rules:
        - Platform-admin callers (ctx.platform == True) may write anywhere.
        - Everyone else can write at their own tenant or user scope only.
        - Nobody can write to a scope above their own tenant unless they are
          platform admin.
        """
        if self.ctx.platform:
            return

        allowed_write_scopes = {Scope.TENANT, Scope.USER}
        if target_scope not in allowed_write_scopes:
            raise PermissionError(
                f"Write to {target_scope.value} scope requires platform-admin privileges"
            )

        if target_scope == Scope.TENANT and target_scope_id != self.ctx.tenant_id:
            raise PermissionError(
                f"Cannot write to tenant '{target_scope_id}'; "
                f"caller belongs to tenant '{self.ctx.tenant_id}'"
            )

        if target_scope == Scope.USER and target_scope_id != self.ctx.user_id:
            raise PermissionError(
                f"Cannot write to user '{target_scope_id}'; "
                f"caller is user '{self.ctx.user_id}'"
            )

    # ------------------------------------------------------------------
    # GCS path helpers
    # ------------------------------------------------------------------

    @staticmethod
    def get_memory_gcs_prefix(
        scope: Scope,
        scope_id: str,
        agent_id: str,
    ) -> str:
        """Return the GCS key prefix for memories at the given scope.

        Layout: memories/{scope}/{scope_id}/agents/{agent_id}/
        """
        return f"{GCS_MEMORY_ROOT}/{scope.value}/{scope_id}/agents/{agent_id}/"

    def get_index_paths(self) -> List[str]:
        """Return GCS paths for all FAISS indexes the request should load.

        Follows the same readable-scope logic: platform index (if applicable),
        org index, and tenant index.  User-level indexes are omitted because
        user memories are typically too small to warrant a separate FAISS shard.
        """
        index_scopes: List[Tuple[Scope, str]] = []

        if self.ctx.platform:
            index_scopes.append((Scope.PLATFORM, "platform"))
        if self.ctx.org_id:
            index_scopes.append((Scope.ORG, self.ctx.org_id))
        if self.ctx.tenant_id:
            index_scopes.append((Scope.TENANT, self.ctx.tenant_id))

        return [
            f"{GCS_INDEX_ROOT}/{scope.value}/{scope_id}/agents/{self.agent_id}/index.faiss"
            for scope, scope_id in index_scopes
        ]
