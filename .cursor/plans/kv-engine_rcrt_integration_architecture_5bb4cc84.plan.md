---
name: KV-Engine RCRT Integration Architecture
overview: Green-field architecture for integrating KV-Engine into RCRT as the unified memory + context + inference layer, with tiered model routing (Qwen on GPU for 80% of work, external models via OpenRouter for complex reasoning), preserving RCRT's event-driven choreography and multi-agent patterns.
todos:
  - id: pubsub-adapter
    content: "Build Pub/Sub consumer adapter: receives breadcrumb events, resolves agent config, calls KV-Engine /v1/generate, publishes response breadcrumb"
    status: pending
  - id: tool-emission
    content: "Add tool_call -> breadcrumb emission: when Qwen returns tool calls, create interpret:tool-request breadcrumbs with RCRT-compatible tags"
    status: pending
  - id: openrouter-tier
    content: "Add OpenRouter tier to KV-Engine: when agent engine_config specifies openrouter, use KV memory/context but route inference to external model"
    status: pending
  - id: agent-resolution
    content: "Agent definition sync: Busy Bee syncs RCRT agent definitions (personality, weights, engine_config) to KV-Engine Redis on change"
    status: pending
  - id: observation-loop
    content: "Tool observation re-entry: when tool-completed events arrive, re-enter /v1/generate with observation in conversation_turns"
    status: pending
  - id: storyteller-integration
    content: Modify Storyteller to write narrative summaries as KV-Engine memory nodes instead of separate story breadcrumbs
    status: pending
isProject: false
---

# KV-Engine in RCRT: Integrated Architecture

## The Key Insight

KV-Engine is not "another service" — it **replaces two RCRT services** (Context Builder + Packet Transformer) and **absorbs a third** (Embedder) while adding capabilities none of them had: persistent vector memory, LOD allocation, KV cache warming, and tiered inference.

But RCRT's other services (API Gateway, Tool Executor, Scheduler, Storyteller) stay exactly as they are. The event-driven choreography stays. The three primitives stay. KV-Engine slots in where the intelligence gap was.

## What Changes, What Stays

```mermaid
graph TB
    subgraph stays [RCRT Services - Unchanged]
        GW[API Gateway<br/>Go - Auth, SSE, Webhooks]
        TE[Tool Executor<br/>Deno Sandbox]
        SCHED[Scheduler<br/>Proactive Triggers]
        BEES[Busy Bees<br/>Background Workers]
    end
    subgraph replaced [Replaced by KV-Engine]
        CB[Context Builder<br/>REMOVED]
        PT[Packet Transformer<br/>REMOVED]
        EMB[Embedder<br/>REMOVED]
        FAISS_OLD[FAISS Service<br/>REMOVED]
    end
    subgraph kv [KV-Engine - New]
        KVAPI[KV-Engine API<br/>Python - FastAPI]
        FAISS_NEW[FAISS Sidecar<br/>In-process]
        REDIS[Redis<br/>Hot Memory]
        VLLM[vLLM<br/>Qwen3-8B on L4]
        VERTEX[Vertex AI<br/>Qwen3-4B Embeddings]
    end
    subgraph external [External Models - New Tier]
        OR[OpenRouter<br/>Claude / GPT]
    end
    GW --> KVAPI
    KVAPI --> FAISS_NEW
    KVAPI --> REDIS
    KVAPI --> VLLM
    KVAPI --> VERTEX
    KVAPI --> OR
    KVAPI --> TE
    SCHED --> GW
    BEES --> KVAPI
```




| Service                | Status   | Reason                                                                                                                                                 |
| ---------------------- | -------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **API Gateway**        | KEEP     | Auth, SSE streaming, webhooks, tenant routing - all unchanged                                                                                          |
| **Context Builder**    | REPLACED | KV-Engine does L18 viewpoint context assembly natively                                                                                                 |
| **Packet Transformer** | REPLACED | KV-Engine has vLLM inference built in                                                                                                                  |
| **Embedder**           | ABSORBED | KV-Engine embeds on write via Vertex AI Qwen3-4B                                                                                                       |
| **FAISS service**      | ABSORBED | FAISS sidecar runs in-process in KV-Engine                                                                                                             |
| **Tool Executor**      | KEEP     | Deno sandbox, RCRT owns tool execution. KV-Engine emits tool requests as breadcrumbs                                                                   |
| **Storyteller**        | MODIFIED | Writes narrative to KV-Engine memory instead of separate story breadcrumbs. Can still use a cheap external model (Gemini Flash) for summary generation |
| **Scheduler**          | KEEP     | Creates proactive trigger breadcrumbs unchanged                                                                                                        |
| **Busy Bees**          | KEEP     | Background classification/tagging unchanged, can write to KV-Engine                                                                                    |


