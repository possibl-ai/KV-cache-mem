---
name: KV-Engine GCP Service
overview: Design a standalone GCP service ("KV-Engine") that replaces RCRT's text-based context assembly with KV-cache-native inference. The service owns its own vector index, LOD allocation, multi-tier model hosting, and memory management — exposing a clean API that RCRT (and other consumers) call for context-aware generation. Designed for hundreds of tenants with the RCRT ring-fencing hierarchy (Platform > Org > Tenant > User).
todos:
  - id: phase1-infra
    content: "Phase 1: GKE cluster + Terraform for GPU node pools (L4), GCS, Pub/Sub subscription, Vertex AI Matching Engine, local SSD"
    status: completed
  - id: phase1-api
    content: "Phase 1: FastAPI server with /v1/generate (with conversation_turns hot buffer + tool_calls response), /v1/memories, /v1/embed + gRPC"
    status: completed
  - id: phase1-vllm
    content: "Phase 1: vLLM deployment for Tier 2 (Qwen3-32B on L4) with prefix caching + local SSD KV cache"
    status: completed
  - id: phase1-storage
    content: "Phase 1: GCS storage (per-agent, per-model KV paths) + per-tenant FAISS indexes + Vertex AI for backup + GCS IAM per tenant"
    status: completed
  - id: phase1-context
    content: "Phase 1: Context assembly with scope-ordered prefix replay, conversation hot buffer, per-agent memory fields"
    status: completed
  - id: phase1-isolation
    content: "Phase 1: Tenant isolation — physically separate FAISS indexes per tenant, GCS IAM per prefix, cross-scope audit logging, scope violation probes"
    status: completed
  - id: phase1-reconciliation
    content: "Phase 1: Reconciliation — write-then-verify, GCS/vector/KV consistency, scope audit (no cross-tenant data in tenant indexes), health probes"
    status: completed
  - id: phase1-rcrt
    content: "Phase 1: RCRT integration — context builder calls KV-Engine, tool loop stays in RCRT, agent config passed flat"
    status: completed
  - id: phase2-lod
    content: "Phase 2: Full LOD allocator (player position, L18 viewpoints, distance-to-resolution, budget fitting, hot buffer dedup)"
    status: completed
  - id: phase2-tiers
    content: "Phase 2: Add Tier 1 (Qwen3-30B-A3B MoE on T4) and Tier 3 (Qwen3-235B-A22B on A100) with tier routing + lazy KV per tier"
    status: completed
  - id: phase2-write
    content: "Phase 2: Write worker — Pub/Sub subscription on breadcrumb-created, memory compression via fast tier, pre-gen shared caches"
    status: completed
  - id: phase2-kv-offload
    content: "Phase 2: vLLM KV offloading connector with GCS backend for persistent KV storage + retrieval"
    status: completed
  - id: phase3-scale
    content: "Phase 3: HPA autoscaling, cache warming on startup, monitoring, spot GPUs, embedding migration runbook"
    status: completed
isProject: false
---

# KV-Engine — GCP KV-Cache Memory Service

## What This Replaces in RCRT

The KV-Engine absorbs and replaces four existing RCRT components:

- **Context Builder** (`internal/context/builder.go`) — LOD allocation + context assembly moves into KV-Engine
- **FAISS Service** (`faiss-service/main.py`) — vector search with scope inheritance moves into KV-Engine
- **Embedding Service** (Qwen3-4B container) — embeddings extracted from inference model's forward pass
- **Storyteller LLM calls** (Haiku API) — local model with injected caches does compression

RCRT retains: orchestration, Pub/Sub event routing, breadcrumb storage, agent definitions (resolved with scope inheritance), tool execution loop, dashboard/trace UI, and the decision of *when* to call the KV-Engine. KV-Engine owns memory, context, and inference — it decides *what context to inject* and *generates the response*. RCRT handles everything before and after: agent resolution, tool calls, response routing.

---

## Architecture

```mermaid
flowchart TD
    subgraph rcrt [RCRT - Existing System]
        Orchestrator[Orchestrator]
        ToolExecutor[Tool Executor]
        PubSub[Cloud Pub/Sub]
        Breadcrumbs[Postgres Breadcrumbs]
        Dashboard[Trace UI Dashboard]
    end

    subgraph kvengine [KV-Engine - New GCP Service]
        API[API Gateway - FastAPI + gRPC]

        subgraph inference [Model Tier Pool - GKE GPU Nodes]
            Tier1["Tier 1: Qwen3-30B-A3B MoE (T4)"]
            Tier2["Tier 2: Qwen3-32B (L4)"]
            Tier3["Tier 3: Qwen3-235B-A22B / DeepSeek-R1 (A100)"]
            LocalSSD[Local SSD - Hot KV cache]
        end

        subgraph core [Core Services]
            LOD[LOD Allocator]
            ContextAssembler[Context Assembler]
            ScopeResolver[Scope Resolver]
            KVOffload["KV Offload Manager (vLLM connector)"]
            Reconciler[Reconciliation Service]
        end

        subgraph storage [Storage Layer]
            FAISSSidecar["FAISS Sidecar (hot path LOD queries)"]
            VertexAI["Vertex AI Matching Engine (cross-scope discovery)"]
            GCS["GCS - Seeds + KV tensors + Metadata"]
            Redis["Redis (Memorystore) - Momentum + hot metadata"]
        end

        WriteWorker[Write Worker - Pub/Sub consumer]
    end

    Orchestrator -->|"gRPC: Generate\n(includes conversation_turns)"| API
    Orchestrator <-->|"tool calls / observations"| ToolExecutor
    PubSub -->|"breadcrumb-created topic"| WriteWorker
    API --> ScopeResolver
    ScopeResolver --> FAISSSidecar
    API --> LOD
    LOD --> FAISSSidecar
    LOD --> ContextAssembler
    ContextAssembler --> LocalSSD
    ContextAssembler --> GCS
    ContextAssembler --> KVOffload
    KVOffload --> inference
    WriteWorker --> inference
    WriteWorker --> KVOffload
    WriteWorker --> FAISSSidecar
    WriteWorker --> VertexAI
    WriteWorker --> GCS
    Reconciler --> FAISSSidecar
    Reconciler --> VertexAI
    Reconciler --> GCS
    API -->|"trace data"| Orchestrator
    Orchestrator --> Breadcrumbs
    Orchestrator --> Dashboard
```



