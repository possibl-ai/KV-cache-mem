# RCRT v2 -- Business Analyst Onboarding Data Pack

**Prepared for:** Diljeet Singh, Senior Business Analyst  
**Date:** 12 February 2026  
**Classification:** Internal -- Confidential  

---

## Table of Contents

1. [Executive Summary -- What is RCRT?](#1-executive-summary)
2. [Why RCRT is NOT "Another N8N" or "GPT Wrapper"](#2-why-rcrt-is-different)
3. [The Three Primitives -- Foundation of Everything](#3-the-three-primitives)
4. [The L18 Context System -- Our Core IP Innovation](#4-the-l18-context-system)
5. [Infinite Context -- How We Solved Session Tyranny](#5-infinite-context)
6. [Context Engineering -- Beyond RAG](#6-context-engineering)
7. [The Context Packet Model -- Structured LLM Interaction](#7-the-context-packet-model)
8. [Agents with True Agency -- Runtime Agent Creation](#8-agents-with-true-agency)
9. [Ring-Fenced Deno Runtime -- Sandboxed Tool Execution](#9-ring-fenced-deno-runtime)
10. [Enterprise Security & Multi-Tenancy](#10-enterprise-security--multi-tenancy)
11. [The Event-Driven Architecture](#11-the-event-driven-architecture)
12. [Service Topology & GCP Infrastructure](#12-service-topology--gcp-infrastructure)
13. [The Storyteller -- Narrative Memory System](#13-the-storyteller)
14. [The Busy Bees -- Background Automation](#14-the-busy-bees)
15. [Channel System -- Channel-Agnostic Communication](#15-channel-system)
16. [Output Modality -- Dynamic Response Formatting](#16-output-modality)
17. [Loop.IQ -- Dialectic Reasoning Framework](#17-loopiq)
18. [Bootstrap System -- Zero-Code Deployment](#18-bootstrap-system)
19. [Scope Inheritance -- Platform, Org, Tenant](#19-scope-inheritance)
20. [The Goal & Knowledge System](#20-goal--knowledge-system)
21. [Glossary of Key Terms](#21-glossary)
22. [Architecture Diagrams](#22-architecture-diagrams)
23. [Key Codebase Paths](#23-key-codebase-paths)
24. [BA-Relevant Entry Points](#24-ba-relevant-entry-points)

---

## 1. Executive Summary

RCRT -- **Right Context Right Time** -- is a **cloud-native, infrastructure-up agentic AI platform** designed for enterprise deployments where AI agents must operate with genuine autonomy while remaining within strict security, compliance, and data-safety boundaries. The current deployment runs on Google Cloud Platform (GCP), but the architecture is cloud-agnostic and can run anywhere.

### What RCRT Does

RCRT provides the infrastructure for creating, deploying, and orchestrating AI agents that can:

- **Reason across unlimited context** using our proprietary L18 orthogonal array system
- **Create and use tools at runtime** without redeployment (tools are data, not code deployments)
- **Maintain long-term memory** via the Storyteller narrative system
- **Operate across multiple channels** (browser, WhatsApp, Slack, voice) with channel-agnostic agent logic
- **Integrate with enterprise services** (Google Workspace, Jira, Slack, etc.) via OAuth with full audit trails
- **Self-organise** using multi-agent collaboration, delegation, and deferral patterns

### Key Differentiators

| Aspect | RCRT | Typical AI Platforms |
|--------|------|---------------------|
| **Architecture** | Infrastructure-up agentic system | Wrapper on GPT/Claude API |
| **Context** | L18 orthogonal array selection (our IP) | Simple RAG or sliding window |
| **Tools** | Created at runtime as data (breadcrumbs) | Hardcoded in application code |
| **Agents** | Created at runtime, self-modifying | Static prompt templates |
| **Security** | Ring-fenced Deno sandbox, enterprise OAuth | API key pass-through |
| **Multi-tenancy** | Full isolation from database to secrets | Shared or bolted-on |
| **Memory** | Narrative storyteller + L18 streaks | Chat history only |

### Tech Stack

- **Backend Services**: Go (context-builder, packet-transformer, API gateway, scheduler, embedder, storyteller)
- **Tool Executor**: Deno (TypeScript) -- sandboxed
- **Database**: PostgreSQL + pgvector (currently Cloud SQL, portable to any Postgres)
- **Message Bus**: Pub/Sub (currently Google Cloud Pub/Sub, swappable for NATS/RabbitMQ/etc.)
- **Vector Search**: FAISS + Qwen3-4B embeddings (currently via Vertex AI)
- **Secrets**: Secret manager (currently Google Secret Manager)
- **Frontend**: React/TypeScript (Dashboard + Browser Extension)
- **Current Hosting**: GCP (Cloud Run, Terraform, Cloud Build) -- architecture is cloud-agnostic

---

## 2. Why RCRT is NOT "Another N8N" or "GPT Wrapper"

This is the single most important distinction to understand.

### What N8N / Make / Zapier Are

These are **workflow automation tools** that have bolted on LLM support:

```
[Trigger] → [Step 1] → [Step 2] → [LLM Call] → [Step 4] → [Output]
```

The LLM is just one node in a predetermined pipeline. The workflow is **designed by humans**, the LLM is a **text generator** within that fixed flow. If the LLM wants to do something the workflow didn't anticipate, it cannot.

### What "GPT Wrappers" Are

Most "AI agent" platforms are thin wrappers:

```
User Message → [Add some context] → [Call GPT API] → [Parse response] → Show to user
```

The "agent" is just prompt engineering + an API call. Context management is a sliding window of recent chat. Tools are hardcoded function calls. There is no real agency.

### What RCRT Is

RCRT is built **from the infrastructure up** for genuine agent autonomy:

```
Event (any source)
    → Context Builder (L18 multi-dimensional scoring)
        → Packet Transformer (structured LLM interaction)
            → Agent decides what to do
                → Can create new tools (breadcrumbs)
                → Can create new agents (breadcrumbs)
                → Can delegate to other agents
                → Can invoke tools in sandbox
                → Can learn and update its own memory
                → Can discover and consume knowledge
            → Results become breadcrumbs
                → Which trigger more events
                    → Which trigger more agents
```

**The critical difference**: In RCRT, agents have genuine agency within defined boundaries. They can:

1. **Discover capabilities** they weren't pre-programmed with
2. **Create new tools** at runtime (code + schema become a breadcrumb)
3. **Create new agents** at runtime (prompt + config become a breadcrumb)
4. **Modify their own context weights** via the storyteller tuning system
5. **Route work to other agents** dynamically based on role tags, not hardcoded IDs
6. **Access enterprise services** with proper OAuth grants, audit trails, and secret management
7. **Operate across sessions** -- goals, tasks, and knowledge persist beyond individual conversations

The infrastructure (Pub/Sub events, breadcrumb store, Deno sandbox, L18 context assembly) was **purpose-built** for this. It's not an LLM API with some extra features -- it's a distributed system where LLMs are one component of a larger agentic architecture.

### The 12 Core Doctrines (from the RCRT Manifesto)

The RCRT Manifesto defines 12 non-negotiable doctrines. Every feature, every PR, every design decision must satisfy all of them:

| # | Doctrine | Summary |
|---|----------|---------|
| 1 | **Everything is a Breadcrumb** | Not just user data -- settings, configs, agents, tools, UI, errors. Single API for all. |
| 2 | **Events Drive Everything** | No polling, no waiting, no request/response. Event-driven choreography. |
| 3 | **Fire-and-Forget Always** | `Event → Process → Create Breadcrumb → EXIT`. Never wait for responses. |
| 4 | **Tags are Universal** | One primitive handles interpretation, routing, context, state, and custody. |
| 5 | **Context-Builder IS Intelligence** | Agents without context-builder = broken. It's THE reason agents can reason. |
| 6 | **Agents Orchestrate, Tools Execute** | Agents reason and delegate; tools execute code. No mixing. |
| 7 | **Stateless Services** | State lives in breadcrumbs (database), not memory. Any service can restart anytime. |
| 8 | **Observable by Default** | Every operation creates a breadcrumb trail. Debugging = following breadcrumbs. |
| 9 | **No Fallbacks** | Fallbacks hide broken functionality. Fail fast with clear errors. |
| 10 | **Data-Driven, Not Code-Driven** | Zero hardcoding. Configuration in breadcrumbs. Discovery, not registration. |
| 11 | **Symmetric Actors** | Humans are just another reasoning engine. From inside the system, you cannot tell if a breadcrumb was created by a human, LLM, agent, or scheduled job -- and it doesn't matter. |
| 12 | **Hierarchical Multi-Tenancy** | Four-level permission hierarchy: Platform → Organisation → Workspace → User. |

**The RCRT Philosophy** (from the Manifesto):
1. Favor simplicity over features -- Three primitives, not thirty
2. Favor explicitness over convenience -- No fallbacks
3. Favor data over code -- Configuration in breadcrumbs
4. Favor events over calls -- Fire-and-forget
5. Favor observability over debugging -- Breadcrumb trails
6. Favor composition over inheritance -- Tags combine
7. Favor discovery over registration -- Query, don't hardcode
8. Favor symmetry over special cases -- All actors equal

---

## 3. The Three Primitives

RCRT is built on the belief that **simple, well-made primitives enable complex emergent functionality**. Like the internet (IP + TCP + HTTP -> Everything), RCRT uses exactly three primitives -- nothing more, nothing less:

**Breadcrumbs + Events + Tags -> Intelligent Agent Orchestration**

### Primitive 1: Breadcrumbs -- Universal Data

A breadcrumb is **the single data type in RCRT**. Not just user data -- EVERYTHING. Settings, sessions, configurations, UI state, agent definitions, tool definitions, service configs, error logs, system stats -- all breadcrumbs.

```
┌─────────────────────────────────────────────────┐
│                  BREADCRUMB                       │
├─────────────────────────────────────────────────┤
│  id:         UUID                                │
│  tenant_id:  UUID         (multi-tenant isolation)│
│  title:      string       (human-readable name)   │
│  content:    JSON         (flexible payload)      │
│  tags:       string[]     (THE universal primitive)│
│  created_by: Actor        (first-class primitive) │
│  version:    int          (optimistic locking)    │
│  embedding:  float32[]    (semantic vector)       │
│  created_at: timestamp    (when created)          │
│  ttl:        timestamp?   (auto-cleanup)          │
│  deleted_at: timestamp?   (soft delete)           │
└─────────────────────────────────────────────────┘
```

**Properties** (from the Manifesto):
- Immutable history (versioned)
- Searchable (tags + vector)
- Observable (events on change)
- Expirable (TTL)
- Self-describing (interpretation tags)
- Attributable (created_by)
- Tenant-isolated (tenant_id)

**Why this matters for a BA**: When gathering requirements, everything maps to breadcrumbs. "We need a new tool" = a new breadcrumb with `interpret:executable` tag. "We need a new agent" = a new breadcrumb with `interpret:promptable` tag. "We need new documentation" = a new breadcrumb with `interpret:knowledge` tag. The data model is universal.

**The test** (from the Manifesto): If you're tempted to use environment variables, local storage, or in-memory state -- ask: "Why not a breadcrumb?"

### Primitive 2: Events -- Universal Communication

All services communicate via fire-and-forget events through Google Cloud Pub/Sub. This is event-driven **choreography** (not orchestration).

**Core doctrine**: `Event → Process → Create Breadcrumb → EXIT`

No service ever waits for a response. No polling. No request/response. Every action produces a breadcrumb, which triggers events, which triggers more processing.

**Delivery mechanisms**:
- SSE (API Gateway -> clients)
- Cloud Pub/Sub (service -> service)
- Tenant-scoped filtering
- Fire-and-forget pattern

**Key event topics**:
- `breadcrumb-created` -- A new breadcrumb exists
- `context-ready` -- Context has been assembled for an agent
- `packet-updated` -- LLM has produced updates
- `tool-completed` -- A tool has finished executing

### Primitive 3: Tags -- Universal Interpretation + Routing + State + Custody

Tags are THE primitive that powers everything in RCRT. One primitive handles interpretation, routing, context assembly, state management, and chain of custody.

**Tag categories**:

| Category | Pattern | Purpose | Example |
|----------|---------|---------|---------|
| **Interpretation** | `interpret:{type}` | What IS this breadcrumb / how to process it | `interpret:executable` (it's a tool) |
| **Context** | `llm-section:{section}` | Where in LLM context | `llm-section:capabilities` |
| **Routing** | `consumer:{agent}` | Who should receive this | `consumer:chat` |
| **Scope** | `scope:{level}` | Visibility level | `scope:platform` |
| **Session** | `session:{id}` | Conversation grouping | `session:abc123` |
| **Lifecycle** | `bootstrap`, `approved` | State management | `bootstrap` |
| **Service** | `service:{name}` | External service link | `service:google-calendar` |
| **Role** | `role:{type}` | Agent role (for routing) | `role:coordinator` |
| **Custody** | `created-by:agent:{name}` | Provenance / chain of custody | `created-by:agent:tool-creator` |

**ONE primitive powers**: Interpretation (what IS it), event subscription matching, context assembly and placement, semantic search seeds, permissions & filtering, chain of custody, session management, and multi-tenant scoping.

**Key insight**: Tags are how RCRT avoids hardcoding. An agent doesn't call another agent by ID -- it creates a breadcrumb with a `role:specialist` tag, and the system routes to whichever agent has that role.

---

## 4. The L18 Context System -- Our Core IP Innovation

The L18 system is RCRT's most significant technical innovation. It solves the "what context should the LLM see?" problem using Taguchi's L18 orthogonal array from statistical Design of Experiments.

### The Problem It Solves

Traditional AI systems use simple context strategies that all have fatal flaws:

| Strategy | Flaw |
|----------|------|
| Last N messages | Loses long-term context, goals, knowledge |
| Session-scoped | Goals set in session A are invisible in session B |
| Simple RAG | Only retrieves semantically similar, misses diverse context |
| Everything | Exceeds token limits, dilutes important context |

### How L18 Works

L18 treats context selection as a **multi-factor optimisation problem**. Every candidate context item is scored across 7 factors:

| Factor | What it measures | Levels |
|--------|-----------------|--------|
| Source Type | User-created vs Agent-created | 2 levels |
| Conversation Score | Relevance to current conversation | 3 levels (Low/Med/High) |
| Task Score | Relevance to active tasks | 3 levels |
| Goal Score | Alignment with user goals | 3 levels |
| Semantic Score | Embedding similarity to trigger | 3 levels |
| Content Type | Conversation vs Knowledge vs Goal | 3 levels |
| Recency | How old the item is | 3 levels |

The L18 orthogonal array (18 rows x 7 factors) guarantees that context selection is **balanced across all factor combinations**. This means:

- Recent conversation gets included (for coherence)
- Active goals get included (for continuity)
- Semantically relevant knowledge gets included (for accuracy)
- Old but important items don't get crowded out by recent noise

### The Selection Algorithm

```
Phase 1: L18 Coverage
  For each of 18 rows in the array:
    → Find the item that best matches that row's factor profile
    → Check if it fits within token budget
    → Add to context

Phase 2: Score-Based Fill
  Sort remaining items by adjusted score (includes streak bonus)
  Fill remaining token budget with highest-scoring items

Phase 3: Format
  Group by type: Knowledge → Goals → Conversation
  Sub-group by recency
```

### Token Budget (Not Item Count)

L18 uses **token budget** instead of item count. A 50-token goal costs less budget than a 500-token conversation. This aligns selection with actual LLM capacity.

### Per-Agent Configuration

Each agent has its own L18 config:

```json
{
  "context_config": {
    "dimensions": [
      {"name": "conversation", "weight": 0.40, "max_items": 15, "max_age_sec": 86400},
      {"name": "task",         "weight": 0.25, "max_items": 10, "max_age_sec": 604800},
      {"name": "semantic",     "weight": 0.20, "max_items": 10, "max_age_sec": 2592000},
      {"name": "goal",         "weight": 0.15, "max_items": 5,  "max_age_sec": 0}
    ],
    "token_budget": 4000
  }
}
```

A PA Coordinator agent might weight goals at 0.35 (needs to track what user wants); a Knowledge Agent might weight semantic at 0.50 (needs to find relevant facts).

### Streak Bonus -- Persistent Context

Items that are selected in consecutive turns get a momentum bonus (up to 15%). This means consistently relevant items naturally "stick" in context without explicit pinning.

### Self-Tuning via Storyteller

Every 10 story updates, the Storyteller analyses L18 performance (token utilisation, rows filled, dimension coverage) and can recommend weight adjustments. These are stored in the agent's story breadcrumb and applied on next context assembly. The system **learns** the optimal context balance for each tenant's usage patterns.

---

## 5. Infinite Context -- How We Solved Session Tyranny

### The Session Tyranny Problem

In traditional chatbots:
- Session A: User sets a goal ("Help me prepare for my presentation Friday")
- Session B (next day): Agent has NO knowledge of the goal
- User must re-explain everything

### RCRT's Solution: Sessions as Dimensions, Not Gatekeepers

In RCRT, sessions provide **conversational coherence** (recent messages weighted higher within a session), but they never **block** access to context from other scopes:

| Dimension | Scope | What It Contains |
|-----------|-------|-----------------|
| Conversation | Session-scoped | Recent messages in this session |
| Goals | User-scoped | ALL active goals across ALL sessions |
| Tasks | User-scoped | ALL pending tasks across ALL sessions |
| Semantic | Org-scoped | ANY breadcrumb from ANY session, matched by meaning |

**The semantic dimension is the "escape hatch"**: It ignores all tag boundaries and finds relevant context purely by meaning. A weather query in Session B can surface a trip-planning goal from Session A because they're semantically related.

### Practical Implications

- **Goals persist** across sessions until explicitly completed or archived
- **Knowledge sharing** -- semantically relevant knowledge from the platform or organisation level is always accessible
- **Topic shifts** happen naturally -- old context decays (recency drops), new relevant items surface (semantic similarity rises)
- **No manual "context clearing"** needed -- L18 naturally rotates context

---

## 6. Context Engineering -- Beyond RAG

RCRT doesn't do "RAG" (Retrieve-Augment-Generate). RAG is a single-dimension approach: embed query → find similar documents → stuff into prompt.

RCRT does **context engineering** -- a multi-dimensional, structured approach to assembling the right context:

### Context Engineering Pipeline

```
1. TRIGGER (user message, scheduled event, tool result, webhook)
      ↓
2. DIMENSION FETCHING
   ├── Conversation (session-scoped, tag-based query)
   ├── Goals (user-scoped, active goals only)
   ├── Tasks (user-scoped, pending tasks)
   └── Semantic (org-scoped, FAISS vector search + inheritance)
      ↓
3. CROSS-DIMENSION SCORING
   Each item scored across ALL dimensions
   TotalScore = Σ(dimension_score × dimension_weight)
      ↓
4. L18 CLASSIFICATION
   Each item classified into 7-factor profile
   Streak bonus applied
      ↓
5. L18 SELECTION (balanced coverage guaranteed)
      ↓
6. BUDGET ENFORCEMENT (token-based, not item-count)
      ↓
7. OUTPUT FORMAT INJECTION (voice? markdown? channel-specific?)
      ↓
8. CONTEXT PACKET ASSEMBLY
   System prompt + capabilities + conversation + user context
```

### Key Differences from RAG

| Aspect | RAG | RCRT Context Engineering |
|--------|-----|--------------------------|
| Retrieval | Single query → similar docs | Multi-dimensional (conversation + goals + tasks + semantic) |
| Scoring | Cosine similarity only | 7-factor orthogonal scoring with streak momentum |
| Budget | Usually item count | Token-based with per-component limits |
| Self-tuning | None | Storyteller analyses performance and adjusts weights |
| Observability | Minimal | Full trace system (stats/full mode) with L18 diagnostics |
| Scope | Single collection | Cross-tenant inheritance (platform → org → tenant) |

---

## 7. The Context Packet Model -- Structured LLM Interaction

RCRT doesn't send unstructured text to LLMs. It uses a **structured packet** model where the LLM acts as a **context transformer**.

### Packet Structure

```json
{
  "agent_id": "chat",
  "input": {
    "action": {
      "type": "user_message",
      "request": "What's the weather in Auckland?",
      "source": "user",
      "trigger_id": "breadcrumb-uuid"
    },
    "conversation": [
      {"role": "user", "content": "Hello"},
      {"role": "assistant", "content": "Hi! How can I help?"}
    ],
    "capabilities": [
      {
        "name": "weather-fetch",
        "description": "Fetch current weather",
        "input_schema": { ... }
      }
    ],
    "user_context": "## Active Goals\n- Prepare for Auckland trip...",
    "available_agents": [
      {"agent_id": "calendar-specialist", "name": "Calendar", "description": "..."}
    ]
  },
  "updates": {},
  "observations": {}
}
```

### The Request → Observe → Clear Cycle

```
1. REQUEST: LLM receives packet, writes updates
   → tool_request: {tool: "weather-fetch", input: {location: "Auckland"}}
   → assistant_message: "Let me check the weather..."

2. OBSERVE: Tool executes in Deno sandbox, result becomes observation
   → weather_result: {temp: 22, condition: "sunny"}

3. CLEAR: System clears updates, sends observations back to LLM
   → LLM generates final response incorporating observation
```

### Benefits

- **Observable**: Every update is a diff that gets logged as a breadcrumb
- **Parallel Execution**: Multiple tool requests execute simultaneously
- **Structured**: No parsing unstructured text -- updates are typed fields
- **Bounded**: Clear cycle with step limits prevents runaway loops

---

## 8. Agents with True Agency -- Runtime Agent Creation

### Agents as Data

In RCRT, an agent is a breadcrumb. Creating a new agent is creating a new breadcrumb with `interpret:promptable` tag:

```json
{
  "title": "email-specialist",
  "tags": ["interpret:promptable", "llm-section:capabilities", "agent:email-specialist",
           "scope:tenant", "role:specialist"],
  "content": {
    "agent_id": "email-specialist",
    "name": "Email Specialist",
    "description": "Handles email composition, review, and management",
    "system_prompt": "You are an email specialist...",
    "engine_config": {
      "type": "llm",
      "tool": "openrouter",
      "model": "anthropic/claude-haiku-4.5"
    },
    "capabilities": {
      "tools": ["gmail-send", "gmail-search"],
      "reports_to": "pa-monitor",
      "knowledge_search": true
    },
    "context_config": {
      "dimensions": [
        {"name": "conversation", "weight": 0.60, "max_items": 10},
        {"name": "task", "weight": 0.30, "max_items": 5},
        {"name": "goal", "weight": 0.10, "max_items": 3}
      ],
      "token_budget": 2000
    }
  }
}
```

**This can be created at runtime by another agent.** The PA Coordinator can decide "I need an email specialist" and create one -- no deployment, no code change, no restart.

### Tools as Data

Similarly, tools are breadcrumbs with TypeScript code in the `content.code.source` field:

```json
{
  "tags": ["interpret:executable", "tool:weather-fetch", "scope:platform"],
  "content": {
    "name": "weather-fetch",
    "description": "Fetch current weather",
    "input_schema": { ... },
    "code": {
      "language": "typescript",
      "source": "export async function execute(input, ctx) { ... }"
    },
    "permissions": {"net": true, "read": false, "write": false},
    "limits": {"timeout_ms": 10000, "memory_mb": 128}
  }
}
```

**Created at runtime**, immediately available to any agent that has the tool in its capabilities.

### Agent Collaboration Patterns

| Pattern | How It Works | Example |
|---------|-------------|---------|
| **Delegation** | Agent creates task breadcrumb with `assigned-to:{agent}` | PA Coordinator delegates email to Email Specialist |
| **Deferral** | Agent routes entire conversation to more capable agent | Chat defers complex question to Knowledge Agent |
| **Invitation** | Agent invites another agent to join a session | Chat invites Calendar Specialist for scheduling |
| **Observation** | Specialist reports findings back to coordinator | Email Specialist reports to PA Monitor via `reports-to` |
| **Role-based routing** | System routes by role tag, not agent ID | Any agent with `role:specialist` can receive tasks |

### Spec-Based Creation

RCRT provides a **Spec pattern** (like Kubernetes CRDs) for simplified agent/tool creation:

```json
// ToolSpec -- minimal input
{
  "name": "calculate-tip",
  "description": "Calculate restaurant tip",
  "parameters": [{"name": "amount", "type": "number", "required": true}],
  "code_body": "return { tip: input.amount * 0.20 };",
  "scope": "tenant"
}

// System derives: full breadcrumb with tags, schema, permissions, etc.
```

---

## 9. Ring-Fenced Deno Runtime -- Sandboxed Tool Execution

This is a critical enterprise security feature. Tool code runs in a **Deno sandbox** with explicit permission boundaries.

### Why Deno?

Deno provides **permission-based security by default**:

| Permission | Controls | Default |
|------------|----------|---------|
| `--allow-net` | Network access | **Denied** |
| `--allow-read` | File system read | **Denied** |
| `--allow-write` | File system write | **Denied** |
| `--allow-env` | Environment variables | **Denied** |
| `--allow-run` | Subprocess execution | **Denied** |
| `--allow-ffi` | Foreign function interface | **Denied** |

Unlike Node.js, Deno **denies everything by default**. A tool must explicitly declare which permissions it needs, and the executor enforces them.

### Execution Flow

```
1. Tool request arrives (via Pub/Sub or HTTP)
      ↓
2. Load tool definition from breadcrumb store
   (with scope inheritance: platform → org → tenant)
      ↓
3. Resolve services and secrets
   (OAuth tokens from Secret Manager, never exposed to LLM)
      ↓
4. Create tool execution context
   ctx.rcrt = { createBreadcrumb, queryKnowledge, ... }
   ctx.services = { google-calendar: { accessToken: "..." } }
      ↓
5. Execute code with timeout + permission enforcement
   (AbortController + Deno permission flags)
      ↓
6. Create observation breadcrumb with result
      ↓
7. Publish tool.completed event
```

### Security Boundaries

- **Network**: Tools can only access the internet if `net: true`
- **Secrets**: Loaded at runtime, passed in context, never stored in breadcrumb content
- **Timeout**: Hard kill after configured timeout (default 10s)
- **Memory**: Limited per tool definition
- **No LLM exposure**: Secrets never appear in LLM context
- **Per-tenant isolation**: Tools resolve service credentials for the specific tenant

### What Tools Can Do

Tools have access to `ctx.rcrt` which provides:
- `createBreadcrumb()` -- Create new breadcrumbs (e.g., save a result)
- `queryKnowledge()` -- Search the knowledge base
- `discoverServices()` -- Find available services
- Delegated agent invocation
- Session spawning for parallel work

---

## 10. Enterprise Security & Multi-Tenancy

### Multi-Tenancy Model

RCRT provides **full tenant isolation from day one**:

```
Platform (scope:platform)
  └── Organisation
       ├── Workspace A (tenant)  -- fully isolated
       └── Workspace B (tenant)  -- fully isolated
```

| Layer | Isolation Mechanism |
|-------|-------------------|
| Database | All queries include `WHERE tenant_id = ?` |
| Pub/Sub | Messages include `tenant_id` in attributes for filtering |
| Secrets | Per-tenant secret naming convention in Secret Manager |
| OAuth | Per-tenant or per-user grants, cascading resolution |
| API | Tenant extracted from authentication, enforced on every request |
| Rate limiting | Per-tenant quotas (breadcrumbs, requests/day) |

### Authentication

| Method | Use Case | Implementation |
|--------|----------|---------------|
| **API Keys** | Tenant identification | SHA-256 hashed, stored in tenant table |
| **Asgardeo** | User authentication | WSO2 Asgardeo (cloud identity) |
| **OAuth 2.0** | Service integration | Per-user or service-account grants |
| **Service Accounts** | Service-to-service | GCP IAM with service accounts |

### OAuth & Service Grant System

RCRT's OAuth system supports enterprise-grade service integration:

```
Service Definition (platform-level)
  → Service Config (org/tenant enables it)
    → Service Grant (user or service-account authorises)
      → Secret Manager (tokens stored securely)
        → Tool Execution (credentials resolved at runtime)
```

**Grant Resolution Cascade**:
1. User-specific grant (most specific)
2. Tenant service-account grant
3. Organisation service-account grant

**Audit Trail**: Every grant operation (initiate, create, revoke, token access, token refresh) creates an `interpret:service-audit` breadcrumb for compliance.

### WSO2 Integration

RCRT integrates with WSO2 for enterprise API management:
- **WSO2 AI Gateway**: Proxies LLM API calls for rate limiting and monitoring
- **WSO2 Micro Integrator**: Optional token exchange proxy
- **Asgardeo**: Cloud identity provider for user authentication

### The Seven Roles (RBAC)

The Manifesto defines a four-level permission hierarchy with seven roles:

```
Platform
└── Organizations (many)
    └── Workspaces/Tenants (many per org)
        └── Users (many per workspace)
```

**Platform Level:**

| Role | Description |
|------|-------------|
| **Platform Admin** | God-mode access to entire system. Can manage all orgs, all users, all resources. 1-3 per deployment. |

**Organisation Level:**

| Role | Description |
|------|-------------|
| **Org Owner** | Full control of one organisation. Can delete org, configure domains, create workspaces, manage all members. |
| **Org Admin** | Manages org members and workspaces. Cannot delete org or transfer ownership. |

**Workspace Level:**

| Role | Description |
|------|-------------|
| **Workspace Owner** | Full control of one workspace. Can delete workspace, manage API keys, all member management. |
| **Workspace Admin** | Manages workspace members. Cannot delete workspace. Has full CRUD on resources. |
| **Member** | Standard user. Full CRUD on breadcrumbs, can use and create tools/agents. |
| **Viewer** | Read-only access. Can only read breadcrumbs they are explicitly tagged on. |

**Key rules**: Permissions flow downward (Platform Admin inherits all), users can have different roles in different workspaces, a user must be an org member before joining any workspace, you cannot grant a role higher than your own.

**Domain-based auto-join**: Organisations can define email domains (e.g., `acme.com`) for automatic membership when users sign up.

### Webhook Security

External services can call RCRT via validated webhooks:

| Validation Method | How It Works |
|-------------------|-------------|
| HMAC-SHA256/SHA1 | Validates request signature using shared secret |
| Bearer Token | Validates authorization header |
| IP Whitelist | Validates source IP (supports CIDR) |
| Meta Challenge | Facebook/WhatsApp verification protocol |

---

## 11. The Event-Driven Architecture

### Core Doctrine

```
Event → Process → Create Breadcrumb → EXIT
```

No polling. No request/response waiting. No synchronous service calls.

### The Pipeline

```
┌──────────┐     ┌──────────────┐     ┌─────────────────┐     ┌────────────────┐
│  User    │────▶│ API Gateway  │────▶│ Context Builder  │────▶│    Packet      │
│ Message  │     │ (breadcrumb) │     │ (L18 assembly)   │     │ Transformer    │
└──────────┘     └──────┬───────┘     └────────┬─────────┘     │ (LLM call)     │
                        │                      │               └───────┬────────┘
                        │  Pub/Sub:            │  Pub/Sub:             │
                        │  breadcrumb.created  │  context.ready        │ Pub/Sub:
                        │                      │                       │ packet.updated
                        │                      │                       │
                        │                      │               ┌───────▼────────┐
                        │                      │               │ Tool Executor  │
                        │                      │               │ (Deno sandbox) │
                        │                      │               └───────┬────────┘
                        │                      │                       │
                        │                      │  Pub/Sub:             │
                        │                      │  tool.completed       │
                        │                      │◀──────────────────────┘
                        │                      │
                        │               (Loop back if observations exist)
```

**Each step is a separate Cloud Run service**. They communicate only via Pub/Sub events and breadcrumb state.

### SSE (Server-Sent Events) for Real-Time UI

The API Gateway maintains long-lived SSE connections to clients:
- Per-session filtering (only events for your session)
- Heartbeat every 15 seconds
- Streaming token-by-token delivery of LLM responses
- Event buffer (50 events) for brief disconnects

---

## 12. Service Topology & GCP Infrastructure

```
┌────────────────────────────────────────────────────────────────────────────┐
│                           RCRT v2 on GCP                                    │
├────────────────────────────────────────────────────────────────────────────┤
│                                                                            │
│  CLIENTS                                                                   │
│  ├── Browser Extension (Chrome)                                            │
│  ├── Android App (Capacitor)                                               │
│  ├── Dashboard (React)                                                     │
│  └── External Channels (WhatsApp, Slack)                                   │
│       │                                                                    │
│       ▼ HTTP/SSE                                                           │
│  ┌─────────────────────┐                                                   │
│  │  Cloud Load Balancer │                                                   │
│  └──────────┬──────────┘                                                   │
│             │                                                              │
│  ┌──────────▼──────────┐                                                   │
│  │    API Gateway       │  Go, Cloud Run                                   │
│  │  - REST API          │  - Auth (Asgardeo, API keys, OAuth)              │
│  │  - SSE Streaming     │  - CRUD breadcrumbs                              │
│  │  - OAuth flows       │  - Webhook handling                              │
│  │  - Webhook receiver  │  - File uploads (GCS)                            │
│  └──────────┬──────────┘                                                   │
│             │ Pub/Sub                                                      │
│  ┌──────────┴──────────────────────────────────────────────┐               │
│  │                    Cloud Pub/Sub                          │               │
│  │  Topics: breadcrumb-created, context-ready,               │               │
│  │          packet-updated, tool-completed                   │               │
│  └────┬──────────────┬──────────────┬──────────────┬───────┘               │
│       │              │              │              │                        │
│  ┌────▼────┐   ┌─────▼─────┐  ┌────▼─────┐  ┌────▼─────┐                  │
│  │Context  │   │  Packet   │  │  Tool    │  │Scheduler │                  │
│  │Builder  │   │Transformer│  │ Executor │  │          │                  │
│  │  (Go)   │   │   (Go)    │  │  (Deno)  │  │  (Go)    │                  │
│  └────┬────┘   └─────┬─────┘  └────┬─────┘  └────┬─────┘                  │
│       │              │              │              │                        │
│  ┌────▼──────────────▼──────────────▼──────────────▼───┐                   │
│  │                    Cloud SQL                          │                   │
│  │            PostgreSQL + pgvector                      │                   │
│  └───────────────────────────────────────────────────────┘                   │
│                                                                            │
│  Supporting Services:                                                       │
│  ┌──────────┐ ┌───────────┐ ┌──────────┐ ┌────────────┐ ┌──────────────┐  │
│  │ Embedder │ │Storyteller│ │  FAISS   │ │  Secret    │ │  Qwen3-4B    │  │
│  │  (Go)    │ │   (Go)    │ │(Cloud Run│ │  Manager   │ │ (Vertex AI)  │  │
│  └──────────┘ └───────────┘ └──────────┘ └────────────┘ └──────────────┘  │
└────────────────────────────────────────────────────────────────────────────┘
```

### Service Responsibilities

| Service | Language | What It Does |
|---------|----------|-------------|
| **API Gateway** | Go | REST API, SSE streaming, auth, OAuth flows, webhooks |
| **Context Builder** | Go | L18 context assembly, multi-dimensional scoring, FAISS search |
| **Packet Transformer** | Go | LLM invocation (streaming), update extraction, tool routing |
| **Tool Executor** | Deno | Sandboxed TypeScript execution, service credential resolution |
| **Embedder** | Go | Qwen3-4B embedding generation via Vertex AI |
| **Storyteller** | Go | Narrative memory generation, L18 tuning, engagement tracking |
| **Scheduler** | Go | Cron/interval/once scheduling, trigger creation, hygiene jobs |
| **FAISS** | Python | Vector similarity search service |

---

## 13. The Storyteller -- Narrative Memory System

The Storyteller generates **narrative memory** for agents -- compressed, contextual stories about interactions that persist across sessions.

### How It Works

```
Agent responds to user
    ↓
Storyteller checks rate limit (cooldown per agent)
    ↓
Fetches: previous story + recent conversation exchanges
    ↓
LLM generates new story (compressed narrative)
    ↓
Every 10th update: includes L18 performance analysis
    → Recommends weight adjustments
    → Stored as context_config_override in story breadcrumb
    ↓
Story breadcrumb created/updated
    ↓
Next context assembly uses story as input to L18
```

### Dual Story System (PA Coordinator)

The PA Coordinator has a specialised dual-story system:

| Story Type | Scope | Retention | Content |
|------------|-------|-----------|---------|
| **Core Story** | Long-term | Permanent | Personality, values, learned preferences |
| **Working Memory** | Short-term | 24 hours | Current priorities, active tasks, recent observations |

### Soul System

Agents have a "soul" -- personality, values, tone, and evolved traits -- bootstrapped in story breadcrumbs and evolved through interactions:

```json
{
  "soul": {
    "personality": "Professional yet warm, proactive without being pushy",
    "values": ["user autonomy", "transparency", "efficiency"],
    "tone": "Conversational with appropriate formality",
    "evolved_traits": ["learned user prefers morning briefings"]
  }
}
```

### Engagement Tracking

The Storyteller tracks user engagement with proactive notifications (dismissed vs. engaged, by source type and urgency level), generating insights that inform future agent behaviour.

---

## 14. The Busy Bees -- Background Automation

Busy Bees are **event-driven background tasks** that process breadcrumb events asynchronously.

### How Bees Work

```
Breadcrumb Event (created, updated, deleted)
    ↓
Bee Engine checks all registered bee configs
    ↓
For each matching bee:
  ├── Check filter_tags match
  ├── Check exclude_tags don't match
  ├── Check rate limits
  └── Execute configured tool with event data
```

### Built-in Bees

| Bee | Purpose | Trigger |
|-----|---------|---------|
| **channel-adapter** | Normalise external messages (WhatsApp → standard format) | `interpret:external-event` |
| **channel-dispatch** | Send agent responses back to external channels | Agent response with `channel:*` tag |
| **routing-classifier** | Validate correct agent handled request | Agent response |
| **promise-classifier** | Detect unfulfilled promises in responses | Agent response |
| **loop-detector** | Circuit breaker (200 events/min threshold) | Any event |
| **hygiene-worker** | Cleanup stale breadcrumbs, expired TTLs | Scheduled |
| **storyteller** | Generate narrative memory | Agent response |

### Creating Custom Bees

**No code changes needed.** Create a bee-config breadcrumb:

```json
{
  "tags": ["interpret:bee-config", "bee:my-custom-bee"],
  "content": {
    "bee_id": "my-custom-bee",
    "description": "Does something useful",
    "trigger": {
      "event_types": ["breadcrumb.created"],
      "filter_tags": ["interpret:observation"],
      "exclude_tags": ["processed-by:my-custom-bee"]
    },
    "execution": {
      "mode": "async",
      "tool": "my-processing-tool",
      "timeout_ms": 30000
    },
    "rate_limit": { "max_per_minute": 10 }
  }
}
```

---

## 15. Channel System -- Channel-Agnostic Communication

### Architecture: Adapter → Process → Dispatch

The key insight: **Agents never know which channel a message came from.** All channel-specific logic is handled by adapter and dispatch bees.

```
WhatsApp Message → Webhook → channel-adapter bee → Standard breadcrumb
                                                         ↓
                                                    Normal RCRT pipeline
                                                    (Context Builder → LLM)
                                                         ↓
                                                    Agent response
                                                         ↓
                                              channel-dispatch bee → WhatsApp API
```

### Supported Channels

| Channel | Status | Message Types |
|---------|--------|--------------|
| **Browser Extension** | Active | Text, voice, file uploads |
| **Android App** | Active | Same as browser |
| **WhatsApp** | Active | Text, image, document, audio, video, location, interactive |
| **Slack** | Planned | -- |
| **Email** | Planned | -- |

### Channel Identity

The `channel-identity` tool maps external identities to RCRT users:
- WhatsApp phone number → RCRT user ID
- Slack user ID → RCRT user ID

This enables cross-channel continuity (goals set via WhatsApp visible in browser).

---

## 16. Output Modality -- Dynamic Response Formatting

Agents can format responses differently based on the output channel without any code changes.

### How It Works

```
1. Client adds output:{modality} tag to message (e.g., output:voice)
2. Context Builder propagates tag to context breadcrumb
3. Packet Transformer loads matching interpret:output-format breadcrumb
4. Format instructions injected into LLM system prompt
5. LLM generates response in appropriate format
```

### Existing Formats

| Modality | Tag | Formatting Rules |
|----------|-----|-----------------|
| **Voice** | `output:voice` | Plain text, no markdown, short sentences, spelled-out numbers |
| **Markdown** | `output:markdown` | Headers, lists, bold, code blocks |

### Adding New Formats

Create a bootstrap breadcrumb -- no code changes:

```json
{
  "tags": ["interpret:output-format", "output:whatsapp"],
  "content": {
    "modality": "whatsapp",
    "instructions": "Keep messages under 4096 chars. Use *bold* and _italic_..."
  }
}
```

---

## 17. Loop.IQ -- Dialectic Reasoning Framework

Loop.IQ is a separate product built on RCRT infrastructure that provides **structured dialectic reasoning** for enterprise decision-making.

### The 9-Level Dialectic Hierarchy

| Level | Name | Purpose | Metric Gate |
|-------|------|---------|-------------|
| L0 | Foundations of Truth | Verify factual claims | Accuracy >= 0.90 |
| L1 | Shared Vernacular | Bind domain terms to definitions | Alignment >= 0.90 |
| L2 | Context Frame | Lock problem scope and constraints | Completeness >= 0.80 |
| L3 | Independent Reasoning | Build reasoning chains in isolation | Deterministic |
| L4 | Dialectic Exchange | Challenge reasoning, drive convergence | Delta-D must converge |
| L5 | Emergence | Detect novel insights neither chain saw | Revelation Score >= 0.75 |
| L6 | Validation | Stress-test insights | Validation Score >= 0.90 |
| L7 | Synthesis | Produce validated insight + proof bundle | Confidence Index |
| L8 | Reflection | Capture learning, update org memory | Benchmark lift |

### Agent Architecture (33 Agents)

| Series | Count | Purpose |
|--------|-------|---------|
| **A-Series** (Reasoning) | 11 | Core dialectic hierarchy (A1-A11) |
| **W-Series** (SaaS) | 9 | Workflow, RBAC, billing, library |
| **P-Series** (Protocol) | 5 | Immutable audit, replay, ledger |
| **G-Series** (Governance) | 4 | HITL, risk, compliance, redaction |
| **U-Series** (UX) | 4 | Explainability, tutoring, scenarios |

### Chain of Custody

Every insight produced by Loop.IQ has a **provable chain of custody**:

```
A1-A8 generate ValidatedInsight
  → A9 creates ProofBundle
    → P1 normalises it (hash-stable)
      → P2 verifies deterministic replay (bit-for-bit)
        → P3 writes immutable ledger entry
          → G1-G4 enforce risk, compliance, redaction
            → A11/W7 deliver exports
```

**Design rules**: Every insight is provable. Every step is recorded and immutable. Deterministic replay means zero grey area. Regulators can replay evidence without raw data.

---

## 18. Bootstrap System -- Zero-Code Deployment

Bootstrap is how RCRT goes from empty database to fully configured system.

### What Gets Bootstrapped

| Type | Tag | Examples |
|------|-----|---------|
| **Agents** | `interpret:promptable` | Chat agent, PA Monitor, App Builder |
| **Tools** | `interpret:executable` | Weather fetch, Gmail send, CRUD tools |
| **Services** | `interpret:service-def` | Google Workspace, Jira, Slack |
| **Knowledge** | `interpret:knowledge` | System docs, tag reference, architecture |
| **Bee Configs** | `interpret:bee-config` | Channel adapter, loop detector |
| **Templates** | `interpret:template` | Tool scaffolding, agent scaffolding |
| **Output Formats** | `interpret:output-format` | Voice format, markdown format |
| **Schedules** | `interpret:executable` + `continuous` | Morning briefing, email digest |

### Bootstrap Process

```
1. JSON files in bootstrap/ directory (platform/, marketplace/, tenant/)
2. Each file is a complete breadcrumb (title, tags, content)
3. bootstrap.sh uploads each file via API Gateway bootstrap endpoint
4. System validates tags and creates breadcrumbs
5. Platform is immediately operational
```

### The Power of Bootstrap

Because everything is data (breadcrumbs), adding new capabilities is:
- Write a JSON file
- Upload it

No code changes. No redeployment. No service restart.

---

## 19. Scope Inheritance -- Platform, Org, Tenant

RCRT uses a three-level scope inheritance model that mirrors enterprise organisational structure.

### The Hierarchy

```
Platform (scope:platform)    ← Shared across ALL organisations
    ↓ inherit/override
Organisation (scope:org)     ← Shared across all workspaces in org
    ↓ inherit/override
Tenant/Workspace (scope:tenant) ← Specific to one workspace
```

### What This Means in Practice

| Resource | Platform | Org | Tenant |
|----------|----------|-----|--------|
| **Agents** | Default agents available to all | Org-customised agents | Workspace-specific agents |
| **Tools** | Core tools (weather, web search) | Org-specific tools | Workspace-specific tools |
| **Knowledge** | System documentation | Org policies, procedures | Workspace-specific knowledge |
| **Services** | Default OAuth configs | Org OAuth credentials | Workspace-specific configs |
| **Context Config** | Default L18 weights | Org-tuned weights | Story-tuned weights |

### Override Resolution

When looking for an agent, tool, or config:
1. Check tenant level first (most specific)
2. If override exists at org level, merge it
3. Fall back to platform level (most general)

**Example**: Platform defines a `chat` agent with default config. An org creates an override that changes the system prompt. A tenant's storyteller tunes the L18 weights. The final agent used by that tenant combines all three levels.

---

## 20. The Goal & Knowledge System

### Multi-Scope Goals

Goals in RCRT can exist at multiple scopes:

| Scope | Tag | Owner | Example |
|-------|-----|-------|---------|
| User | `goal-scope:user` | Individual user | "Prepare for my presentation" |
| Agent | `goal-scope:agent` | AI agent | "Improve email response quality" |
| Workspace | `goal-scope:workspace` | Team/workspace | "Reduce customer response time" |
| Organisation | `goal-scope:org` | Organisation | "Improve NPS by 20%" |

Goals support:
- **Hierarchy**: Parent-child goals via `goal-parent:{id}` tags
- **Types**: Project, habit, deadline, milestone, OKR, metric
- **Priorities**: High, medium, low
- **Status lifecycle**: Active → Completed | Paused | Archived

### Unified Knowledge System

Knowledge in RCRT is structured with types:

| Type | Tag | Content |
|------|-----|---------|
| **Reference** | `knowledge-type:reference` | Facts, documentation, architecture specs |
| **Procedural** | `knowledge-type:procedural` | How-to guides, step-by-step instructions |

Knowledge can be:
- **For all agents**: No `for-agent:` tag (globally accessible)
- **Agent-specific**: Tagged with `for-agent:{id}` (only that agent sees it)
- **User-specific**: Tagged with `for-user:{id}` (personalised knowledge)

Knowledge is discovered via **semantic search** (FAISS + embeddings) and included in context via the L18 semantic dimension.

---

## 21. Glossary

| Term | Definition |
|------|-----------|
| **RCRT** | Right Context Right Time -- the name and core philosophy |
| **Breadcrumb** | Universal data container -- everything is a breadcrumb |
| **Tag** | Metadata string attached to breadcrumbs for routing, classification, and state |
| **L18** | Orthogonal array context selection system (our core IP) |
| **Context Packet** | Structured JSON sent to LLM with conversation, capabilities, and context |
| **Packet Transformer** | Service that calls LLMs and extracts structured updates |
| **Context Builder** | Service that assembles context packets using L18 |
| **Tool Executor** | Deno-based sandboxed service for running tool code |
| **Storyteller** | Service that generates narrative memory for agents |
| **Busy Bee** | Background automation task triggered by breadcrumb events |
| **Bootstrap** | Process of loading initial system configuration from JSON files |
| **Scope** | Visibility level: platform (all), org (organisation), tenant (workspace) |
| **FAISS** | Vector similarity search engine used for semantic retrieval |
| **Qwen3-4B** | Embedding model (2560 dimensions) for semantic search |
| **SSE** | Server-Sent Events -- real-time streaming from server to client |
| **Pub/Sub** | Google Cloud Pub/Sub -- asynchronous message bus |
| **Cloud Run** | Google Cloud serverless container platform |
| **Asgardeo** | WSO2 cloud identity provider for user authentication |
| **OpenRouter** | LLM API aggregator (routes to Claude, GPT, etc.) |
| **Streak** | Number of consecutive turns an item has been selected in L18 context |
| **Token Budget** | Maximum tokens allocated for a context component |
| **Soul** | An agent's personality, values, and tone (stored in story breadcrumb) |
| **Loop.IQ** | Dialectic reasoning product built on RCRT infrastructure |
| **Proof Bundle** | Immutable, hash-verified audit artifact from Loop.IQ |
| **HITL** | Human-in-the-loop -- required human approval before action |

---

## 22. Architecture Diagrams

### Request Lifecycle

```
User types "What's the weather in Auckland?"
    │
    ▼
[API Gateway] Creates breadcrumb:
    title: "User message"
    tags: [llm-section:conversation, session:abc, user:xyz]
    content: {message: "What's the weather in Auckland?"}
    │
    ▼ Pub/Sub: breadcrumb-created
    │
[Context Builder] Receives event, finds agent "chat" should handle it
    → Fetches conversation (session-scoped)
    → Fetches goals (user-scoped)
    → Fetches tasks (user-scoped)
    → Runs FAISS search (org-scoped, finds trip-planning goal from last week)
    → Scores all items across 7 L18 factors
    → Selects balanced context within token budget
    → Assembles context packet
    │
    ▼ Pub/Sub: context-ready
    │
[Packet Transformer] Receives context packet
    → Builds LLM request (system prompt + tools + conversation + context)
    → Calls OpenRouter (or WSO2 AI Gateway) with streaming
    → LLM returns tool call: weather-fetch({location: "Auckland"})
    → Extracts update, publishes
    │
    ▼ Pub/Sub: packet-updated
    │
[Tool Executor] Receives tool request
    → Loads weather-fetch tool definition (breadcrumb)
    → Resolves WEATHER_API_KEY from Secret Manager
    → Executes TypeScript in Deno sandbox (net: true)
    → Gets result: {temp: 22, condition: "sunny"}
    → Creates observation breadcrumb
    │
    ▼ Pub/Sub: tool-completed
    │
[Context Builder] Observation arrives, re-assembles context with observation
    │
    ▼ Pub/Sub: context-ready
    │
[Packet Transformer] LLM sees observation, generates final response
    → "It's currently 22°C and sunny in Auckland!"
    → Creates response breadcrumb, streams via SSE to user
    │
    ▼ Pub/Sub: breadcrumb-created
    │
[Storyteller] Checks if story update needed (rate limit)
    → If yes: generates narrative memory update
[Busy Bees] Check if any bees match (engagement tracking, etc.)
```

### Scope Inheritance Diagram

```
┌─────────────────────────────────────────────────────────┐
│                    PLATFORM (scope:platform)              │
│  Core agents, tools, knowledge, templates                │
│  Available to ALL organisations                          │
│  Tenant ID: 00000000-0000-0000-0000-000000000000        │
├─────────────────────────────────────────────────────────┤
│  ┌───────────────────────────────────────────────────┐  │
│  │              ORG "Acme Corp" (scope:org)            │  │
│  │  Org-specific agents, tools, OAuth credentials     │  │
│  │  Shared across all workspaces in this org          │  │
│  ├───────────────────────────────────────────────────┤  │
│  │  ┌─────────────────┐  ┌─────────────────┐        │  │
│  │  │ Workspace A      │  │ Workspace B      │        │  │
│  │  │ (scope:tenant)   │  │ (scope:tenant)   │        │  │
│  │  │                  │  │                  │        │  │
│  │  │ Custom tools     │  │ Different tools  │        │  │
│  │  │ Story-tuned L18  │  │ Story-tuned L18  │        │  │
│  │  │ User goals       │  │ User goals       │        │  │
│  │  │ FULLY ISOLATED   │  │ FULLY ISOLATED   │        │  │
│  │  └─────────────────┘  └─────────────────┘        │  │
│  └───────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────┘
```

---

## 23. Key Codebase Paths

| Path | What It Contains |
|------|-----------------|
| `cmd/api-gateway/` | API Gateway service (REST, SSE, OAuth, webhooks) |
| `cmd/context-builder/` | Context Builder service (L18 assembly) |
| `cmd/packet-transformer/` | Packet Transformer service (LLM invocation) |
| `cmd/embedder/` | Embedding generation service |
| `cmd/scheduler/` | Scheduler service (cron, interval, once) |
| `internal/context/builder.go` | **Core L18 implementation** (multi-dimensional scoring, selection) |
| `internal/packet/transformer.go` | LLM request construction, streaming, update extraction |
| `internal/breadcrumb/store.go` | Database operations, multi-tenant queries |
| `internal/event/publisher.go` | Pub/Sub event publishing |
| `internal/storyteller/` | Narrative memory generation, L18 tuning |
| `internal/services/oauth.go` | OAuth flow, token management |
| `internal/services/service.go` | Service definition resolution |
| `internal/webhook/validator.go` | Webhook security validation |
| `pkg/rcrt/types.go` | **All shared types** (Breadcrumb, Agent, Tool, etc.) |
| `pkg/rcrt/tags.go` | **All tag constants and helpers** |
| `bootstrap/` | Bootstrap JSON files for system setup (platform/, marketplace/, tenant/) |
| `loop-bootstrap/` | Loop.IQ specific bootstrap files |
| `docs/SPECIFICATION.md` | **Full technical specification** |
| `docs/L18_CONTEXT_SYSTEM.md` | **L18 system documentation** |
| `docs/L18_TUNING_GUIDE.md` | **L18 tuning guide** |
| `dashboard/` | React admin dashboard |
| `extension/` | Browser extension + Android app |
| `deploy/` | Terraform, Cloud Build configs |

---

## 24. BA-Relevant Entry Points

### For Requirements Gathering

Given your BFSI and enterprise experience, here are the most relevant areas:

1. **Service Integration Requirements** -- Understanding `internal/services/` is essential for mapping enterprise service integration needs. The OAuth flow, grant cascade, and audit logging match patterns you'll recognise from Barclays/banking projects.

2. **Multi-Tenancy Requirements** -- The scope inheritance model (Platform → Org → Tenant) maps to how large enterprises organise. Every feature needs tenant isolation analysis.

3. **Context & L18 Tuning** -- When defining new agent types, you'll need to specify L18 dimension weights. Understanding the tuning guide helps you write better acceptance criteria for agent behaviour.

4. **Bootstrap Specifications** -- New features often start as bootstrap JSON files. Understanding the bootstrap format lets you specify new agents, tools, and knowledge in a structured way.

5. **Channel Requirements** -- Adding new channels (email, SMS) follows the adapter/dispatch pattern. Requirements should specify message type mappings and identity resolution.

### For User Story Writing

The "Everything is a Breadcrumb" principle simplifies user stories:

- **"As an admin, I want to create a new tool"** = Creating a breadcrumb with `interpret:executable` tag
- **"As a user, I want the agent to remember my goals"** = L18 goal dimension weight tuning
- **"As an org admin, I want to connect Google Workspace"** = OAuth service config breadcrumb
- **"As a user, I want voice responses"** = Output modality tag `output:voice`

### For Data Governance

The audit trail system creates breadcrumbs for every significant operation:
- Service grants: `interpret:service-audit` with `audit-action:*` tags
- Context traces: `interpret:context-trace` with full L18 selection diagnostics
- Engagement tracking: `interpret:activity-engagement` breadcrumbs

These map well to regulatory reporting requirements you've handled at Barclays and EXL.

---

**End of Onboarding Data Pack**

*For questions or deep dives into any section, the codebase is the source of truth. Start with `docs/SPECIFICATION.md` for the technical spec, `docs/L18_CONTEXT_SYSTEM.md` for the context innovation, and `pkg/rcrt/tags.go` for the complete tag taxonomy.*