## The Three-Tier Model Architecture

This is the central design decision. **Not every query needs the same model.**

### Tier 1: Qwen3-8B on vLLM (Fast, Fixed-Cost, Handles 80%+)

- **What it handles**: Factual recall, status queries, meeting prep, drafts, simple tool routing, proactive briefings, end-of-day summaries, calendar lookups, document references
- **Latency**: 1-5 seconds
- **Cost**: Fixed GPU (L4 instance), zero per-token billing
- **Context**: Full LOD allocation from memory field + conversation centroid + momentum
- **Our evidence**: 86-93% topic coverage on 15 PA scenarios, 100% on Google Workspace queries

This is the workhorse. The PA tests prove it handles the vast majority of real PA work: synthesis, cross-referencing, temporal reasoning, draft generation, and factual recall.

### Tier 2: External Models via OpenRouter (Powerful, Per-Token, Handles ~15%)

- **What it handles**: Multi-step planning, novel creative work, complex code generation, tool creation, agent creation, ambiguous reasoning that requires deep chain-of-thought
- **Models**: Claude Sonnet for reasoning, GPT-4o for tool calling, Claude Haiku for quick summaries
- **Latency**: 3-10 seconds
- **Cost**: Per-token via OpenRouter
- **Context**: KV-Engine provides the assembled context packet, external model does the reasoning
- **When**: Agent's `engine_config` specifies OpenRouter, OR Qwen3-8B escalates

This handles the 5% of queries where Qwen3-8B's reasoning depth is insufficient (like our Priority Reasoning scenario at 32%). It also handles tool creation and agent creation which require code generation.

### Tier 3: Small Models (Cheap, Background, Handles Classification)

- **What it handles**: Intent enrichment, promise detection, routing classification, story summarization
- **Models**: Qwen3-4B, Gemini Flash
- **Latency**: <1 second
- **Cost**: Minimal (Vertex AI, or small vLLM instance)
- **When**: Busy Bee tasks, background processing

This is unchanged from current RCRT — Busy Bees already use small models.

## How Routing Works

RCRT already has the mechanism: **agent definitions specify their engine**. Each agent's `engine_config` determines which tier handles it:

```json
// Specialist agents -> Tier 1 (Qwen on GPU, fast and cheap)
{
  "agent_id": "calendar-specialist",
  "engine_config": {
    "type": "kv-engine",
    "model_tier": "balanced"
  }
}

// Coordinator agents -> Tier 1 for routine, Tier 2 for planning
{
  "agent_id": "pa-coordinator",
  "engine_config": {
    "type": "kv-engine",
    "model_tier": "balanced",
    "escalation": {
      "provider": "openrouter",
      "model": "anthropic/claude-sonnet-4-20250514",
      "triggers": ["tool-creation", "agent-creation", "complex-planning"]
    }
  }
}

// Chat agent -> Tier 1 always (conversation is Qwen's sweet spot)
{
  "agent_id": "chat",
  "engine_config": {
    "type": "kv-engine",
    "model_tier": "balanced"
  }
}

// App Builder -> Tier 2 always (needs code generation)
{
  "agent_id": "app-builder",
  "engine_config": {
    "type": "openrouter",
    "model": "anthropic/claude-sonnet-4-20250514"
  }
}
```

**No magic routing classifier needed.** RCRT's existing agent definitions already determine which engine handles each agent. The KV-Engine provides the context for ALL tiers — even when Claude handles inference, the memory retrieval and LOD allocation still come from KV-Engine.

## The Request Lifecycle