---

## Infinite Context Model

There are no chat sessions in this system. There is only the **memory field**.

The model's context window (32K-128K positions) is a **rendering budget**, not a history limit. The LOD allocator distributes those positions across the entire memory field -- recent and ancient alike -- based on semantic distance from the current query, not recency.

**How "conversation history" works without sessions:**

- Every exchange (user message + agent response) is immediately processed into the memory field via the write path. It becomes one or more memory nodes, each with a single information-prioritized seed, an embedding, and optionally a KV-cache.
- On the next request, the LOD allocator naturally gives recent exchanges more positions (more of their seed included) because they are semantically close to the current query.
- Older exchanges have been compressed into topic memory nodes. They surface at whatever position count their distance warrants. A conversation from 6 months ago gets full seed inclusion if the user asks about that topic.
- Nothing is ever thrown away. Resolution just decreases with distance.
- RCRT "sessions" are UX metadata tags on breadcrumbs for threading in the dashboard. The KV-Engine never sees or uses them.

### Conversation Hot Buffer

The write path takes 2-15 seconds to compress an exchange into a memory node. If the user sends two messages 3 seconds apart, the first exchange's memory node is not ready yet. Additionally, LLMs need structured user/assistant/tool message format for proper turn-taking, and tool call/observation loops within a single turn must be preserved verbatim.

**Solution:** The `/v1/generate` API accepts a `conversation_turns` field -- the last N raw structured messages (user/assistant/tool) from RCRT. These go directly into the assembled context alongside LOD memory, in standard chat format. They are NOT compressed through the memory field.

```
Assembled context structure:
─────────────────────────────────────────────────────────
[AGENT PERSONALITY SEED]     ← static
[PLATFORM/ORG/TENANT/USER MEMORIES @ LOD]  ← from memory field
[CONVERSATION HOT BUFFER]    ← last N raw turns from RCRT, structured messages
[USER QUERY]                 ← new request
─────────────────────────────────────────────────────────
```

As the write path processes exchanges into memory nodes, they naturally appear in the LOD memory field on subsequent requests. The hot buffer provides instant availability for the most recent turns that haven't been compressed yet. There is overlap -- a turn may appear in both the hot buffer and the memory field. The LOD allocator deduplicates by skipping memory nodes whose source breadcrumb IDs match any turn in the hot buffer.

**What this means for the architecture:**

- The memory field is the long-term, infinite context system
- The hot buffer is a small window (10-20 raw turns) for immediate conversational coherence
- No "conversation cache manager" or growing session -- the hot buffer is passed in per-request by RCRT, not managed by KV-Engine
- Player position momentum (stored in Redis per user) provides continuity across the boundary between hot buffer and memory field
- The write path must be fast enough that the hot buffer stays small (target: < 2 seconds async per exchange)

---

## Data Ring-Fencing and Tenant Isolation

### Scope Hierarchy

The RCRT 4-level hierarchy maps directly to cache scoping:

```
Platform    ─── visible to EVERYONE
  Org       ─── visible to all tenants in org + platform
    Tenant  ─── visible to all users in tenant + org + platform
      User  ─── visible to ONLY this user + tenant + org + platform
```

### Per-Agent Memory Fields

Each agent has its own separate memory field. The `chat` agent has its own memory nodes about conversations. The `pa-monitor` agent has its own memories about scheduled tasks. They do NOT share a memory pool -- without agent isolation, the LOD allocator for one agent would find irrelevant nodes from another agent, polluting the semantic space and wasting budget.

`agent_id` is a first-class dimension throughout:

- Every memory node has an `agent_id` field
- Vector index queries filter: `scope IN (...) AND agent_id = "{agent_id}"`
- GCS layout is partitioned by agent
- The `/v1/generate` API uses the agent ID from `agent_config`
- The `/v1/memories` write API requires an `agent_id` field
- LOD config (weights, thresholds) is per-agent, matching RCRT's `agent.ContextConfig`

**Scaling implication:** 10K nodes per agent per tenant with 2 model tiers = 200-400 GB KV storage per agent per tenant at the extreme. In practice, lazy KV generation means most distant nodes (receiving only a few positions) only store seed text (~2-5 KB), never generating KV-caches. Only nodes that receive high position allocations -- the active working set -- incur KV storage cost.

### RLS Equivalent: Scope-Partitioned Storage

RCRT enforces tenant isolation at the PostgreSQL level with Row-Level Security. Every query runs through RLS policies that check `current_setting('app.current_tenant_id')`. A bad query returns empty results, not another tenant's data.

The KV-Engine uses GCS, vector indexes, and Redis -- none of which have database-level row security. **Application-level filtering alone is not sufficient.** A bug in the scope resolver or a missing filter would leak memories across tenants. This is a security regression that must be addressed structurally, not just with careful coding.

**Solution: physically separate indexes per tenant with shared scope inheritance.**

```mermaid
flowchart TD
    subgraph shared [Shared Indexes - Read-only for tenants]
        PlatformFAISS["Platform FAISS index"]
        OrgFAISS["Org FAISS index (per org)"]
    end

    subgraph isolated [Tenant-Isolated Indexes]
        T1FAISS["Tenant T1 FAISS\n(T1 + user memories)"]
        T2FAISS["Tenant T2 FAISS\n(T2 + user memories)"]
    end

    subgraph query [LOD Query for user in T1]
        LODQuery[18 viewpoint search]
        LODQuery --> PlatformFAISS
        LODQuery --> OrgFAISS
        LODQuery --> T1FAISS
    end
```



