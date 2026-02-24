from __future__ import annotations

import time
import uuid
from typing import Optional

import structlog
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from src.api.middleware.audit import AuditLogger
from src.api.middleware.metrics import SEED_TOKENS, WRITE_ERRORS, WRITE_TOTAL, record_write_stages
from src.api.middleware.scoping import ScopeContext, ScopeResolver
from src.api.middleware.timing import StageTimer
from src.config import Scope
from src.memory.faiss_sidecar import FAISSSidecar
from src.memory.redis_store import RedisMemoryStore
from src.memory.store import MemoryNode, MemoryStore

log = structlog.get_logger(__name__)
router = APIRouter(tags=["memories"])


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class MemoryWriteRequest(BaseModel):
    scope: str
    scope_id: str
    agent_id: str
    topic_id: str
    topic_label: str
    content: str
    content_type: str = "knowledge"
    source_type: str = "system"
    existing_memory_id: Optional[str] = None
    parent_topic_id: Optional[str] = None


class MemoryWriteResponse(BaseModel):
    memory_id: str
    embedding: list[float]
    seed: str
    seed_tokens: int
    content_type: str
    source_type: str


class MemoryRecord(BaseModel):
    memory_id: str
    scope: str
    scope_id: str
    agent_id: str
    topic_id: str
    topic_label: str
    parent_topic_id: Optional[str] = None
    content_type: str = "knowledge"
    source_type: str = "system"
    seed: str
    seed_tokens: int
    created_at: str
    updated_at: str


class MemoryListResponse(BaseModel):
    memories: list[MemoryRecord]
    total: int


# ---------------------------------------------------------------------------
# POST /v1/memories — create a memory node
# ---------------------------------------------------------------------------

@router.post("/memories", response_model=MemoryWriteResponse, status_code=201)
async def create_memory(body: MemoryWriteRequest, request: Request):
    memory_store: RedisMemoryStore = request.app.state.memory_store

    try:
        scope_enum = Scope(body.scope)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid scope '{body.scope}'; expected one of {[s.value for s in Scope]}",
        )

    scope_ctx = ScopeContext(
        platform=(scope_enum == Scope.PLATFORM),
        org_id=body.scope_id if scope_enum == Scope.ORG else "",
        tenant_id=body.scope_id if scope_enum == Scope.TENANT else "",
        user_id=body.scope_id if scope_enum == Scope.USER else "",
    )
    resolver = ScopeResolver(scope_ctx, body.agent_id)

    try:
        resolver.validate_write_scope(scope_enum, body.scope_id)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))

    timer = StageTimer()

    try:
        embedding_client = request.app.state.embedding_client

        # Stage 1: Store raw content as seed (no compression — LOD truncation provides resolution)
        with timer.stage("store_seed"):
            seed = body.content.strip()
            seed_tokens = len(seed.split())

        # Stage 2: Vertex AI — embed the full content for vector search
        with timer.stage("vertex_embed"):
            embedding = (await embedding_client.embed([seed]))[0]

        # Stage 3: Persist — Redis (hot) + FAISS (search) + GCS (durable)
        with timer.stage("persist"):
            memory_id = body.existing_memory_id or uuid.uuid4().hex
            now = time.time()
            now_iso = _epoch_to_iso(now)

            node = MemoryNode(
                memory_id=memory_id,
                scope=body.scope,
                scope_id=body.scope_id,
                agent_id=body.agent_id,
                topic_id=body.topic_id,
                topic_label=body.topic_label,
                parent_topic_id=body.parent_topic_id,
                seed=seed,
                seed_tokens=seed_tokens,
                content_type=body.content_type,
                source_type=body.source_type,
                embedding=embedding,
                created_at=now_iso,
                updated_at=now_iso,
            )
            memory_store.save(node)

            faiss: FAISSSidecar = request.app.state.faiss_sidecar
            if faiss is not None:
                faiss.add_vector(
                    body.scope, body.scope_id, body.agent_id,
                    memory_id, embedding,
                )

            gcs_store: MemoryStore | None = request.app.state.gcs_store
            if gcs_store is not None:
                try:
                    gcs_store.save_sync(node)
                except Exception as gcs_err:
                    log.warning("gcs_save_failed", memory_id=memory_id, error=str(gcs_err))

        # Stage 4: Audit
        with timer.stage("audit_log"):
            AuditLogger.log_memory_access(
                scope_context=scope_ctx,
                agent_id=body.agent_id,
                memory_ids=[memory_id],
                operation="write",
            )

        # Record Prometheus metrics
        record_write_stages(timer.stages)
        WRITE_TOTAL.observe(timer.total_ms / 1000)
        SEED_TOKENS.observe(seed_tokens)

        log.info(
            "memory_created",
            memory_id=memory_id,
            scope=body.scope,
            agent_id=body.agent_id,
            seed_tokens=seed_tokens,
            **{f"t_{k}": round(v, 1) for k, v in timer.stages.items()},
            total_ms=round(timer.total_ms, 1),
        )

        return MemoryWriteResponse(
            memory_id=memory_id,
            embedding=embedding,
            seed=seed,
            seed_tokens=seed_tokens,
            content_type=body.content_type,
            source_type=body.source_type,
        )

    except Exception:
        WRITE_ERRORS.labels(error_type="internal").inc()
        log.exception("memory_write_unexpected_error")
        raise HTTPException(status_code=500, detail="Internal server error")


