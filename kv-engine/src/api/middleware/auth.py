"""
API key and GKE workload identity authentication middleware for FastAPI.

Reads API keys from KV_ENGINE_API_KEYS (comma-separated).
Accepts Authorization: Bearer <key>, X-API-Key: <key>, or workload identity tokens.
Bypasses /v1/health endpoints.
"""

from __future__ import annotations

import os
from typing import Callable, Set

import structlog
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

log = structlog.get_logger("kv_engine.auth")

# Paths that bypass authentication (e.g. health probes)
PUBLIC_PATHS = frozenset({"/v1/health", "/v1/health/", "/metrics", "/"})


def _load_api_keys() -> Set[str]:
    """Load valid API keys from KV_ENGINE_API_KEYS env var (comma-separated)."""
    raw = os.getenv("KV_ENGINE_API_KEYS", "").strip()
    if not raw:
        return set()
    return {k.strip() for k in raw.split(",") if k.strip()}


def _is_public_path(path: str) -> bool:
    """Return True if the path should bypass auth."""
    if path in PUBLIC_PATHS:
        return True
    if path.rstrip("/") == "/v1/health":
        return True
    return False


def _verify_workload_identity_token(token: str) -> bool:
    """
    Verify a GKE workload identity (OIDC) token via IAM.

    Expects KV_ENGINE_IAM_AUDIENCE to be set with the expected audience
    (e.g. https://kv-engine-api.kv-engine.svc.cluster.local).
    Returns True if the token is valid.
    """
    audience = os.getenv("KV_ENGINE_IAM_AUDIENCE", "").strip()
    if not audience:
        return False
    try:
        from google.oauth2 import id_token
        from google.auth.transport import requests as google_requests

        request_adapter = google_requests.Request()
        id_token.verify_oauth2_token(token, request_adapter, audience)
        return True
    except Exception as exc:
        log.debug(
            "workload_identity_verify_failed",
            error=str(exc),
            error_type=type(exc).__name__,
        )
        return False


def _authenticate(request: Request, api_keys: Set[str]) -> bool:
    """
    Check request for valid API key or workload identity token.
    Returns True if authenticated.
    """
    # 1. X-API-Key header
    api_key_header = request.headers.get("X-API-Key")
    if api_key_header and api_key_header in api_keys:
        return True

    # 2. Authorization: Bearer
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
        if token in api_keys:
            return True
        # Try as workload identity token (GKE internal traffic)
        if _verify_workload_identity_token(token):
            return True

    return False


class AuthMiddleware(BaseHTTPMiddleware):
    """
    FastAPI/Starlette middleware for API key and GKE workload identity auth.

    - Reads KV_ENGINE_API_KEYS (comma-separated) for static API keys
    - Accepts Authorization: Bearer <key> or X-API-Key: <key>
    - For GKE internal traffic, verifies workload identity tokens when
      KV_ENGINE_IAM_AUDIENCE is set
    - Bypasses /v1/health, /metrics, /
    - Returns 401 with JSON body on auth failure
    """

    def __init__(self, app, public_paths: frozenset[str] | None = None):
        super().__init__(app)
        self._api_keys = _load_api_keys()
        self._public_paths = public_paths or PUBLIC_PATHS

    async def dispatch(
        self, request: Request, call_next: Callable
    ) -> JSONResponse | None:
        path = request.scope.get("path", "")
        if _is_public_path(path):
            return await call_next(request)

        if not self._api_keys and not os.getenv("KV_ENGINE_IAM_AUDIENCE"):
            log.warning(
                "auth_disabled",
                reason="no KV_ENGINE_API_KEYS or KV_ENGINE_IAM_AUDIENCE configured",
            )
            return await call_next(request)

        if _authenticate(request, self._api_keys):
            return await call_next(request)

        log.warning(
            "auth_failure",
            path=path,
            method=request.method,
        )
        return JSONResponse(
            status_code=401,
            content={"detail": "Invalid or missing API key"},
        )


def require_api_key(request: Request) -> None:
    """
    FastAPI dependency for explicit auth on a route.

    Use when you want auth only on specific routes instead of global middleware.
    Raises HTTPException(401) if not authenticated.
    """
    from fastapi import HTTPException

    path = request.scope.get("path", "")
    if _is_public_path(path):
        return

    api_keys = _load_api_keys()
    if not api_keys and not os.getenv("KV_ENGINE_IAM_AUDIENCE"):
        return

    if not _authenticate(request, api_keys):
        log.warning("auth_failure", path=path, method=request.method)
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