- **Platform index**: single shared index, read-only for all tenants, populated by admin write path
- **Org index**: one per org, shared by all tenants in that org, read-only for tenants
- **Tenant index**: one per tenant, contains tenant-scoped + user-scoped memories. Physically isolated. No single query can accidentally span tenants because the indexes are separate data structures.
- **LOD queries merge results** from accessible indexes: platform + org + tenant. The merge is explicit in code, not a filter on a shared index.
- **GCS paths are IAM-scoped**: each tenant's GCS prefix (`tenants/{tenant_id}/`) can have IAM policies restricting access to that tenant's service account. A code bug can't read another tenant's GCS path because IAM blocks it.
- **Audit logging**: every cross-scope access (reading from platform or org indexes) is logged with the requesting tenant/user. Reconciliation job flags any access patterns that don't match the scope hierarchy.

**Defense in depth layers:**

1. Physically separate vector indexes per tenant (structural isolation)
2. GCS IAM policies per tenant prefix (infrastructure isolation)
3. Application-level scope resolver with unit tests (code correctness)
4. Audit logging on all cross-scope reads (detection)
5. Reconciliation job that probes for scope violations (verification)

### Storage Layout in GCS

```
gs://kv-engine-data/
  platform/{agent_id}/memories/{memory_id}/
    seed.json              # {"seed": "...", "seed_tokens": N, "topic_id": "...", ...}
    embedding.bin          # canonical embedding vector
    kv/{model_id}/tensors.safetensors   # optional, generated lazily

  orgs/{org_id}/{agent_id}/memories/{memory_id}/
    seed.json
    embedding.bin
    kv/{model_id}/tensors.safetensors

  tenants/{tenant_id}/{agent_id}/memories/{memory_id}/
    seed.json
    embedding.bin
    kv/{model_id}/tensors.safetensors

  users/{tenant_id}/{user_id}/{agent_id}/memories/{memory_id}/
    seed.json
    embedding.bin
    kv/{model_id}/tensors.safetensors

  indexes/
    platform/{agent_id}/faiss.index       # shared platform index per agent
    orgs/{org_id}/{agent_id}/faiss.index  # shared org index per agent
    tenants/{tenant_id}/{agent_id}/faiss.index  # isolated tenant index per agent
```

**seed.json is a single seed string, not multiple layers.** One field, one token count. The LOD allocator truncates it at the allocated position count. Everything in the system that references memory node content references this one seed.

### Vector Index Architecture

- **FAISS sidecar** (in-process per API pod): Loads the tenant's index + org index + platform index on request. Per-agent indexes within each scope level. Hot-path LOD queries (18 viewpoints) run against these in-memory indexes. No per-query cost, sub-millisecond latency. Synced from GCS on pod startup + incremental updates from write worker.
- **Vertex AI Matching Engine**: Cross-scope discovery, backup/reconciliation, initial index build. Used for cold starts (tenant not loaded yet) and global analytics. Not on the hot path.
- **Index updates**: Write worker updates the appropriate scope-level FAISS index file in GCS and publishes an event. API pods pick up incremental updates.

### Cache Sharing Efficiency

- **Platform caches** — computed once, pinned on all GPU instances, never evicted. Every request benefits.
- **Org caches** — computed once per org, warm for all tenants in that org. Evicted LRU after inactivity.
- **Tenant caches** — computed once per tenant, warm for all users in that workspace.
- **User caches** — private, computed per user, evicted most aggressively under memory pressure.

Higher-scope caches naturally have higher hit rates because more requests touch them. The context assembly orders content from most-stable to least-stable to maximize vLLM's automatic prefix cache reuse.

---

## KV-Cache Model Compatibility

**KV-caches are NOT interchangeable between models.** Each model has a different internal geometry (layer count, attention heads, head dimension, learned weights). A KV-cache from Qwen3-30B-A3B is meaningless to Qwen3-32B. They are as incompatible as compiled binaries between different CPU architectures.

**Implications for multi-tier serving:**

```mermaid
flowchart LR
    subgraph write [Write Path]
        NewContent[New content] --> FastTier["Fast tier model"]
        FastTier --> Seed[seed.json]
        FastTier --> Embedding[embedding.bin]
        FastTier --> FastKV["kv/qwen3-30b-a3b/"]
    end

    subgraph read [Read Path - Balanced Tier Request]
        Query[Query arrives] --> CheckKV{"KV exists for\nqwen3-32b?"}
        CheckKV -->|Yes| LoadKV[Load KV from GCS]
        CheckKV -->|No| PrefixReplay[Prefix replay from seed.json]
        PrefixReplay --> GenerateKV[Generate + persist KV]
        LoadKV --> Inject[Inject + generate response]
        GenerateKV --> Inject
    end
```



**Strategy: canonical write, lazy generation per tier**

1. **Write path always runs through the fast tier.** It produces three artifacts: the seed text (model-agnostic, always valid), the embedding (canonical, feeds the vector index), and the fast-tier KV-cache.
2. **Other tiers generate their KV-cache lazily on first access.** When a balanced-tier request first touches a memory node that has no balanced-tier KV, the context assembler falls back to prefix replay (processes the seed text). vLLM generates the KV as part of that forward pass. The KV offloading connector persists the result to GCS under the model-specific path. All subsequent balanced-tier requests for that node load the pre-computed KV directly.
3. **Platform and org caches are pre-generated for all tiers.** Since these high-scope caches are accessed by everyone, the write worker proactively generates KV-caches for every active model tier on write. This eliminates cold-start latency for shared knowledge.
4. **Model upgrades invalidate KV-caches for that tier only.** When you swap Qwen3-32B for a newer model in the balanced tier, all balanced-tier KV files become stale. They are regenerated lazily on next access. Seed text and embeddings are untouched. The fast tier (which owns embeddings) is the most critical model to keep stable -- changing it requires re-embedding the entire memory field.
5. **Storage cost per memory node** scales with the number of active tiers:
  - Seed text + metadata: ~2-5 KB (always present, single seed string)
  - Embedding: ~10 KB (always present)
  - KV-cache per tier per node: varies by model and seed length. For a ~400-token seed:
    - Fast tier (3B active): ~2-5 MB
    - Balanced tier (32B): ~20-40 MB
    - Powerful tier (22B active): ~15-30 MB
  - A memory field with 500 nodes and 2 active tiers: ~10-20 GB total KV storage