```mermaid
sequenceDiagram
    participant U as User
    participant GW as API Gateway
    participant PS as Pub/Sub
    participant KV as KV-Engine
    participant TE as Tool Executor
    participant OR as OpenRouter

    U->>GW: "What do I need to know today?"
    GW->>PS: breadcrumb.created
    PS->>KV: Event: new message for agent:chat
    
    Note over KV: 1. Embed query + conv turns<br/>2. FAISS search (28 nodes)<br/>3. Resolve pinned goals/tasks<br/>4. L18 viewpoints + LOD<br/>5. Recency boost<br/>6. Assemble prompt by content_type
    
    KV->>KV: Qwen3-8B generates response
    KV->>PS: breadcrumb.created (agent response)
    PS->>GW: SSE stream to user
    GW->>U: "Good morning! Here's your day..."
    
    Note over KV: Total: ~3-5 seconds
```



**With tool calls:**

```mermaid
sequenceDiagram
    participant U as User
    participant GW as API Gateway
    participant PS as Pub/Sub
    participant KV as KV-Engine
    participant TE as Tool Executor

    U->>GW: "Check my calendar for conflicts"
    GW->>PS: breadcrumb.created
    PS->>KV: Event: message for agent:chat
    
    KV->>KV: Qwen3-8B: tool_call(calendar-read)
    KV->>PS: breadcrumb.created (tool_request)
    PS->>TE: Execute calendar-read in Deno
    TE->>PS: breadcrumb.created (observation)
    PS->>KV: Observation arrives
    
    Note over KV: Re-enter generate with observation<br/>Qwen3-8B synthesizes response
    
    KV->>PS: breadcrumb.created (final response)
    PS->>GW: SSE stream
    GW->>U: "You have a conflict at 2pm..."
```



**With Tier 2 escalation:**

```mermaid
sequenceDiagram
    participant U as User
    participant KV as KV-Engine
    participant OR as OpenRouter

    U->>KV: "Create a new tool that integrates with Stripe"
    
    Note over KV: Agent is app-builder<br/>engine_config.type = openrouter
    
    KV->>KV: Retrieve context via FAISS + LOD
    KV->>KV: Assemble context packet
    KV->>OR: Context + query -> Claude Sonnet
    OR->>KV: Tool definition with TypeScript code
    KV->>KV: Create breadcrumb (interpret:executable)
    
    Note over KV: KV-Engine provides memory<br/>Claude provides reasoning
```



## Multi-Agent: How Agents Call Agents

RCRT's existing patterns work unchanged. The difference: all agents read from the same KV-Engine memory field.

**The Coordinator + Specialist pattern with KV-Engine:**

1. User says "Plan my day"
2. PA Coordinator (Qwen3-8B) reads memory → sees calendar, tasks, emails
3. Coordinator emits: `task` breadcrumb for Calendar Specialist
4. Calendar Specialist (Qwen3-8B, same vLLM, different agent_id + weights) reads memory → finds calendar conflicts
5. Specialist reports `observation` breadcrumb
6. Coordinator synthesizes → responds to user

**Why this works efficiently on one vLLM instance:**

- Each agent has a different `agent_id` → different weight profile → different L18 viewpoints
- The vLLM KV cache is shared — calendar context cached from the Coordinator's query is reused by the Calendar Specialist
- Specialists have smaller position budgets (2000 tokens vs 8192) → faster inference
- All agents share the same FAISS index → no data duplication

**The key architectural decision: agents share memory but have isolated views.**

Each agent's personality seed + weight profile + position budget gives it a different "lens" on the same memory field. The PA Coordinator sees goals heavily weighted. The Calendar Specialist sees calendar events heavily weighted. Same data, different perspectives.

## What KV-Engine Needs for RCRT Integration

### New: Pub/Sub Consumer

KV-Engine needs to consume breadcrumb events from RCRT's Pub/Sub topics:

- Subscribe to `breadcrumb-created` where tags contain the target agent's consumer tag
- Determine which agent should handle it
- Call /v1/generate internally
- Publish response breadcrumb

This is a thin adapter layer — the existing Go Context Builder code can become this adapter, calling KV-Engine's API instead of doing its own context assembly.

### New: Tool Request Emission

When Qwen3-8B returns a tool_call, KV-Engine creates a breadcrumb with:

