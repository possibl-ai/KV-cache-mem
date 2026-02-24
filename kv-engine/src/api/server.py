"""
Context Engine API Server

Components:
- Redis memory store (hot)
- GCS memory store (durable)
- FAISS sidecar (vector search)
- Vertex AI embeddings (Qwen3-4B)
- vLLM inference (Qwen3-8B with prefix caching)
- Reconciliation health probes
- Prometheus metrics
"""

from __future__ import annotations

import os
import uuid
from contextlib import asynccontextmanager

import httpx
import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import make_asgi_app

from src.config import Scope
from src.inference import TierRouter, ModelTierConfig, PrefixAssembler
from src.inference.embedding import VertexEmbeddingClient
from src.memory.redis_store import RedisMemoryStore
from src.memory.faiss_sidecar import FAISSSidecar
from src.memory.store import MemoryNode, MemoryStore
from src.memory.model_registry import ModelRegistry

from .routes import generate, memories, embed, lod

log = structlog.get_logger(__name__)

EMBEDDING_DIM = 2560


def _load_tier_configs() -> dict[str, ModelTierConfig]:
    vllm_tier2 = os.getenv("VLLM_TIER2_URL", "http://vllm-tier2:8000")
    model_name = os.getenv("BALANCED_MODEL", "Qwen/Qwen3-14B-AWQ")
    return {
        "fast": ModelTierConfig(
            model_id="fast",
            hf_model_name=model_name,
            vllm_url=os.getenv("VLLM_TIER1_URL", vllm_tier2),
            max_model_len=4096,
            target_latency_ms=800,
            use_cases=("embedding", "compression", "chat"),
        ),
        "balanced": ModelTierConfig(
            model_id="balanced",
            hf_model_name=model_name,
            vllm_url=vllm_tier2,
            max_model_len=4096,
            target_latency_ms=2000,
            use_cases=("chat", "reasoning"),
        ),
    }


def _load_faiss_from_redis(
    redis_store: RedisMemoryStore,
    faiss: FAISSSidecar,
) -> int:
    """Load all existing memory embeddings from Redis into FAISS on startup."""
    count = 0
    all_nodes = redis_store.all_nodes()
    for node in all_nodes.values():
        if node.embedding and len(node.embedding) == EMBEDDING_DIM:
            faiss.add_vector(
                node.scope, node.scope_id, node.agent_id,
                node.memory_id, node.embedding,
            )
            count += 1
    return count


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("startup_begin")

    # Tier router + prefix assembler
    tier_configs = _load_tier_configs()
    app.state.tier_router = TierRouter(tier_configs)
    app.state.prefix_assembler = PrefixAssembler()

    # Embedding client (Vertex AI)
    app.state.embedding_client = VertexEmbeddingClient()

    # Redis memory store (hot)
    redis_host = os.getenv("REDIS_HOST", "localhost")
    redis_port = int(os.getenv("REDIS_PORT", "6379"))
    app.state.memory_store = RedisMemoryStore(host=redis_host, port=redis_port)

    # GCS memory store (durable)
    gcs_bucket = os.getenv("GCS_BUCKET", "")
    if gcs_bucket:
        app.state.gcs_store = MemoryStore(gcs_bucket)
        log.info("gcs_store_enabled", bucket=gcs_bucket)
    else:
        app.state.gcs_store = None
        log.warning("gcs_store_disabled", reason="GCS_BUCKET not set")

    # FAISS sidecar (vector search)
    app.state.faiss_sidecar = FAISSSidecar(dimension=EMBEDDING_DIM)
    faiss_count = _load_faiss_from_redis(app.state.memory_store, app.state.faiss_sidecar)
    log.info("faiss_loaded_from_redis", vectors=faiss_count)

    # Model registry
    model_name = os.getenv("BALANCED_MODEL", "Qwen/Qwen3-14B-AWQ")
    app.state.model_registry = ModelRegistry()
    app.state.model_registry.register_model("balanced", model_name)

    log.info(
        "startup_complete",
        tiers=list(tier_configs.keys()),
        redis=redis_host,
        gcs=gcs_bucket or "disabled",
        faiss_vectors=faiss_count,
    )

    yield

    log.info("shutdown_begin")
    await app.state.tier_router.aclose()
    log.info("shutdown_complete")


app = FastAPI(title="Context Engine", version="2.0.0", lifespan=lifespan)

metrics_app = make_asgi_app()
app.mount("/metrics", metrics_app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(generate.router, prefix="/v1")
app.include_router(memories.router, prefix="/v1")
app.include_router(embed.router, prefix="/v1")
app.include_router(lod.router, prefix="/v1")


@app.get("/")
async def root():
    return {"service": "context-engine", "version": "2.0.0"}


# ---------------------------------------------------------------------------
# Health endpoints
# ---------------------------------------------------------------------------

@app.get("/v1/health")
async def health_check():
    vllm_ok = False
    embedding_ok = False
    redis_ok = False
    faiss_ok = False

    tier_configs = _load_tier_configs()
    vllm_url = next(iter(tier_configs.values())).vllm_url

    async with httpx.AsyncClient(timeout=5.0) as client:
        try:
            resp = await client.get(f"{vllm_url}/health")
            vllm_ok = resp.status_code == 200
        except Exception:
            pass

    try:
        embedding_client: VertexEmbeddingClient = app.state.embedding_client
        _ = await embedding_client.embed(["health"])
        embedding_ok = True
    except Exception:
        pass

    try:
        redis_ok = app.state.memory_store.ping()
    except Exception:
        pass

    faiss: FAISSSidecar = app.state.faiss_sidecar
    faiss_ok = faiss is not None

    all_ok = vllm_ok and embedding_ok and redis_ok
    status = "healthy" if all_ok else "degraded"
    return {
        "status": status,
        "vllm": vllm_ok,
        "embedding": embedding_ok,
        "redis": redis_ok,
        "faiss_loaded": faiss_ok,
    }


@app.get("/v1/health/deep")
async def health_deep():
    store: RedisMemoryStore = app.state.memory_store
    faiss: FAISSSidecar = app.state.faiss_sidecar
    test_id = f"_healthcheck_{uuid.uuid4().hex[:8]}"

    try:
        node = MemoryNode(
            memory_id=test_id,
            scope="platform",
            scope_id="healthcheck",
            agent_id="healthcheck",
            topic_id="healthcheck",
            topic_label="health-check probe",
            seed="health check seed",
            seed_tokens=3,
            embedding=[0.0] * EMBEDDING_DIM,
        )
        store.save(node)
        faiss.add_vector("platform", "healthcheck", "healthcheck", test_id, node.embedding)

        loaded = store.get(test_id)
        if loaded is None:
            return {"status": "unhealthy", "error": "redis read-back failed"}

        results = faiss.search(
            [("platform", "healthcheck")], "healthcheck",
            [node.embedding], k=1,
        )
        faiss_found = any(r.memory_id == test_id for r in results)

        store.delete(test_id)
        faiss.remove_vector("platform", "healthcheck", "healthcheck", test_id)

        return {
            "status": "healthy",
            "redis": True,
            "faiss": faiss_found,
            "gcs": app.state.gcs_store is not None,
        }

    except Exception as exc:
        log.error("health_deep_failed", error=str(exc))
        return {"status": "unhealthy", "error": str(exc)}