---

## Context Assembly Strategy

Two modes of operation, with the same external API:

### Mode 1: Prefix Replay (Phase 1 — works today)

Assemble truncated seeds ordered by scope stability so vLLM's automatic prefix caching maximizes reuse:

```
Position in assembled context (most stable first):
─────────────────────────────────────────────────────────
[AGENT PERSONALITY SEED]     ← static, shared across all users of this agent
[PLATFORM KNOWLEDGE @ LOD]   ← rarely changes, shared globally
[ORG KNOWLEDGE @ LOD]        ← changes occasionally, shared within org
[TENANT KNOWLEDGE @ LOD]     ← changes sometimes, shared within tenant
[USER MEMORIES @ LOD]        ← user-specific, varies by LOD allocation
[CONVERSATION HOT BUFFER]    ← last N raw turns, structured messages
[USER QUERY]                 ← new every request, always processed fresh
─────────────────────────────────────────────────────────
```

vLLM caches the KV entries for any prefix it has seen before. The top of the prefix (personality + platform + org) is shared across many requests and stays permanently cached in GPU memory. The variable part (user memories at specific LOD + hot buffer) may need recomputation.

**Single seed, truncated by position count:** Each memory node stores one information-prioritized seed — semicolon-separated chunks ordered by importance. The LOD allocator gives each node a position count. The assembler takes that many tokens from the front of the seed. That's it. No separate layers, no resolution-level selection. The front of the seed is the highest-priority information, so taking fewer tokens gives a coarser view naturally.

```
Seed: "RCRT stands for Right Context Right Time; uses L18 orthogonal 
       array for context selection; 8 weighted scoring factors; ..."

200 positions → full seed (all chunks)
 47 positions → "RCRT stands for Right Context Right Time; uses L18 
                 orthogonal array for context selection; 8 weighted..."
  8 positions → "RCRT stands for Right Context Right Time"
```

R0/R1/R2/R3 labels exist only as observation bands in the trace UI: >=100 positions is "R3-level", >=30 is "R2-level", etc. They are labels on a continuous scale, not discrete artifacts.

### Mode 2: KV-Cache Injection via vLLM Offloading (Phase 2 — now feasible)

vLLM 0.11.0 (January 2026) shipped a **KV offloading connector** with a pluggable backend API supporting GPU → CPU DRAM → external storage tiering. Combined with the completed "generalized KV cache reuse" feature (reuse any subset of cached tokens, not just prefix-complete), this enables true persistent KV injection:

**Write path:**

1. Process seed text through vLLM → KV-cache computed on GPU
2. vLLM offloading connector moves KV tensors: GPU → CPU DRAM → GCS (via custom GCS backend)
3. KV tensors stored persistently alongside seed text in GCS

**Read path:**

1. LOD allocator selects memory nodes + resolution
2. KV tensors loaded from GCS → CPU DRAM → GPU (async, pipelined)
3. vLLM generalized reuse allows injecting these cached KV entries
4. Model attends to injected KV as if it had read the text
5. Only the user query is processed through the full forward pass

**What this unlocks:**

- Zero warm-up cost: no text replay needed, KV tensors loaded directly
- Layer-based LOD: zero out specific transformer layers in stored KV for reduced resolution
- Cross-model-tier sharing: each tier stores its own KV format, loaded on demand
- Platform caches truly pinned: loaded once on GPU startup, never evicted, never recomputed

**The API does not change between modes.** The internal implementation switches from text assembly to tensor injection. Callers never know which mode is active.

---

## API Surface

Python service using FastAPI with gRPC support. All endpoints respect scope hierarchy.

### Generate (primary read path)

RCRT resolves the full agent definition (with scope inheritance) and passes the flat result. KV-Engine never needs to understand RCRT's agent definition storage. The response may contain tool calls — RCRT's orchestrator handles tool execution and calls `/v1/generate` again with the tool observations in `conversation_turns`.

```
POST /v1/generate
{
  "scope": {
    "platform": true,
    "org_id": "org-123",
    "tenant_id": "tenant-456",
    "user_id": "user-789"
  },
  "query": "What should I work on next?",
  "conversation_turns": [                // hot buffer — last N raw turns from RCRT
    {"role": "user", "content": "Can you check my calendar?"},
    {"role": "assistant", "content": null, "tool_calls": [{"name": "get_calendar", ...}]},
    {"role": "tool", "name": "get_calendar", "content": "{...}"},
    {"role": "assistant", "content": "You have a meeting at 10:30 with Diana."}
  ],
  "agent_config": {                      // flat, pre-resolved by RCRT (no inheritance here)
    "personality_seed": "You are a PA coordinator...",
    "tool_definitions": [...],
    "lod_config": {
      "semantic_weight": 0.20,
      "goal_weight": 0.35,
      "task_weight": 0.30,
      "conversation_weight": 0.15,
      "momentum_factor": 0.3,
      "position_budget": 32000
    }
  },
  "goal_topic_ids": ["goal-q1-roadmap", "goal-hire-engineers"],
  "task_topic_ids": ["task-board-deck", "task-datamesh-review"],
  "model_tier": "balanced",
  "max_tokens": 500,
  "temperature": 0.7
}

Response:
{
  "text": "Based on your priorities...",       // may be null if tool_calls present
  "tool_calls": null,                           // or [{name, arguments}] — RCRT handles execution
  "model_used": "qwen3-32b",
  "tokens_processed": 58,
  "cache_positions_used": 1850,
  "trace": {
    "player_position_2d": [0.42, -0.18],
    "nodes_injected": 24,
    "hot_buffer_turns": 4,
    "total_positions_used": 4820,
    "position_budget": 32000,
    "prefix_cache_hit_rate": 0.73,
    "lod_allocations": [
      {"node_id": "...", "topic": "Q1 roadmap", "positions": 210, "seed_tokens": 210, "distance": 0.12, "resolution_band": "R3"},
      {"node_id": "...", "topic": "DataMesh contract", "positions": 47, "seed_tokens": 180, "distance": 0.34, "resolution_band": "R2"},
      {"node_id": "...", "topic": "iOS analytics", "positions": 12, "seed_tokens": 150, "distance": 0.71, "resolution_band": "R1"},
      ...
    ]
  }
}
```