- `interpret:tool-request`
- `tool:{tool-name}`
- `return-to:{agent-id}`
- `session:{session-id}`

The existing RCRT Tool Executor picks this up via Pub/Sub and executes it. The observation comes back as another breadcrumb event that KV-Engine processes.

### New: Escalation to OpenRouter

When an agent's `engine_config` specifies `openrouter`, KV-Engine:

1. Does all the memory retrieval + LOD allocation (this is its core value)
2. Packages the assembled context into OpenRouter's format
3. Calls OpenRouter for inference instead of local vLLM
4. Returns the response

The memory/context layer is always KV-Engine. Only the inference layer changes.

### New: Agent Definition Resolution

KV-Engine needs to resolve agent definitions from RCRT's breadcrumb store. Options:

1. **API call**: KV-Engine queries RCRT's API Gateway for agent definitions
2. **Redis sync**: A Busy Bee syncs agent definitions to KV-Engine's Redis on change
3. **Startup load**: KV-Engine loads agent definitions at startup, refreshes periodically

Option 2 is most RCRT-compliant (event-driven, no polling).

## Cost Model

This architecture has a compelling cost structure:


| Tier                  | Volume          | Cost Model                           | Estimated  |
| --------------------- | --------------- | ------------------------------------ | ---------- |
| Tier 1 (Qwen3-8B)     | 80% of queries  | Fixed L4 GPU: ~$750/month            | Flat       |
| Tier 2 (Claude/GPT)   | 15% of queries  | Per-token: ~$3/M input, $15/M output | Variable   |
| Tier 3 (Small models) | 5% (background) | Vertex AI: minimal                   | ~$50/month |
| Memory (Redis)        | Always on       | Memorystore: ~$75/month              | Flat       |
| Embedding             | Per write       | Vertex AI Qwen3-4B                   | ~$20/month |


**Compared to current**: All queries going through OpenRouter (Claude/GPT) at per-token rates. Moving 80% to fixed-cost GPU inference dramatically reduces variable costs while maintaining quality.

## What NOT to Build

- **Custom routing classifier**: RCRT's agent definitions already handle routing. Don't add ML-based query classification.
- **Duplicate tag system in KV-Engine**: Use `content_type` and `source_type` on memory nodes, but don't replicate RCRT's full tag taxonomy. Tags live in RCRT.
- **Session management in KV-Engine**: RCRT owns sessions. KV-Engine receives session context as conversation_turns.
- **Agent lifecycle in KV-Engine**: RCRT creates/destroys agents as breadcrumbs. KV-Engine reads agent configs but doesn't manage them.
- **Storyteller replacement**: The Storyteller's narrative generation can stay as a Busy Bee, but it writes to KV-Engine memory instead of separate story breadcrumbs.

## Summary: Who Does What


| Responsibility                              | Owner                               |
| ------------------------------------------- | ----------------------------------- |
| Auth, API, SSE streaming                    | RCRT API Gateway                    |
| Tenant isolation, RBAC                      | RCRT API Gateway                    |
| Event choreography                          | RCRT Pub/Sub                        |
| Agent definitions, lifecycle                | RCRT Breadcrumb Store               |
| Tool execution (Deno sandbox)               | RCRT Tool Executor                  |
| Proactive scheduling                        | RCRT Scheduler                      |
| Background classification                   | RCRT Busy Bees                      |
| **Memory storage + retrieval**              | **KV-Engine (Redis + FAISS + GCS)** |
| **Embedding generation**                    | **KV-Engine (Vertex AI Qwen3-4B)**  |
| **Context assembly (L18 viewpoints + LOD)** | **KV-Engine**                       |
| **Prompt formatting (content-type groups)** | **KV-Engine (PrefixAssembler)**     |
| **Tier 1 inference (Qwen3-8B)**             | **KV-Engine (vLLM)**                |
| **Tier 2 inference (Claude/GPT)**           | **KV-Engine -> OpenRouter**         |
| **Narrative memory generation**             | **Storyteller Bee -> KV-Engine**    |


KV-Engine becomes RCRT's "brain stem" — it handles memory, context, and inference. RCRT handles everything else: auth, routing, tool execution, scheduling, and the event-driven choreography that ties it all together.