from __future__ import annotations

import time
import uuid
from typing import Optional

import structlog
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from src.api.middleware.audit import AuditLogger
from src.api.middleware.metrics import (
    GENERATE_ERRORS, GENERATE_TOTAL, MEMORY_COUNT, POSITIONS_USED, VLLM_TOKENS,
    record_generate_stages,
)
from src.api.middleware.scoping import ScopeContext, ScopeResolver
from src.api.middleware.timing import StageTimer
from src.inference import PrefixAssembler, TierRouter, VLLMError
from src.lod import LODAllocator
from src.lod.player_position import compute_conversation_centroid
from src.memory.faiss_sidecar import FAISSSidecar
from src.memory.redis_store import RedisMemoryStore
from src.memory.store import MemoryNode

log = structlog.get_logger(__name__)
router = APIRouter(tags=["generate"])


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class AgentConfig(BaseModel):
    personality_seed: str
    tool_definitions: list[dict] = Field(default_factory=list)
    lod_config: dict = Field(default_factory=dict)
    agent_id: str


class GenerateRequest(BaseModel):
    scope: ScopeContext
    query: str
    conversation_turns: list[dict] = Field(default_factory=list)
    agent_config: AgentConfig
    goal_topic_ids: list[str] = Field(default_factory=list)
    task_topic_ids: list[str] = Field(default_factory=list)
    pinned_memory_ids: list[str] = Field(default_factory=list)
    previous_player_position: Optional[list[float]] = None
    model_tier: str = "balanced"
    max_tokens: int = 500
    temperature: float = 0.7
    position_budget: int = 4096


class AllocationTrace(BaseModel):
    node_id: str
    topic: str
    positions: int
    seed_tokens: int
    distance: float
    resolution_band: str


class GenerateTrace(BaseModel):
    request_id: str
    stage_timings_ms: dict[str, float]
    accessible_scopes: list[dict]
    allocations: list[AllocationTrace]
    memories_searched: int
    total_positions_used: int
    position_budget: int
    prompt_tokens: int
    completion_tokens: int
    elapsed_ms: float
    player_position: Optional[list[float]] = None


class GenerateResponse(BaseModel):
    text: Optional[str] = None
    tool_calls: Optional[list[dict]] = None
    model_used: str
    tokens_processed: dict
    cache_positions_used: int = 0
    trace: GenerateTrace


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _resolution_band(positions: int) -> str:
    if positions >= 100:
        return "R3"
    if positions >= 30:
        return "R2"
    if positions >= 10:
        return "R1"
    if positions >= 5:
        return "R0"
    return "skipped"


def _truncate_seed(seed: str, positions: int) -> str:
    tokens = seed.split()
    return " ".join(tokens[:positions])


# ---------------------------------------------------------------------------
# Handler
# ---------------------------------------------------------------------------