### Write Memory (async write path)

```
POST /v1/memories
{
  "scope": "tenant",
  "scope_id": "tenant-456",
  "agent_id": "chat",               // memory belongs to this agent's field
  "topic_id": "l18-context-system",
  "topic_label": "L18 Context System",
  "content": "raw text or new conversation excerpt",
  "existing_memory_id": null,       // null = new, uuid = update
  "parent_topic_id": "rcrt-architecture",
  "model_tier": "fast"              // compression uses cheap tier
}

Response:
{
  "memory_id": "mem-xyz",
  "embedding": [...],               // for RCRT to store in breadcrumb
  "seed": "L18 context system uses Taguchi orthogonal array; 8 weighted scoring factors for context selection; designed to prevent session tyranny by treating sessions as one dimension among many; ...",
  "seed_tokens": 187
}
```

### Embed

```
POST /v1/embed
{
  "texts": ["What should I work on next?"],
  "model_tier": "fast"
}

Response:
{
  "embeddings": [[0.012, -0.034, ...]]
}
```

### LOD Compute (optional — if RCRT wants to do its own allocation)

```
POST /v1/lod/compute
{
  "scope": { ... },
  "agent_id": "chat",
  "query_embedding": [...],
  "goal_topic_ids": [...],
  "task_topic_ids": [...],
  "lod_config": { ... },
  "position_budget": 32000
}

Response:
{
  "player_position": [...],
  "allocations": [
    {"memory_id": "...", "positions": 210, "seed_tokens": 210, "distance": 0.12, "topic_label": "Q1 roadmap", "resolution_band": "R3"},
    {"memory_id": "...", "positions": 47, "seed_tokens": 180, "distance": 0.34, "topic_label": "DataMesh", "resolution_band": "R2"},
    ...
  ],
  "total_positions": 4820
}
```

### Management

```
GET    /v1/memories?scope=tenant&scope_id=tenant-456&agent_id=chat
GET    /v1/memories/{memory_id}
DELETE /v1/memories/{memory_id}
POST   /v1/cache/warm    { "agent_id": "chat", "memory_ids": [...] }
GET    /v1/cache/stats
GET    /v1/health                    # includes reconciliation status
GET    /v1/health/deep               # end-to-end: write test memory, query, verify, delete
```

---

## Model Tiers (February 2026 Recommendations)


| Tier     | Primary Model                | Alt / Reasoning-focused        | GPU       | Active Params | Use Case                                             | Latency | Cost/hr |
| -------- | ---------------------------- | ------------------------------ | --------- | ------------- | ---------------------------------------------------- | ------- | ------- |
| fast     | Qwen3-30B-A3B (MoE, 4-bit)   | Ministral-3B                   | T4 (16GB) | 3B            | Recall, routine tasks, memory compression, embedding | < 200ms | ~$0.35  |
| balanced | Qwen3-32B (dense, 4-bit)     | DeepSeek-R1-Distill-32B        | L4 (24GB) | 32B           | Cross-context reasoning, synthesis, agentic tasks    | < 500ms | ~$0.70  |
| powerful | Qwen3-235B-A22B (MoE, 4-bit) | DeepSeek-R1 (671B, 37B active) | A100-80GB | 22B           | Complex reasoning, multi-step planning, drafting     | < 2s    | ~$3.67  |


**Why these models:**

- **Qwen3-30B-A3B (fast tier):** MoE architecture -- 30B total but only 3B active per token. Arena-Hard 91.0. Dramatically better than any dense 3B-4B model. Runs on a single T4. This is the workhorse for the write path (memory compression) and embedding extraction.
- **Qwen3-32B (balanced tier):** Dense 32B with hybrid thinking modes (can toggle chain-of-thought reasoning on/off per request). 128K context. Fits on L4 at 4-bit. The primary inference tier for most user-facing requests.
- **DeepSeek-R1-Distill-32B (balanced alt):** Outperforms OpenAI o1-mini on reasoning benchmarks. Can be swapped in when the request requires deep chain-of-thought reasoning instead of general capability.
- **Qwen3-235B-A22B (powerful tier):** 235B MoE with 22B active. Frontier-class reasoning at ~22B inference cost. Fits on a single A100-80GB at 4-bit. Reserved for complex tasks that justify the GPU cost.

**Tier routing:** RCRT's orchestrator picks the tier. The KV-Engine also exposes tier recommendations based on query complexity analysis. Simple recall goes to `fast`. Standard interaction goes to `balanced`. Orchestrator-flagged complex tasks go to `powerful`.

**Model-agnostic API:** Callers specify tier, not model name. Models can be swapped, A/B tested, or upgraded within a tier via rolling deployment. The alt models (DeepSeek-R1 variants) can be offered as a `reasoning` sub-tier within balanced/powerful for requests that benefit from explicit chain-of-thought.

