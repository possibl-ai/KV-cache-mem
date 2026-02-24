---
name: KV-Engine Design Review
overview: Review of the KV-Engine GCP service design based on intimate knowledge of the current RCRT LOD pipeline, its failure modes, and architectural patterns.
todos: []
isProject: false
---

# KV-Engine Design Review

## What the Design Gets Right

- **Infinite context / no sessions**: Exactly correct. The LOD system already works this way -- `loadMemoryNodes` queries by tenant + agent, not session. Sessions are a UX concept. The KV-Engine formalizes this.
- **Scope-ordered prefix assembly**: Brilliant optimization. Platform content at the top of the prefix means vLLM caches the personality + shared knowledge once and reuses across all users. Worth the complexity.
- **Tier separation with model-agnostic API**: Callers say "balanced" not "qwen3-32b". This is the right abstraction. Model swaps become operational, not architectural.
- **Seed.json as model-agnostic truth**: The R0-R3 text layers are the canonical data. KV-caches are derived and disposable. This is the critical insight that makes model upgrades survivable.
- **Lazy KV generation per tier**: Pre-generating KV for all tiers on write would be wasteful. Generating on first access and persisting is pragmatic.

## Critical Issues

### 1. NATS does not exist in RCRT

The plan references "NATS Event Bus" and "NATS-to-PubSub bridge" throughout. RCRT uses **Google Cloud Pub/Sub** directly -- there is no NATS. The bridge component doesn't need to exist. The write worker should subscribe directly to the existing `breadcrumb-created` Pub/Sub topic.

**Fix**: Remove all NATS references. The integration point is just a new Pub/Sub subscription on the existing `breadcrumb-created` topic pointing at the KV-Engine write worker.

### 2. Phase 1 tries to replace too much at once

Phase 1 replaces the context builder AND does self-hosted inference via vLLM. That's two massive changes simultaneously. If inference has issues (model quality, latency, GPU provisioning), you can't tell whether the context assembly is working correctly.

**Recommended phasing**:

- **Phase 1 (Context + LOD only)**: KV-Engine handles LOD allocation, vector search, and text prefix assembly. Returns the assembled context text to RCRT. RCRT still calls OpenRouter/external APIs for inference. This proves the memory field model and scope-ordered assembly without GPU complexity.
- **Phase 2 (Fast tier only)**: Add Qwen3-30B-A3B on T4 for embeddings and write path (memory compression). Replaces the external embedding service and storyteller's Haiku calls. This is low-risk because the fast tier handles background work, not user-facing inference.
- **Phase 3 (Self-hosted inference)**: Now add balanced + powerful tiers for user-facing generation. You have proven context assembly and write path, so any inference issues are isolated.

### 3. Conversation history needs a hot buffer

The plan says "recent conversation context is NOT a special layer -- it is memory nodes at high LOD resolution like everything else." This is elegant in theory but dangerous in practice.

The current RCRT pipeline loads the last 10-20 conversation turns as **structured user/assistant/tool messages** (`loadSessionConversation` in [internal/context/lod.go](internal/context/lod.go):813). These are raw turns, not LOD-compressed. This is critical because:

- The write path takes 2-15 seconds (even with target < 2s). If the user sends two messages 3 seconds apart, the first message's memory node isn't ready yet.
- LLMs need structured conversation format (user/assistant alternation) for proper turn-taking. Compressing into memory nodes loses this structure.
- Tool call/observation loops (agent calls tool -> gets result -> continues) happen within a single "turn" and must be preserved verbatim.

**Recommended**: Keep a "hot buffer" of the last N raw conversation turns that go directly into the prefix, separate from the LOD memory field. Older turns get compressed into memory nodes normally. The `/v1/generate` API should accept a `conversation_turns` field alongside the LOD context.

### 4. Tool execution loop is not addressed

RCRT currently has a multi-step tool loop: agent response with tool calls -> tool-executor runs tools -> context-builder re-invokes with tool observations -> agent continues. This can repeat 3-5 times per user message.

The `/v1/generate` endpoint returns a single response. It doesn't handle:

- Tool call detection in the response
- Re-invocation after tool results
- The observation loop

**Options**:

- (a) KV-Engine owns the tool loop: `/v1/generate` calls tools internally and loops until the agent produces a text response. This requires KV-Engine to know about RCRT tools.
- (b) RCRT orchestrates the loop externally: `/v1/generate` returns tool calls, RCRT executes them, calls `/v1/generate` again with observations. Simpler but multiple round trips.

I'd recommend (b) for Phase 1 -- keep tool execution in RCRT, let KV-Engine focus on context + inference.