# ---------------------------------------------------------------------------
# GET /v1/memories — list memories
# ---------------------------------------------------------------------------

@router.get("/memories", response_model=MemoryListResponse)
async def list_memories(
    request: Request,
    scope: str = Query(...),
    scope_id: str = Query(...),
    agent_id: str = Query(...),
):
    memory_store: RedisMemoryStore = request.app.state.memory_store
    nodes = memory_store.list_by_scope(scope, scope_id, agent_id)
    matches = [_node_to_record(node) for node in nodes]
    return MemoryListResponse(memories=matches, total=len(matches))


# ---------------------------------------------------------------------------
# GET /v1/memories/{memory_id} — single memory
# ---------------------------------------------------------------------------

@router.get("/memories/{memory_id}", response_model=MemoryRecord)
async def get_memory(memory_id: str, request: Request):
    memory_store: RedisMemoryStore = request.app.state.memory_store
    node = memory_store.get(memory_id)
    if node is None:
        raise HTTPException(status_code=404, detail=f"Memory {memory_id!r} not found")
    return _node_to_record(node)


# ---------------------------------------------------------------------------
# DELETE /v1/memories/{memory_id}
# ---------------------------------------------------------------------------

@router.delete("/memories/{memory_id}", status_code=204)
async def delete_memory(memory_id: str, request: Request):
    memory_store: RedisMemoryStore = request.app.state.memory_store
    node = memory_store.get(memory_id)
    if node is None:
        raise HTTPException(status_code=404, detail=f"Memory {memory_id!r} not found")

    memory_store.delete(memory_id)

    scope_ctx = ScopeContext(
        platform=(node.scope == Scope.PLATFORM.value),
        org_id=node.scope_id if node.scope == Scope.ORG.value else "",
        tenant_id=node.scope_id if node.scope == Scope.TENANT.value else "",
        user_id=node.scope_id if node.scope == Scope.USER.value else "",
    )
    AuditLogger.log_memory_access(
        scope_context=scope_ctx,
        agent_id=node.agent_id,
        memory_ids=[memory_id],
        operation="delete",
    )

    log.info("memory_deleted", memory_id=memory_id)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _epoch_to_iso(ts: float) -> str:
    from datetime import datetime, timezone
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def _node_to_record(node: MemoryNode) -> MemoryRecord:
    return MemoryRecord(
        memory_id=node.memory_id,
        scope=node.scope,
        scope_id=node.scope_id,
        agent_id=node.agent_id,
        topic_id=node.topic_id,
        topic_label=node.topic_label,
        parent_topic_id=node.parent_topic_id,
        content_type=getattr(node, "content_type", "knowledge"),
        source_type=getattr(node, "source_type", "system"),
        seed=node.seed,
        seed_tokens=node.seed_tokens,
        created_at=node.created_at,
        updated_at=node.updated_at,
    )