**Embedding consistency:** KV-caches and embeddings are model-specific (see "KV-Cache Model Compatibility" section). Embeddings always come from the fast tier's model to maintain a single consistent embedding space across the entire memory field. The fast tier is the canonical representation model -- changing it requires re-embedding everything. KV-caches are generated per tier, lazily on first access, with high-scope caches pre-generated for all tiers.

Each tier runs vLLM with `--enable-prefix-caching` and the KV offloading connector configured for CPU + GCS tiered storage.

---

## LOD Allocator (internal to KV-Engine)

Replicates the LOD memory system plan from RCRT but operates on KV-Engine's internal vector index.

### Continuous Position Allocation

The allocator outputs **position counts**, not discrete resolution levels. Each node gets exactly as many positions as its distance warrants. The seed is truncated to that many tokens. No layers, no level selection.

```
distance → positions (continuous function):
  positions = max_positions_per_node * e^(-distance * decay_factor)
  positions = min(positions, node.seed_tokens)   // can't exceed seed length
  if positions < 5: skip node entirely

Budget fitting:
  Scale all positions proportionally to fit within position_budget.
```

The trace shows: `{"node_id": "...", "positions": 47, "seed_tokens": 210, "distance": 0.34, "resolution_band": "R2"}` where `resolution_band` is a UI observation label (>=100 "R3", >=30 "R2", >=10 "R1", >=5 "R0").

### Player Position

Weighted blend of:

- Query embedding (semantic proximity to what the user just said)
- Goal node embeddings (KV-Engine looks these up internally from memory nodes tagged `interpret:user-goal`)
- Task node embeddings (from nodes tagged `interpret:goal-task`)
- Conversation centroid (computed from hot buffer turn embeddings)
- Causal gravity (pull from causally linked recently-expanded nodes)
- Momentum from previous position (stored in Redis per user)

**RCRT passes goal/task topic IDs (or tags), not embeddings.** KV-Engine resolves the embeddings from its own memory field. This eliminates the leaky abstraction of RCRT needing an embedding model.

### Momentum Decay

Player position momentum decays toward the agent's overall memory field centroid with a half-life:

- Active conversation (< 5 min since last message): full momentum (factor from config, default 0.3)
- 1 hour inactive: momentum at 50%
- 24 hours: momentum at ~6% (negligible)
- 7+ days: momentum reset to zero, player position computed fresh

Decay formula: `effective_momentum = momentum_factor * 2^(-inactivity_hours / half_life_hours)` where `half_life_hours` defaults to 1.0.

### L18 Viewpoints (Phase 2)

18 orthogonal viewpoints generated from player position using L18 array weight modulation. Same algorithm as the RCRT LOD plan. Phase 1 uses a single viewpoint (the player position itself).

### Budget Fitting

Works purely on position counts. Over budget: proportionally scale down all allocations, drop nodes that fall below 5 positions. Under budget: proportionally scale up, capped at each node's seed_tokens. No layer/resolution logic — just position arithmetic.

### Hot Buffer Deduplication

After LOD allocation, a post-filter step removes allocated memory nodes whose `source_breadcrumb_ids` overlap with any turn in the conversation hot buffer. This prevents the same information appearing twice — once as a raw turn and once as a compressed memory node. The write worker tags each memory node with the breadcrumb IDs of the exchanges it was compressed from.

### Cross-Agent Position Visibility

Agent memory fields are isolated (data), but agent player positions are queryable (coordination signal). The orchestrator or any agent can ask "where is agent X focused right now?" and get a position vector. This enables ambient awareness — the orchestrator can sense that the calendar agent is focused on a particular semantic neighborhood — without sharing actual memory nodes.

Endpoint: `GET /v1/agents/{agent_id}/position?scope=...&user_id=...` returns the last-computed player position for that agent+user.

---

## Write Path: Topic Extraction and Compression

The write worker receives `breadcrumb-created` Pub/Sub events for agent responses and must: identify affected topics, find or create memory nodes, generate updated seeds, capture embeddings. This is the entire storyteller pipeline, running on the single model.

### Topic Identification

1. **Primary signal: Agent-side tagging** — RCRT's packet transformer extracts `ResponseMeta` with topics and intent from agent responses. These topic tags arrive in the Pub/Sub message attributes.
2. **Secondary signal: Embedding similarity** — Embed the new exchange, search the agent's memory field for similar nodes (cosine > 0.7). If a match is found, this exchange updates that existing node. If no match, create a new topic node.
3. **Merge signal** — After update, if two topic nodes have become highly similar (cosine > 0.9), merge them into one.

### Seed Generation Prompt

One seed. One output. One field stored. The LOD allocator gives each node a position count. You take that many tokens from the front.

```
You are compressing knowledge into a single information-prioritized seed
for an AI agent's memory system. The seed will be truncated at arbitrary
chunk boundaries to produce different detail levels.

Rules:
- Semicolon-separated chunks, each a self-contained fact
- Order by importance: most critical identifying facts first, details last
- First chunk alone must identify the topic
- First 3 chunks must capture the key facts
- Prioritize: proper nouns, acronyms expanded, specific numbers,
  causal relationships, decision keywords
- No filler words, no transitions, no narrative connectors
- If updating: preserve high-importance facts from existing seed,
  integrate new information at appropriate priority position

TOPIC: {{topic_label}}
{{#if existing_seed}}
EXISTING SEED:
{{existing_seed}}
{{/if}}

NEW EXCHANGE:
{{new_content}}

Generate the updated seed:
```

### Cascade Logic

When a node's first 3 chunks change (the key facts), check if it has a parent topic. If so, trigger parent regeneration using children's first 3 chunks as input. This is cheap — the parent prompt only contains N short chunk sets from children.

### Source Tracking for Dedup

Each memory node stores `source_breadcrumb_ids: list[str]` — the IDs of the exchanges that were compressed into it. The hot buffer deduplication filter uses these to prevent double-inclusion.

---

## GCP Infrastructure

