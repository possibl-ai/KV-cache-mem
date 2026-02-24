# KV-Engine — KV-Cache Memory Service

A standalone GCP service that provides infinite-context memory for LLM agents via KV-cache injection. Replaces text-based context assembly with pre-computed attention geometry. Each memory node stores a single information-prioritized seed, truncated by a continuous LOD allocator based on semantic distance. Designed for multi-tenant deployment with the RCRT ring-fencing hierarchy (Platform > Org > Tenant > User).

## Architecture

- **API server** — FastAPI + gRPC, routes, auth, scoping, audit
- **Model tier pool** — vLLM deployments (fast/balanced/powerful) with prefix caching + local SSD
- **LOD allocator** — Player position, L18 viewpoints, distance → positions → seed truncation, budget fitting
- **FAISS sidecar** — In-process per-tenant indexes for hot-path LOD queries
- **GCS storage** — Seeds, embeddings, KV tensors (per-agent, per-model paths)
- **Write worker** — Pub/Sub consumer, memory compression via fast tier
- **Reconciliation** — Write-then-verify, GCS/vector/KV consistency, scope audit

## Quick Start

```bash
# Deploy infrastructure
cd deploy/terraform && terraform init && terraform apply

# Deploy to GKE
kubectl apply -f deploy/k8s/namespace.yaml
kubectl apply -f deploy/k8s/

# Local development
pip install -r requirements.txt
uvicorn src.api.server:app --reload
```

## API Overview

| Endpoint | Description |
|----------|-------------|
| `POST /v1/generate` | Context-aware generation (read path) |
| `POST /v1/memories` | Write/update memory nodes (write path) |
| `POST /v1/embed` | Get embeddings |
| `POST /v1/lod/compute` | Compute LOD allocation (debug) |
| `GET /v1/health` | Health check |
| `GET /v1/health/deep` | End-to-end verification |

## Key Design Decisions

- **Single information-prioritized seed per node**, truncated by position count (no R0/R1/R2/R3 layers)
- **Continuous LOD**: distance → positions → seed truncation
- **Physically separate FAISS indexes per tenant** (RLS equivalent)
- **Conversation hot buffer** for write-path latency gap
- **Single model for Phase 1**, multi-tier when demand requires
- **KV-Engine resolves goal/task embeddings internally** (RCRT passes topic IDs, not embeddings)
- **Agents have isolated memory fields** but shared player position visibility

## Project Structure

```
kv-engine/
├── proto/
│   └── kv_engine/v1/
│       ├── service.proto          # gRPC service definition
│       ├── memory.proto           # Memory node messages
│       └── lod.proto              # LOD allocation messages
├── src/
│   ├── api/
│   │   ├── server.py              # FastAPI + gRPC server
│   │   ├── routes/
│   │   │   ├── generate.py        # /v1/generate
│   │   │   ├── memories.py        # /v1/memories CRUD
│   │   │   ├── embed.py           # /v1/embed
│   │   │   └── lod.py             # /v1/lod/compute
│   │   └── middleware/
│   │       ├── auth.py            # API key / IAM auth
│   │       ├── scoping.py         # Ring-fence scope resolution + agent isolation
│   │       └── audit.py           # Cross-scope access audit logging
│   ├── inference/
│   │   ├── client.py              # vLLM client (per-tier connection pool)
│   │   ├── prefix.py              # Prefix assembly + ordering
│   │   └── tier_router.py        # Route request to appropriate tier
│   ├── lod/
│   │   ├── allocator.py          # LOD allocation engine
│   │   ├── player_position.py    # Player position computation
│   │   ├── viewpoints.py         # L18 viewpoint generation
│   │   └── budget.py             # Budget fitting (demote/promote)
│   ├── memory/
│   │   ├── store.py              # GCS read/write for seeds + metadata (model-agnostic)
│   │   ├── kv_store.py           # Per-model KV tensor storage (GCS, partitioned by model ID)
│   │   ├── kv_offload.py         # vLLM KV offloading connector GCS backend
│   │   ├── local_cache.py        # Local SSD cache on GPU nodes for hot KV tensors
│   │   ├── faiss_sidecar.py      # In-process FAISS index for hot-path LOD queries
│   │   ├── index.py              # Vertex AI Matching Engine client (cross-scope, backup)
│   │   └── model_registry.py     # Track active model IDs per tier, KV invalidation on model swap
│   ├── reconciliation/
│   │   ├── verifier.py           # Write-then-verify: confirm memory queryable after write
│   │   ├── consistency.py       # Periodic check: GCS seeds vs vector index vs KV store
│   │   ├── scope_audit.py       # Verify no cross-tenant data in tenant-scoped indexes
│   │   └── health.py            # End-to-end probe: write test memory, query, verify scope, delete
│   ├── worker/
│   │   ├── write_worker.py       # Pub/Sub consumer (breadcrumb-created subscription)
│   │   └── compression.py       # Seed generation via fast-tier model
│   └── config/
│       ├── models.yaml           # Model tier definitions
│       └── defaults.yaml         # Default LOD config, thresholds
├── deploy/
│   ├── terraform/
│   │   ├── main.tf               # GKE, GCS, Pub/Sub, Vertex AI, networking
│   │   ├── gpu_pools.tf          # GPU node pool definitions
│   │   └── variables.tf
│   ├── k8s/
│   │   ├── api-deployment.yaml
│   │   ├── vllm-tier1.yaml
│   │   ├── vllm-tier2.yaml
│   │   ├── vllm-tier3.yaml
│   │   ├── worker-deployment.yaml
│   │   └── hpa/
│   └── docker/
│       ├── Dockerfile.api
│       ├── Dockerfile.worker
│       └── Dockerfile.vllm
├── tests/
├── requirements.txt
└── README.md
```