@router.post("/generate", response_model=GenerateResponse)
async def generate(body: GenerateRequest, request: Request):
    request_id = uuid.uuid4().hex[:12]
    timer = StageTimer()

    tier_router: TierRouter = request.app.state.tier_router
    assembler: PrefixAssembler = request.app.state.prefix_assembler
    memory_store: RedisMemoryStore = request.app.state.memory_store
    faiss: FAISSSidecar = request.app.state.faiss_sidecar

    try:
        # Stage 1: Embed query + conversation turns (batched)
        with timer.stage("vertex_embed"):
            embedding_client = request.app.state.embedding_client
            texts_to_embed = [body.query]
            conv_texts = [t["content"] for t in body.conversation_turns[-6:] if t.get("content")]
            texts_to_embed.extend(conv_texts)
            all_embeddings = await embedding_client.embed(texts_to_embed)
            query_embedding = all_embeddings[0]

            conversation_centroid = None
            if conv_texts:
                turn_embeddings = all_embeddings[1:]
                conversation_centroid = compute_conversation_centroid(turn_embeddings)

        # Stage 2: FAISS search + load pinned items
        with timer.stage("faiss_search"):
            resolver = ScopeResolver(body.scope, body.agent_config.agent_id)
            accessible_scopes = resolver.resolve_accessible_scopes()
            scope_tuples = [(s.value, sid) for s, sid in accessible_scopes]

            search_results = faiss.search(
                scope_tuples, body.agent_config.agent_id,
                [query_embedding], k=100,
            )

            node_ids = [sr.memory_id for sr in search_results]

            pinned_ids = body.pinned_memory_ids or []
            all_ids = list(dict.fromkeys(pinned_ids + node_ids))
            batch = memory_store.get_batch(all_ids)

            pinned_nodes: list[MemoryNode] = [batch[mid] for mid in pinned_ids if mid in batch]
            pinned_id_set = {n.memory_id for n in pinned_nodes}
            memory_nodes: list[MemoryNode] = [batch[mid] for mid in node_ids if mid in batch and mid not in pinned_id_set]

        # Resolve goal/task embeddings from memory field
        all_available = pinned_nodes + memory_nodes

        def _lookup_embeddings(topic_ids: list[str]) -> list[list[float]]:
            embeddings: list[list[float]] = []
            for tid in topic_ids:
                for n in all_available:
                    if n.topic_id == tid and n.embedding is not None:
                        embeddings.append(n.embedding)
                        break
            return embeddings

        goal_embeddings = _lookup_embeddings(body.goal_topic_ids)
        task_embeddings = _lookup_embeddings(body.task_topic_ids)

        # Stage 3: LOD allocation (pinned items get full resolution, rest via L18 viewpoints)
        with timer.stage("lod_allocate"):
            pinned_positions = sum(n.seed_tokens for n in pinned_nodes)
            remaining_budget = max(0, body.position_budget - pinned_positions)

            allocator = LODAllocator(body.agent_config.lod_config)
            lod_allocations, player_pos = allocator.allocate(
                query_embedding=query_embedding,
                memory_nodes=memory_nodes,
                goal_embeddings=goal_embeddings or None,
                task_embeddings=task_embeddings or None,
                conversation_centroid=conversation_centroid,
                previous_position=body.previous_player_position,
                momentum_factor=body.agent_config.lod_config.get("momentum_factor", 0.15),
                position_budget=remaining_budget,
            )

        # Stage 4: Assemble prompt
        with timer.stage("prefix_assemble"):
            memory_layers: list[dict] = []
            allocation_traces: list[AllocationTrace] = []

            for pnode in pinned_nodes:
                memory_layers.append({
                    "scope": pnode.scope,
                    "topic_label": pnode.topic_label,
                    "seed": pnode.seed,
                    "positions": pnode.seed_tokens,
                    "content_type": getattr(pnode, "content_type", "knowledge"),
                    "pinned": True,
                })
                allocation_traces.append(AllocationTrace(
                    node_id=pnode.memory_id,
                    topic=pnode.topic_label,
                    positions=pnode.seed_tokens,
                    seed_tokens=pnode.seed_tokens,
                    distance=0.0,
                    resolution_band="pinned",
                ))

            for alloc in lod_allocations:
                node = batch.get(alloc.memory_id)
                if node is None:
                    continue

                memory_layers.append({
                    "scope": node.scope,
                    "topic_label": alloc.topic_label,
                    "seed": node.seed,
                    "positions": alloc.positions,
                    "content_type": getattr(node, "content_type", "knowledge"),
                    "pinned": False,
                })

                allocation_traces.append(AllocationTrace(
                    node_id=alloc.memory_id,
                    topic=alloc.topic_label,
                    positions=alloc.positions,
                    seed_tokens=alloc.seed_tokens,
                    distance=alloc.distance,
                    resolution_band=_resolution_band(alloc.positions),
                ))

            tools = body.agent_config.tool_definitions or None
            messages = assembler.assemble(
                personality_seed=body.agent_config.personality_seed,
                memory_entries=memory_layers,
                conversation_turns=body.conversation_turns,
                query=body.query + " /no_think",
            )

        # Stage 5: vLLM inference
        with timer.stage("vllm_generate"):
            client = tier_router.get_client(body.model_tier)
            result = await client.generate(
                messages=messages,
                max_tokens=body.max_tokens,
                temperature=body.temperature,
                tools=tools,
            )

        # Stage 6: Audit
        with timer.stage("audit_log"):
            total_positions = pinned_positions + sum(a.positions for a in lod_allocations)
            AuditLogger.log_memory_access(
                scope_context=body.scope,
                agent_id=body.agent_config.agent_id,
                memory_ids=[a.memory_id for a in lod_allocations] + [n.memory_id for n in pinned_nodes],
                operation="read",
            )

        # Record Prometheus metrics
        usage = result.get("usage", {})
        prompt_tokens = usage.get("prompt_tokens", 0)
        completion_tokens = usage.get("completion_tokens", 0)

        record_generate_stages(timer.stages)
        GENERATE_TOTAL.observe(timer.total_ms / 1000)
        MEMORY_COUNT.observe(len(memory_nodes) + len(pinned_nodes))
        POSITIONS_USED.observe(total_positions)
        VLLM_TOKENS.labels(direction="prompt").observe(prompt_tokens)
        VLLM_TOKENS.labels(direction="completion").observe(completion_tokens)

        log.info(
            "generate_complete",
            request_id=request_id,
            model_tier=body.model_tier,
            memories_used=len(allocation_traces),
            pinned=len(pinned_nodes),
            total_positions=total_positions,
            **{f"t_{k}": round(v, 1) for k, v in timer.stages.items()},
            total_ms=round(timer.total_ms, 1),
        )

        return GenerateResponse(
            text=result["text"],
            tool_calls=result["tool_calls"],
            model_used=body.model_tier,
            tokens_processed=usage,
            cache_positions_used=total_positions,
            trace=GenerateTrace(
                request_id=request_id,
                stage_timings_ms={k: round(v, 1) for k, v in timer.stages.items()},
                accessible_scopes=[
                    {"scope": s.value, "scope_id": sid}
                    for s, sid in accessible_scopes
                ],
                allocations=allocation_traces,
                memories_searched=len(memory_nodes),
                total_positions_used=total_positions,
                position_budget=body.position_budget,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                elapsed_ms=round(timer.total_ms, 1),
                player_position=player_pos,
            ),
        )

    except ValueError as exc:
        GENERATE_ERRORS.labels(error_type="validation").inc()
        raise HTTPException(status_code=400, detail=str(exc))
    except VLLMError as exc:
        GENERATE_ERRORS.labels(error_type="vllm").inc()
        log.error("generate_vllm_error", request_id=request_id, error=str(exc))
        raise HTTPException(status_code=502, detail=str(exc))
    except Exception:
        GENERATE_ERRORS.labels(error_type="internal").inc()
        log.exception("generate_unexpected_error", request_id=request_id)
        raise HTTPException(status_code=500, detail="Internal server error")