```
GKE Cluster: "kv-engine"
├── Node Pool: "api" (CPU, e2-standard-4, 2-8 nodes)
│   └── Deployment: kv-engine-api (FastAPI, 2-10 replicas)
│
├── Node Pool: "tier1-gpu" (T4, g2-standard-4, 1-4 nodes)  
│   └── Deployment: vllm-tier1 (Qwen3-30B-A3B MoE, 1-4 replicas)
│
├── Node Pool: "tier2-gpu" (L4, g2-standard-8, 1-6 nodes)
│   └── Deployment: vllm-tier2 (Qwen3-32B, 1-6 replicas)
│
├── Node Pool: "tier3-gpu" (A100-80GB, a2-ultragpu-1g, 0-3 nodes)
│   └── Deployment: vllm-tier3 (Qwen3-235B-A22B, 0-3 replicas, scale-to-zero OK)
│
├── Node Pool: "workers" (CPU, e2-standard-4, 1-4 nodes)
│   └── Deployment: kv-engine-worker (write path, 2-8 replicas)
│
└── Node Pool: "redis" (CPU, e2-standard-2, 1 node)
    └── OR use Memorystore for Redis

GPU Node Local Storage:
└── Local SSD on each GPU node for hot KV tensor cache
    (avoids GCS round-trip for frequently accessed memories)

External:
├── Vertex AI Matching Engine (cross-scope vector search, backup)
├── GCS Bucket: kv-engine-data (durable cache storage)
├── Cloud Pub/Sub (breadcrumb-created subscription for write worker)
├── Cloud SQL or Firestore (memory metadata, scope index)
└── Cloud Armor + IAM (API security)
```

**Autoscaling:**

- API: HPA on CPU/request-rate
- GPU tiers: HPA on custom metric (request queue depth per tier from Pub/Sub)
- Tier 3 (powerful): scale-to-zero when idle, spin up on demand (cold start ~30s acceptable for complex queries)
- Workers: HPA on Pub/Sub message backlog

**Estimated baseline cost (minimum footprint):**

- 1x T4 ($252/mo) + 1x L4 ($504/mo) + API/workers ($150/mo) + Vertex AI ($200/mo) + storage ($50/mo) = ~$1,200/mo
- A100 tier: only when needed, $0 at rest

---

## RCRT Integration Points

Changes needed in RCRT to consume KV-Engine:

1. **Context Builder** (`internal/context/builder.go`): Replace `renderLODContext()` with a gRPC call to KV-Engine `/v1/generate`. Pass scope, query, flat agent config (pre-resolved with inheritance), goal/task topic IDs, and `conversation_turns` (the hot buffer of recent raw messages). Receive generated text (or tool calls) + trace data. The context builder no longer assembles text, resolves embeddings, or does inference -- it delegates entirely to KV-Engine.
2. **Tool execution loop**: Stays in RCRT. When KV-Engine returns `tool_calls`, RCRT's orchestrator executes them via the tool executor, appends the tool observations to `conversation_turns`, and calls `/v1/generate` again. This loop repeats until the model returns a text response. KV-Engine is stateless between calls -- the full tool loop context is in `conversation_turns`.
3. **Agent definition resolution**: RCRT resolves the full agent definition with platform > org > tenant scope inheritance and passes the flat result to KV-Engine. KV-Engine never accesses RCRT's breadcrumb storage for agent definitions.
4. **Storyteller** (`internal/storyteller/storyteller.go`): Replace Haiku API calls in `regenerateLayers()` with Pub/Sub messages to KV-Engine's write queue (same `breadcrumb-created` Pub/Sub topic, new subscription for the KV-Engine write worker). KV-Engine's write worker generates a single information-prioritized seed per topic using the model with existing memory caches injected. Every agent response triggers a write event.
5. **FAISS Service** (`faiss-service/main.py`): Retire once KV-Engine's internal FAISS sidecar + Vertex AI vector index is live. During transition, both run in parallel.
6. **Embedding Service**: Retire. KV-Engine provides `/v1/embed` using the fast-tier model's hidden states -- same forward pass that produces KV-caches also produces embeddings. One model replaces two services.
7. **Trace data**: KV-Engine returns LOD trace in generate response. RCRT stores it in breadcrumbs for the dashboard. The trace format is compatible with the LOD trace structure already designed. No session concept in traces -- just player position, memory field state, hot buffer size, and LOD allocations.
8. **Pub/Sub integration**: No bridge needed. RCRT already uses Cloud Pub/Sub. The KV-Engine write worker creates a new subscription on the existing `breadcrumb-created` topic, filtering for agent response events. Direct subscription, no adapter.

---

## Implementation Phases

### Phase 1 — Foundation (4-6 weeks)

Full end-to-end pipeline: context assembly + self-hosted inference. Test the whole thing. **Single model for everything** — Qwen3-32B on L4 handles inference, compression, and embedding. Add tiers when demand requires it.

- GKE cluster with single model tier (Qwen3-32B on L4)
- API server: `/v1/generate` (with `conversation_turns` hot buffer + `tool_calls` response), `/v1/memories` (with `agent_id`), `/v1/embed`
- Per-agent memory fields: every memory node belongs to an agent, all queries filter by `agent_id`
- GCS storage partitioned by scope level + agent, with IAM policies per tenant prefix
- Physically separate FAISS indexes per tenant (per agent within tenant), shared platform/org indexes read-only
- Vertex AI Matching Engine for cross-scope backup and cold starts
- Context assembly via prefix replay: scope-ordered truncated seeds + conversation hot buffer
- Ring-fencing: 4-level scope hierarchy + agent isolation on all operations
- Tenant isolation: separate indexes (structural), GCS IAM (infrastructure), scope resolver (application), audit logging (detection), scope violation probes (verification)
- Local SSD cache on GPU nodes for hot KV tensors
- Reconciliation from day 1: write-then-verify, GCS/vector/KV consistency, scope audit, end-to-end health probes
- RCRT integration: context builder calls KV-Engine, passes flat agent config (pre-resolved) + conversation turns, handles tool call loop externally
- Write worker subscribes to existing `breadcrumb-created` Pub/Sub topic (direct subscription)