### 5. Streaming is missing from the API

The API surface shows request/response but no streaming. RCRT currently streams LLM responses via SSE to the dashboard. Users expect to see tokens appearing immediately, not waiting 2-5 seconds for a complete response.

**Fix**: Add server-sent events or gRPC streaming to `/v1/generate`. The trace data can be sent as a final event after the text stream completes.

### 6. GCS latency for KV tensor loading

Loading 20-40 MB KV tensors from GCS on every read adds 100-500ms latency depending on file size and GCS throughput. For the LOD system injecting 20+ nodes, that's potentially seconds of GCS reads.

**Recommended**: 

- Local SSD cache on GPU nodes for hot KV tensors
- Pre-load platform and org scope KV tensors on node startup (as the plan suggests)
- Consider Memorystore Redis for the most recent user-scope KV tensors (they'll be accessed again soon)

### 7. Vertex AI Matching Engine cost for 18-viewpoint queries

The LOD system fires 18 viewpoint queries in a batch. Vertex AI Matching Engine charges per query. 18 queries per user message per turn adds up fast at scale.

**Recommended**: Keep a FAISS-like in-process or sidecar index for per-tenant LOD queries (which are high-frequency, same-tenant, latency-sensitive). Use Vertex AI Matching Engine for cross-scope discovery queries or backup/reconciliation. This is a hybrid approach: fast local index for the hot path, managed service for correctness.

### 8. Reconciliation must be a first-class concern

We just spent hours debugging a pipeline where:

- The storyteller created memory nodes but didn't publish events
- The embedder processed events but silently failed FAISS pushes
- FAISS had stale vectors from a previous DB state
- No component detected the inconsistency

The KV-Engine **must** have built-in health verification from day 1:

- After writing a memory, verify it's queryable via the vector index
- Periodic reconciliation between GCS seeds, vector index, and KV store
- Health endpoint that checks end-to-end: write a test memory, query it, delete it
- Alerting on write-to-queryable latency exceeding threshold

### 9. Embedding dimension change risk

The fast tier (Qwen3-30B-A3B) will produce different embeddings than the current Qwen3-4B (dim 2560). Switching embedding models requires re-embedding the ENTIRE memory field. Based on today's debugging:

- 135 memory nodes for one user took 90 seconds to backfill
- At scale with thousands of nodes across hundreds of tenants, this is a multi-hour migration
- During migration, distances are meaningless (old embeddings vs new embeddings in the same space)

**Recommended**: Plan for a dual-index migration strategy. New index with new embeddings built in background. Atomic cutover once complete. The plan's "fast tier is canonical, changing it requires re-embedding everything" is correct but needs an operational runbook.

### 10. Agent definitions and personality seeds

The `/v1/generate` API accepts `agent_config.personality_seed` as a string. But in RCRT, agent definitions are complex breadcrumbs with scope inheritance (platform agent overridden at org or tenant level), tool lists, engine configs, reasoning configs, etc.

Who resolves this? If RCRT resolves the agent and passes the flat config to KV-Engine, that's clean separation. But if KV-Engine needs to understand agent inheritance, it needs access to breadcrumb storage.

**Recommended**: RCRT resolves the full agent definition (including scope overrides) and passes the flat result to KV-Engine. KV-Engine never needs to know about RCRT's agent definition storage.

## Cost Reality Check

The $1,200/mo baseline assumes:

- 1x T4 ($252/mo) + 1x L4 ($504/mo) always running
- GKE cluster overhead + networking: likely $200-300/mo more than estimated
- GCS for KV tensors at 10-20 GB per tenant: $0.02/GB/mo storage but $0.12/GB egress
- Vertex AI Matching Engine: $0.35/1000 queries * 18 viewpoints = $6.30/1000 user messages

For a single developer/test environment this is fine. For hundreds of tenants it scales linearly per-tier (good) but the storage and egress costs for KV tensors will dominate. Plan for $2,000-3,000/mo as a realistic minimum with 10+ active tenants.

## Summary of Recommended Changes

- Remove NATS references (use Pub/Sub directly)
- Restructure phases: context-only first, then write path, then inference
- Add conversation hot buffer (raw turns alongside LOD memory)
- Define the tool execution loop (RCRT orchestrates or KV-Engine owns)
- Add streaming to the generate API
- Hybrid vector index (local FAISS for hot path, Vertex AI for backup)
- Build reconciliation and health verification from day 1
- Plan embedding migration strategy
- RCRT resolves agent definitions, passes flat config to KV-Engine

