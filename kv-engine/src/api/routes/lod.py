from __future__ import annotations

from typing import Optional

import structlog
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from src.api.middleware.scoping import ScopeContext, ScopeResolver
from src.lod import LODAllocator
from src.memory.store import MemoryNode

log = structlog.get_logger(__name__)
router = APIRouter(tags=["lod"])


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class LODComputeRequest(BaseModel):
    scope: ScopeContext
    agent_id: str
    query_embedding: list[float]
    goal_topic_ids: list[str] = Field(default_factory=list)
    task_topic_ids: list[str] = Field(default_factory=list)
    lod_config: dict = Field(default_factory=dict)
    position_budget: int = 4096


class LODAllocationResponse(BaseModel):
    memory_id: str
    positions: int
    distance: float
    topic_label: str
    resolution_band: str
    seed_tokens: int


class LODComputeResponse(BaseModel):
    allocations: list[LODAllocationResponse]
    total_positions: int
    budget_remaining: int


# ---------------------------------------------------------------------------
# POST /v1/lod/compute
# ---------------------------------------------------------------------------

@router.post("/lod/compute", response_model=LODComputeResponse)
async def compute_lod(body: LODComputeRequest, request: Request):
    memory_store: dict = request.app.state.memory_store

    try:
        resolver = ScopeResolver(body.scope, body.agent_id)
        accessible_scopes = resolver.resolve_accessible_scopes()
        scope_set = {(s.value, sid) for s, sid in accessible_scopes}

        # Collect accessible memory nodes
        nodes: list[MemoryNode] = []
        for _mid, node in memory_store.items():
            if isinstance(node, dict):
                node_key = (node.get("scope"), node.get("scope_id"))
                agent_match = node.get("agent_id") == body.agent_id
            else:
                node_key = (node.scope, node.scope_id)
                agent_match = node.agent_id == body.agent_id

            if node_key not in scope_set or not agent_match:
                continue

            if isinstance(node, MemoryNode):
                nodes.append(node)
            else:
                nodes.append(MemoryNode(**{
                    k: v for k, v in node.items()
                    if k in MemoryNode.__dataclass_fields__
                }))

        # Resolve goal/task embeddings from topic IDs
        def _lookup_embeddings(topic_ids: list[str]) -> list[list[float]]:
            embeddings: list[list[float]] = []
            for tid in topic_ids:
                for n in nodes:
                    if n.topic_id == tid and n.embedding is not None:
                        embeddings.append(n.embedding)
                        break
            return embeddings

        goal_embeddings = _lookup_embeddings(body.goal_topic_ids)
        task_embeddings = _lookup_embeddings(body.task_topic_ids)

        allocator = LODAllocator(body.lod_config)
        allocations, _player_pos = allocator.allocate(
            query_embedding=body.query_embedding,
            memory_nodes=nodes,
            goal_embeddings=goal_embeddings or None,
            task_embeddings=task_embeddings or None,
            position_budget=body.position_budget,
        )

        response_allocs = [
            LODAllocationResponse(
                memory_id=a.memory_id,
                positions=a.positions,
                distance=a.distance,
                topic_label=a.topic_label,
                resolution_band=a.resolution_band,
                seed_tokens=a.seed_tokens,
            )
            for a in allocations
        ]

        total_positions = sum(a.positions for a in allocations)

        return LODComputeResponse(
            allocations=response_allocs,
            total_positions=total_positions,
            budget_remaining=body.position_budget - total_positions,
        )

    except Exception:
        log.exception("lod_compute_error")
        raise HTTPException(status_code=500, detail="Internal server error")