### Phase 2 — LOD + Multi-tier + KV Offloading (4-5 weeks)

- Add Tier 1 (Qwen3-30B-A3B MoE on T4) and Tier 3 (Qwen3-235B-A22B on A100-80GB)
- Full LOD allocator (player position, L18 viewpoints, distance-to-resolution, budget fitting)
- Context ordering by scope stability for prefix cache hit rate
- vLLM KV offloading connector with GCS backend: persist KV tensors on write, load on read
- Lazy KV generation per tier with model-specific storage paths
- Pre-generate KV for all tiers on platform/org scope writes (shared caches, high hit rate)
- Write worker with memory compression via fast-tier model (with existing caches injected)
- Player position momentum stored in Redis per user (continuous across all interactions)
- RCRT storyteller integration via Pub/Sub (direct subscription, no bridge)
- Hot buffer deduplication: LOD allocator skips memory nodes whose sources match conversation turns

### Phase 3 — Scale + Polish (3-4 weeks)

- HPA autoscaling per tier with custom metrics (queue depth, GPU memory, P95 latency)
- Platform/org cache warming: pre-load shared KV-caches + FAISS indexes on GPU node startup
- Monitoring: Prometheus metrics, Cloud Monitoring dashboards, per-tier cache hit rates, reconciliation health
- Cost optimization: spot GPUs for Tier 1, scale-to-zero for Tier 3
- Embedding migration runbook: dual-index strategy (build new index in background, atomic cutover once complete) for fast-tier model changes
- Alerting on write-to-queryable latency exceeding threshold

### Phase 4 — Advanced (ongoing)

- True KV-cache injection via vLLM generalized reuse (load arbitrary KV subsets from GCS)
- Layer-based LOD (zero out transformer layers in stored KV for reduced resolution)
- Agent identity as injected KV-cache (personality + tools as pre-computed KV, not text)
- DeepSeek-R1-Distill-32B as reasoning sub-tier within balanced (toggle per-request)
- Cross-model embedding alignment (if adding models that produce different embedding spaces)
- Multi-region deployment with regional cache replication

---

## Repository Structure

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
│   │   └── tier_router.py         # Route request to appropriate tier
│   ├── lod/
│   │   ├── allocator.py           # LOD allocation engine
│   │   ├── player_position.py     # Player position computation
│   │   ├── viewpoints.py          # L18 viewpoint generation
│   │   └── budget.py              # Budget fitting (demote/promote)
│   ├── memory/
│   │   ├── store.py               # GCS read/write for seeds + metadata (model-agnostic)
│   │   ├── kv_store.py            # Per-model KV tensor storage (GCS, partitioned by model ID)
│   │   ├── kv_offload.py          # vLLM KV offloading connector GCS backend
│   │   ├── local_cache.py         # Local SSD cache on GPU nodes for hot KV tensors
│   │   ├── faiss_sidecar.py       # In-process FAISS index for hot-path LOD queries
│   │   ├── index.py               # Vertex AI Matching Engine client (cross-scope, backup)
│   │   └── model_registry.py      # Track active model IDs per tier, KV invalidation on model swap
│   ├── reconciliation/
│   │   ├── verifier.py            # Write-then-verify: confirm memory queryable after write
│   │   ├── consistency.py         # Periodic check: GCS seeds vs vector index vs KV store
│   │   ├── scope_audit.py         # Verify no cross-tenant data in tenant-scoped indexes
│   │   └── health.py              # End-to-end probe: write test memory, query, verify scope, delete
│   ├── worker/
│   │   ├── write_worker.py        # Pub/Sub consumer (breadcrumb-created subscription)
│   │   └── compression.py         # Seed generation via fast-tier model
│   └── config/
│       ├── models.yaml            # Model tier definitions
│       └── defaults.yaml          # Default LOD config, thresholds
├── deploy/
│   ├── terraform/
│   │   ├── main.tf                # GKE, GCS, Pub/Sub, Vertex AI, networking
│   │   ├── gpu_pools.tf           # GPU node pool definitions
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

---

## What This Enables

Not just "faster inference" or "cheaper tokens." Qualitative capabilities that were not possible before:

- **Infinite context with no sessions.** A user's entire history — every conversation, every decision, every tool result — is always available. Nothing is forgotten. A question about something discussed 6 months ago surfaces the relevant context at full resolution because the LOD allocator measures semantic distance, not recency. Conversations don't end. They just decrease in resolution as attention moves elsewhere.
- **Knowledge that updates instantly without retraining.** Feed the system a new document, a new policy, a new piece of domain expertise — it becomes a memory node with an embedding and is immediately retrievable. No fine-tuning, no retraining, no waiting for a new model version. The model's knowledge base updates in seconds.
- **A small model that's smarter than a frontier model about your domain.** A 32B parameter model with perfect, lossless context injection via KV-cache outperforms a frontier model that has your domain knowledge buried in a 4K token text prompt competing with its general priors. Context is doing the work. The model is the decompressor.
- **Agents that share a semantic space.** Every agent's player position is a coordinate in the same embedding space. The orchestrator can sense which semantic neighborhoods each agent is focused on. Agent coordination becomes spatial awareness, not message passing.
- **Zero marginal cost for context.** Every request today re-sends thousands of tokens of context, re-processes them through every transformer layer, and pays per-token API pricing. With KV-cache injection, the context is pre-computed. The only tokens processed per request are the new message. The rest is loaded, not computed. Context scales with disk space, not GPU time.
- **The separation of knowledge and reasoning.** Knowledge lives in caches — updatable, searchable, infinite. Reasoning lives in model weights — compact, general-purpose. They scale independently. More knowledge = more disk. Better reasoning = swap the model. The two concerns that LLMs fused together are decoupled.

