# The RCRT Manifesto
## Doctrine of Right Context Right Time

**Version:** 2.1  
**Date:** January 9, 2026  
**Status:** Living Document

---

## Preamble

This is not a technical specification. This is a philosophy.

RCRT is built on the belief that **simple, well-made primitives enable complex emergent functionality**. We reject the complexity of modern software architecture in favor of a few core principles that, when rigorously applied, create a system that is:

- **Simple** to understand
- **Powerful** to use  
- **Scalable** by design
- **Observable** by default
- **Resilient** to failure
- **Extensible** without limits

This manifesto codifies the "RCRT way" — the principles, patterns, and philosophy that guide every decision in the system.

### What Changed in v2

Version 2.0 represents an architectural evolution while preserving the core philosophy:

| v1 | v2 | Why |
|----|----|----|
| `schema_name` field | `interpret:*` tags | Composable interpretation without hardcoded checks |
| `context` field | `content` field | Cleaner naming, no confusion with "context building" |
| Supabase | Cloud SQL + pgvector | GCP native, multi-tenant isolation |
| NATS/Redis | Cloud Pub/Sub | Managed, scalable, durable |
| TypeScript/Rust | Go services | Team familiarity, native GCP SDKs |
| Single tenant | Multi-tenant native | Enterprise-ready from day one |

**The philosophy is unchanged. The implementation evolved.**

### What's New in v2.1

Version 2.1 formalizes advanced patterns that emerged from production use:

| Pattern | Description |
|---------|-------------|
| Coordinator + Specialist | Hierarchical agent architecture for complex orchestration |
| Proactive System | Scheduler-triggered agents that initiate without user input |
| Busy Bee Services | Lightweight async workers using small models for background tasks |
| Dual Story System | Separate Core Story and Working Memory for coordinators |
| Sensitive Domains | Explicit approval flows for high-risk actions |

**See Part X: Advanced Patterns for details.**

---

## Part I: The Foundation

### The Three Primitives

**RCRT is built on exactly three primitives — nothing more, nothing less:**

#### 1. Breadcrumbs — Universal Data

```go
type Breadcrumb struct {
    ID        uuid.UUID      `json:"id"`
    TenantID  uuid.UUID      `json:"tenant_id"`
    Title     string         `json:"title"`
    Content   map[string]any `json:"content"`      // Flexible JSON
    Tags      []string       `json:"tags"`         // Universal primitive
    CreatedBy Actor          `json:"created_by"`   // First-class primitive
    Version   int            `json:"version"`      // Optimistic locking
    Embedding []float32      `json:"embedding"`    // 384-dim for semantic search
    CreatedAt time.Time      `json:"created_at"`
    TTL       *time.Time     `json:"ttl"`          // Auto-expiry
    DeletedAt *time.Time     `json:"deleted_at"`   // Soft delete
}

type Actor struct {
    Type string `json:"type"` // user, agent, tool, system
    ID   string `json:"id"`
}
```

**Properties:**
- Immutable history (versioned)
- Searchable (tags + vector)
- Observable (events on change)
- Expirable (TTL)
- Self-describing (interpretation tags)
- Attributable (created_by)
- Tenant-isolated (tenant_id)

#### 2. Events — Universal Communication

```json
{
  "type": "breadcrumb.created",
  "breadcrumb_id": "uuid",
  "tags": ["interpret:executable", "tool:calculator"],
  "tenant_id": "uuid",
  "timestamp": "2025-12-19T10:00:00Z"
}
```

**Delivery:**
- SSE (API Gateway → clients)
- Cloud Pub/Sub (service → service)
- Tenant-scoped filtering
- Fire-and-forget pattern

#### 3. Tags — Universal Routing + Interpretation + State + Custody

Tags are THE primitive that powers everything:

```
interpret:executable    → Interpretation (how to process)
interpret:knowledge     → Knowledge primitive (unified)
consumer:life-coordinator → Routing (who receives)
session:abc123          → Session scope
approved                → Lifecycle state
service:storyteller     → Service identity
```

**ONE primitive powers:**
- Interpretation (what IS this breadcrumb)
- Event subscription matching
- Context assembly and placement
- Semantic search seeds
- Permissions & filtering
- Chain of custody
- Session management
- Multi-tenant scoping

---

## Part II: The Tag Taxonomy

### The Evolution: From schema_name to Tags

In v1, breadcrumbs had a `schema_name` field that determined interpretation:

```json
// v1 - Hardcoded schema name
{"schema_name": "tool", "context": {...}}
```

In v2, interpretation is driven by **composable tags**:

```json
// v2 - Composable tags
{
  "tags": ["interpret:executable", "llm-section:capabilities", "tool:calculator"],
  "content": {...}
}
```

**Why the change?**
- No hardcoded schema checks in code
- Multiple interpretations per breadcrumb (tool + UI)
- Extensible without code changes
- Query by interpretation tag

### Tag Categories

#### Interpretation Tags (`interpret:*`)

How the system processes a breadcrumb:

| Tag | Purpose | Example |
|-----|---------|---------|
| `interpret:executable` | Execute as code (tool) | Weather fetch tool |
| `interpret:promptable` | Send to LLM (agent) | Life coordinator agent |
| `interpret:renderable` | Render as UI | Weather card UI |
| `interpret:observation` | Tool result data | API response |
| `interpret:story` | Agent narrative memory | Agent's evolving context |
| `interpret:service-def` | External service definition | OpenWeatherMap API |
| `interpret:service-cred` | Service credentials | API key reference |

**Example: A tool with UI**
```json
{
  "tags": [
    "interpret:executable",      // Can be executed
    "interpret:renderable",      // Has UI definition
    "llm-section:capabilities",  // Show to LLM
    "tool:weather-fetch"         // Routing
  ]
}
```

#### Context Assembly Tags (`llm-section:*`)

Where content appears in LLM context:

| Tag | Placement | Use Case |
|-----|-----------|----------|
| `llm-section:capabilities` | Function calling tools | Tools and agents |
| `interpret:knowledge` | Static/dynamic context | Reference & procedural knowledge |
| `llm-section:conversation` | Conversation turns | Chat messages |

**The context-builder reads these tags to assemble LLM prompts.**

> **Note (Jan 2026)**: `llm-section:knowledge` replaced by `interpret:knowledge` with `knowledge-type:*` subtypes.

#### Routing Tags (Prefixed)

Who receives or processes:

| Tag Pattern | Purpose | Example |
|-------------|---------|---------|
| `consumer:{agent-id}` | Context packet recipient | `consumer:life-coordinator` |
| `tool:{name}` | Tool identity | `tool:weather-fetch` |
| `agent:{name}` | Agent identity | `agent:life-coordinator` |
| `assigned-to:{agent-id}` | Task delegation | `assigned-to:ui-generator` |
| `return-to:{agent-id}` | Response routing | `return-to:life-coordinator` |
| `request:{id}` | Request correlation | `request:req-123` |
| `tool_call_id:{id}` | Tool call correlation | `tool_call_id:call-456` |

#### Session Tags

Session and tenant scoping:

| Tag Pattern | Purpose | Example |
|-------------|---------|---------|
| `session:{id}` | Session grouping | `session:abc123` |
| `session-owner:{agent-id}` | Human agent ownership | `session-owner:human-abc` |
| `tenant:{id}` | Multi-tenant isolation | `tenant:tenant-123` |

#### Scope Tags

Visibility level:

| Tag | Purpose | Example |
|-----|---------|---------|
| `scope:org` | Organization-wide (shared) | System tools |
| `scope:tenant` | Tenant-specific | Custom tools |

#### Lifecycle Tags

State and visibility:

| Tag | Purpose | Example |
|-----|---------|---------|
| `approved` | Validated for use | Production tool |
| `validated` | Schema valid | After validation |
| `bootstrap` | Core system breadcrumb | System agents |
| `continuous` | Background process | Watcher tools |
| `llm-hidden` | Don't show to LLM | Internal tools |
| `internal` | System internal | Debug data |

#### Service Tags

Service configuration:

| Tag Pattern | Purpose | Example |
|-------------|---------|---------|
| `service:{name}` | Service identity | `service:storyteller` |
| `service:config` | Configuration breadcrumb | System settings |
| `uses-service:{name}` | Service dependency | `uses-service:openrouter` |

#### Proactive & Coordination Tags

Scheduler-initiated and multi-agent coordination:

| Tag Pattern | Purpose | Example |
|-------------|---------|---------|
| `source:scheduler` | Proactive trigger origin | Scheduled job initiated |
| `interpret:coordinator-curiosity` | Proactive discovery trigger | PA checks for interesting data |
| `interpret:coordinator-review` | Pending task review trigger | PA reviews observations |
| `interpret:coordinator-briefing` | User briefing trigger | PA prepares daily summary |
| `reports-to:{agent}` | Specialist reports to coordinator | `reports-to:pa-coordinator` |
| `deferred-to:{agent}` | Task deferred to agent | `deferred-to:pa-coordinator` |
| `suggested-agent:{agent}` | Intent-based routing suggestion | `suggested-agent:calendar` |

#### Busy Bee Tags

Background service configuration:

| Tag Pattern | Purpose | Example |
|-------------|---------|---------|
| `interpret:bee-config` | Busy Bee configuration | Service config breadcrumb |
| `bee:{name}` | Specific bee identity | `bee:intent-enricher` |

### Tag Helper Functions

```go
// Create routing tags
rcrt.ConsumerTag("life-coordinator")  // "consumer:life-coordinator"
rcrt.ToolTag("weather-fetch")         // "tool:weather-fetch"
rcrt.AgentTag("life-coordinator")     // "agent:life-coordinator"
rcrt.SessionTag("abc123")             // "session:abc123"
rcrt.ServiceTag("storyteller")        // "service:storyteller"

// Query tags
rcrt.HasTag(tags, "approved")         // Check if tag exists
rcrt.HasTagPrefix(tags, "session:")   // Check prefix
rcrt.GetTagValue(tags, "session:")    // Extract value after prefix
rcrt.GetUsesServices(tags)            // Get all uses-service:* values
```

---

## Part III: Core Doctrines

### Doctrine 1: Everything is a Breadcrumb

**Not just user data — EVERYTHING.**

Settings, sessions, configurations, UI state, agent definitions, tool definitions, service configs, error logs, system stats — all breadcrumbs.

**Why:**
- Single API: CRUD operations work for everything
- Uniform History: All changes tracked the same way
- ACL Everywhere: Fine-grained permissions on all data
- Search All: Vector search works across all types
- No Special Cases: No hidden state or side channels
- Observable: Every change visible in event stream

**Examples in v2:**

```json
// Agent definition? Breadcrumb with interpret:promptable
{
  "tags": ["interpret:promptable", "agent:life-coordinator", "approved"],
  "content": {"agent_id": "life-coordinator", "system_prompt": "..."}
}

// Tool definition? Breadcrumb with interpret:executable
{
  "tags": ["interpret:executable", "tool:calculator", "approved"],
  "content": {"name": "calculator", "code": {...}}
}

// Service config? Breadcrumb with service:config
{
  "tags": ["service:config", "service:storyteller"],
  "content": {"enabled": true, "llm": {"model": "gemini-2.0-flash"}}
}

// UI definition? Breadcrumb with interpret:renderable
{
  "tags": ["interpret:renderable", "tool:weather-fetch"],
  "content": {"ui": {...}}
}
```

**The test:** If you're tempted to use environment variables, local storage, or in-memory state — ask: "Why not a breadcrumb?"

---

### Doctrine 2: Events Drive Everything

**No polling. No waiting. No request/response.**

Every interaction is event-driven choreography (not orchestration).

**Pattern:**
```
Component receives event → Processes → Creates breadcrumb → EXIT
                                     ↓
                            Pub/Sub publishes event
                                     ↓
                         Other components react independently
```

**Benefits:**
- Real-time: Sub-50ms event delivery
- Decoupled: Services don't call each other directly
- Scalable: Add subscribers without changing publishers
- Resilient: Durable streams survive restarts
- Observable: All communication visible

**Anti-Pattern:**
```go
// WRONG
result, err := otherService.DoSomething(ctx)

// CORRECT
err := store.Create(ctx, breadcrumb)  // Other service reacts to event
```

---

### Doctrine 3: Fire-and-Forget Always

**This is THE foundation of RCRT's architecture.**

Every service invocation follows this exact pattern:

```
Event arrives → Process → Create breadcrumb → EXIT
```

**NEVER:**
- Wait for responses
- Poll for changes
- Hold state in memory
- Run continuous loops

**Examples from v2 codebase:**

```go
// context-builder (builder.go)
func (b *Builder) HandleTrigger(ctx context.Context, event *Event) error {
    packet, err := b.BuildPacket(ctx, event)
    if err != nil {
        return err
    }
    return b.publisher.PublishContext(ctx, packet)
    // EXIT! No waiting for agent response
}
```

```go
// storyteller (storyteller.go)
func (s *Service) HandleAgentResponse(ctx context.Context, bc *Breadcrumb) error {
    if !s.shouldGenerate(bc) {
        return nil
    }
    return s.createLLMRequest(ctx, bc)
    // EXIT! Don't wait for LLM response
}
```

**Benefits:**
- Stateless — Service has no memory between invocations
- Horizontal scalability — Run 100 instances, events distribute
- No hanging connections — Quick invocations, fast response
- Resilient to failures — One invocation fails, others unaffected
- Observable — Every step visible in breadcrumb trail

**This is non-negotiable.** Violating fire-and-forget breaks scalability, resilience, and observability.

---

### Doctrine 4: Tags are Universal

**ONE primitive handles interpretation, routing, context assembly, state management, and provenance.**

**The v2 tag taxonomy:**

```json
{
  "tags": [
    "interpret:executable",           // Interpretation
    "llm-section:capabilities",       // Context placement
    "tool:calculator",                // Routing
    "approved",                       // Lifecycle state
    "session:session-123",            // Session scope
    "uses-service:openrouter",        // Dependencies
    "created-by:agent:tool-creator"   // Custody
  ]
}
```

**Query complete lineage with tags alone:**
```bash
GET /v1/breadcrumbs?tags=session:123
GET /v1/breadcrumbs?tags=interpret:executable
GET /v1/breadcrumbs?tags=return-to:life-coordinator
GET /v1/breadcrumbs?tags=service:config
```

---

### Doctrine 5: Context-Builder is Intelligence

**Agents without context-builder = broken.**

The `context-builder` service is THE reason agents can reason intelligently.

**WITHOUT context-builder:**
```
user.message created
  ↓
Agent tries to process directly
  ↓
Agent has no data → FAILS
```

**WITH context-builder:**
```
user.message created
  ↓
context-builder reads agent definition:
  - Loads llm-section:capabilities → tools, agents
  - Loads interpret:knowledge → reference & procedural knowledge
  - Loads llm-section:conversation → chat turns
  - Loads interpret:story → agent memory + soul (dynamic identity)
  ↓
Creates context packet with:
  - static_context → Goes to LLM system prompt (stable)
  - dynamic_context → Goes to LLM user message (per-turn)
  - capabilities → Function calling schemas
  ↓
Agent receives properly assembled context → Makes intelligent decisions
```

**v2 Enhancement: Storyteller Integration**

```go
func (b *Builder) BuildPacket(ctx context.Context, event *Event) (*Packet, error) {
    // Load agent story FIRST (highest priority in static context)
    story := b.loadAgentStory(ctx, agentID)
    
    // Then load capabilities, knowledge, conversation...
    packet.Input.StaticContext = story + capabilities + knowledge
    packet.Input.Conversation = turns
    
    return packet, nil
}
```

**This is not optional** — context-builder IS the intelligence layer.

---

### Doctrine 6: Agents Orchestrate, Tools Execute

**Clear separation. No mixing.**

#### Agents = Context + Reasoning

**Requirements:**
- MUST use context-builder
- MUST have `interpret:promptable` tag
- MUST orchestrate via tool requests
- MUST use fire-and-forget

**v2 Agent Definition:**
```json
{
  "title": "Life Coordinator",
  "tags": [
    "interpret:promptable",
    "agent:life-coordinator",
    "llm-section:capabilities",
    "approved"
  ],
  "content": {
    "agent_id": "life-coordinator",
    "system_prompt": "You are a helpful assistant...",
    "engine_config": {
      "type": "llm",
      "tool": "openrouter"
    },
    "capabilities": {
      "tools": ["weather-fetch", "calendar-read"],
      "agents": ["ui-generator", "tool-creator"]
    }
  }
}
```

#### Tools = Data + Code

**Requirements:**
- MUST have `interpret:executable` tag
- Execute function
- Return `interpret:observation` result
- Fire-and-forget

**v2 Tool Definition:**
```json
{
  "title": "weather-fetch",
  "tags": [
    "interpret:executable",
    "llm-section:capabilities",
    "tool:weather-fetch",
    "uses-service:openweathermap",
    "approved"
  ],
  "content": {
    "name": "weather-fetch",
    "description": "Fetch current weather for a location",
    "input_schema": {...},
    "output_schema": {...},
    "code": {
      "language": "typescript",
      "source": "async function execute(input, ctx) {...}"
    }
  }
}
```

**The test:** If it bypasses context-builder, it's NOT a proper agent.

---

### Doctrine 7: Stateless Services

**State lives in breadcrumbs (database), not memory.**

Every service can restart at any time without losing state.

**v2 Service Architecture:**

```go
// Each service is stateless
type ContextBuilder struct {
    store     breadcrumb.Store  // Database access
    publisher event.Publisher   // Event publishing
    config    Config            // Loaded from breadcrumbs!
}

// No instance state between invocations
func (b *ContextBuilder) HandleEvent(ctx context.Context, event Event) error {
    // Load config from breadcrumb (can change at runtime)
    config := LoadConfig(ctx, b.store)
    
    // Process event
    packet := b.BuildPacket(ctx, event, config)
    
    // Publish result
    return b.publisher.Publish(ctx, packet)
}
```

**Anti-Patterns:**
```go
// WRONG
type Service struct {
    cache          map[string]any   // In-memory state
    pendingRequests sync.Map        // In-memory state
}

// CORRECT
type Service struct {
    store     Store      // Database
    publisher Publisher  // Events
    // No state!
}
```

**Ephemeral cache exceptions:**
- UI template cache (hot-reloaded on change)
- Schema validation cache (refreshed periodically)

All caches are **disposable** — losing them doesn't break the system.

---

### Doctrine 8: Observable by Default

**Every operation creates a breadcrumb trail.**

Debugging is following breadcrumbs. Monitoring is watching events.

**Complete Observability:**
- All breadcrumbs versioned
- All changes generate events
- All events streamed via SSE
- All custody tracked in tags

**Example trace in v2:**
```
1. chat.message (created-by: user:david, session:abc)
2. context.packet (created-by: system:context-builder, consumer:life-coordinator)
3. tool.request (created-by: agent:life-coordinator, tool:weather-fetch)
4. tool.response (created-by: tool:weather-fetch, interpret:observation)
5. agent.response (created-by: agent:life-coordinator, session:abc)
6. interpret:story (created-by: system:storyteller, agent:life-coordinator)
```

Query the entire chain:
```bash
# All breadcrumbs in session
GET /v1/breadcrumbs?tags=session:abc

# All tool responses
GET /v1/breadcrumbs?tags=interpret:observation

# All agent stories
GET /v1/breadcrumbs?tags=interpret:story
```

---

### Doctrine 9: No Fallbacks

**Fallbacks are just broken functionality in disguise.**

If a feature is configured, it must exist. If it doesn't exist, **fail fast with a clear error.**

**Philosophy:**
> "Fallbacks hide that something is broken. If the user configured feature X, they expect feature X. If X doesn't work, tell them — don't silently give them Y."

**Examples:**

```go
// WRONG
func callLLM(prompt string) (string, error) {
    result, err := openrouter.Call(prompt)
    if err != nil {
        return ollama.Call(prompt)  // Silent fallback!
    }
    return result, nil
}

// CORRECT
func callLLM(prompt string) (string, error) {
    result, err := openrouter.Call(prompt)
    if err != nil {
        return "", fmt.Errorf("OpenRouter failed: %w", err)
    }
    return result, nil
}
```

If the user wants a fallback, they configure it **explicitly** in a service config breadcrumb:
```json
{
  "tags": ["service:config", "service:llm"],
  "content": {
    "primary": "openrouter",
    "fallback": "ollama",
    "fallback_on_error": true
  }
}
```

---

### Doctrine 10: Data-Driven, Not Code-Driven

**Zero hardcoding. Everything in breadcrumbs.**

#### Single Source of Truth

All definitions stored as breadcrumbs:
- One agent definition breadcrumb per agent
- One tool definition breadcrumb per tool
- Service configs as breadcrumbs
- UI definitions as breadcrumbs

**The database is the authority.**

#### Discovery, Not Registration

```go
// WRONG
var tools = map[string]Tool{
    "calculator": calculatorTool,
    "weather":    weatherTool,
}

// CORRECT
tools, err := store.QueryByTags(ctx, tenantID, []string{"interpret:executable", "approved"}, 100)
```

#### Configuration in Breadcrumbs

```go
// WRONG
config := Config{
    APIKey: os.Getenv("OPENROUTER_KEY"),
    Model:  "gpt-4",
}

// CORRECT
configBC, _ := store.QueryByTags(ctx, tenantID, []string{"service:config", "service:storyteller"}, 1)
config := ParseConfig(configBC[0].Content)
```

**Benefits:**
- Runtime updates (no redeploy)
- Version history (track changes)
- Multi-tenant (per-tenant configs)
- Observable (config changes visible)
- Dashboard editable (no code access needed)

---

### Doctrine 11: Symmetric Actors

**Human is just another reasoning engine.**

From inside the system, you cannot tell if a breadcrumb was created by:
- A human (UI input)
- An LLM (OpenRouter, Gemini)
- An agent (orchestration)
- A service (system operation)
- A scheduled job (automation)

**And it doesn't matter!**

**All actors:**
- Receive context (formatted appropriately)
- Produce breadcrumbs
- Trigger other actors via events
- Follow same custody rules

**Example:**

```json
// Human agent
{
  "tags": ["interpret:promptable", "agent:human-david"],
  "content": {
    "agent_id": "human-david",
    "engine_config": {
      "type": "human",
      "interface": "extension"
    }
  }
}

// LLM agent
{
  "tags": ["interpret:promptable", "agent:life-coordinator"],
  "content": {
    "agent_id": "life-coordinator",
    "engine_config": {
      "type": "llm",
      "tool": "openrouter"
    }
  }
}
```

**Same tags. Same context sources. Same event flow.**

---

## Part IV: Service Architecture

### GCP Native Stack

```
┌────────────────────────────────────────────────────────────────┐
│                         RCRT v2 on GCP                         │
├────────────────────────────────────────────────────────────────┤
│                                                                │
│  CLIENTS                                                       │
│  ├── Browser Extension (React)                                 │
│  └── Admin Dashboard (React + Three.js)                        │
│       │                                                        │
│       ▼ HTTP/SSE                                               │
│  ┌──────────────────┐                                          │
│  │   API Gateway    │  Go - Cloud Run                          │
│  │   - REST API     │  - Auth (API keys, OAuth)                │
│  │   - SSE Stream   │  - CRUD operations                       │
│  │   - Multi-tenant │  - Event broadcast                       │
│  └────────┬─────────┘                                          │
│           │ Pub/Sub                                            │
│  ┌────────┴──────────────────────────────────────────┐         │
│  │              Google Cloud Pub/Sub                 │         │
│  │  Topics: breadcrumb.created, context.ready,       │         │
│  │          packet.updated, tool.completed           │         │
│  └────┬─────────┬──────────────┬──────────────┬──────┘         │
│       │         │              │              │                │
│  ┌────▼────┐ ┌──▼───────┐ ┌───▼────────┐ ┌───▼─────────┐      │
│  │Context  │ │ Packet   │ │   Tool     │ │ Storyteller │      │
│  │Builder  │ │Transform │ │  Executor  │ │  Service    │      │
│  │  (Go)   │ │  (Go)    │ │  (Deno)    │ │    (Go)     │      │
│  │         │ │          │ │            │ │             │      │
│  │Cloud Run│ │Cloud Run │ │ Cloud Run  │ │  Cloud Run  │      │
│  └────┬────┘ └────┬─────┘ └─────┬──────┘ └──────┬──────┘      │
│       │           │             │               │              │
│  ┌────┴───────────┴─────────────┴───────────────┴────┐         │
│  │                    Cloud SQL                       │         │
│  │             PostgreSQL + pgvector                  │         │
│  │    - breadcrumbs table (multi-tenant)              │         │
│  │    - tenants table                                 │         │
│  └────────────────────────────────────────────────────┘         │
│                                                                │
│  ┌──────────────┐  ┌───────────────┐  ┌──────────────┐         │
│  │   Secret     │  │  Embedding    │  │   FAISS      │         │
│  │   Manager    │  │  (Qwen3-4B)   │  │  Vector DB   │         │
│  └──────────────┘  └───────────────┘  └──────────────┘         │
│                                                                │
└────────────────────────────────────────────────────────────────┘
```

### Service Responsibilities

| Service | Language | Responsibility |
|---------|----------|----------------|
| API Gateway | Go | REST API, SSE streaming, auth, multi-tenant routing |
| Context Builder | Go | Assemble context packets, load stories, static/dynamic separation |
| Packet Transformer | Go | LLM invocation, update extraction, tool request routing |
| Tool Executor | Deno | Execute tool code in sandbox, permission enforcement |
| Storyteller | Go | Generate agent narrative memory, rate-limited |
| Embedder | Go | Generate Qwen3-4B embeddings for semantic search |

### Event Flow

```
1. User Message
      ↓
2. API Gateway (Go) → Creates breadcrumb with llm-section:conversation
      ↓
3. Pub/Sub: breadcrumb.created
      ↓
4. Context Builder (Go) → Loads story + capabilities + knowledge
      ↓
5. Pub/Sub: context.ready (with context packet)
      ↓
6. Packet Transformer (Go) → Calls LLM, extracts tool requests
      ↓
7. Pub/Sub: tool.request
      ↓
8. Tool Executor (Deno) → Executes tool, creates observation
      ↓
9. Pub/Sub: tool.completed
      ↓
10. [Loop back to Context Builder if more turns needed]
      ↓
11. Storyteller (Go) → Generates/updates agent story (async, rate-limited)
```

---

## Part V: The Storyteller Pattern

### Agent Narrative Memory

A key v2 innovation: agents have **evolving narrative memory** stored as breadcrumbs.

**What is a Story?**

A story is a condensed narrative that captures:
- What the agent has learned about the user
- Patterns in user behavior
- Important context from past sessions
- User preferences and style

**Story Breadcrumb:**
```json
{
  "title": "life-coordinator Story",
  "tags": [
    "interpret:story",
    "agent:life-coordinator",
    "scope:tenant"
  ],
  "content": {
    "agent_id": "life-coordinator",
    "story_text": "David is a software developer in Auckland who prefers concise responses. He often asks about weather before commuting. His calendar is typically busy with meetings in the morning. He appreciates proactive suggestions about schedule conflicts.",
    "session_count": 47,
    "last_updated": "2025-12-19T10:00:00Z"
  }
}
```

### How Storyteller Works

```
1. Agent responds to user
      ↓
2. Pub/Sub: breadcrumb.created (agent.response)
      ↓
3. Storyteller checks:
   - Is this agent response? (has agent:* tag)
   - Rate limit passed? (30s cooldown per agent)
      ↓
4. If yes, create LLM request:
   - Load previous story
   - Load recent conversation exchanges
   - Ask LLM to update narrative
      ↓
5. Pub/Sub: tool.request (to openrouter)
      ↓
6. LLM generates updated story
      ↓
7. Storyteller creates/updates interpret:story breadcrumb
```

### Story Prompt Template

```
You are updating a narrative memory for an AI agent.

PREVIOUS MEMORY:
{{previous_story}}

RECENT EXCHANGES:
{{exchanges}}

Write an updated narrative (max 150 words) that:
1. Preserves important information from previous memory
2. Incorporates new learnings from recent exchanges
3. Notes user preferences, patterns, or context
4. Remains concise and actionable

Updated narrative:
```

### Context Builder Integration

```go
func (b *Builder) BuildPacket(ctx context.Context, event *Event) (*Packet, error) {
    agentID := event.GetAgentID()
    
    // Load agent's story FIRST (highest priority)
    story := b.loadAgentStory(ctx, agentID)
    
    // Prepend to static context
    packet.Input.StaticContext = fmt.Sprintf(
        "## Agent Memory\n%s\n\n%s",
        story.StoryText,
        capabilities,
    )
    
    return packet, nil
}
```

### Service Configuration

```json
{
  "tags": ["service:config", "service:storyteller"],
  "content": {
    "service": "storyteller",
    "description": "Generates narrative memory for agents",
    "enabled": true,
    "llm": {
      "tool": "openrouter",
      "model": "anthropic/claude-haiku-4.5",
      "temperature": 0.7,
      "max_tokens": 200
    },
    "rate_limit": {
      "max_per_agent_seconds": 30,
      "skip_on_rapid_fire": true
    },
    "output": {
      "max_words": 150
    }
  }
}
```

**Configurable via dashboard — no code changes needed.**

---

## Part VI: Anti-Patterns (Forbidden)

### Anti-Pattern 1: Waiting for Responses

```go
// FORBIDDEN
response, err := callTool(ctx, request)
return processResponse(response)
```

**Why:** Breaks fire-and-forget, creates coupling, prevents scaling.

**Correct:**
```go
err := store.Create(ctx, toolRequest)
return nil // Response arrives as separate event
```

---

### Anti-Pattern 2: Polling

```go
// FORBIDDEN
for !done {
    status, _ := checkStatus()
    time.Sleep(time.Second)
}
```

**Why:** Events exist for this.

**Correct:**
```go
// Subscribe to events, react when they arrive
```

---

### Anti-Pattern 3: Local State

```go
// FORBIDDEN
type Service struct {
    cache map[string]any
}
```

**Why:** Not horizontally scalable.

**Correct:**
```go
// State in breadcrumbs, services stateless
```

---

### Anti-Pattern 4: Hardcoded Schema Checks

```go
// FORBIDDEN (v1 pattern)
if breadcrumb.SchemaName == "tool" {
    executeTool(breadcrumb)
}

// CORRECT (v2 pattern)
if rcrt.HasTag(breadcrumb.Tags, rcrt.TagInterpretExecutable) {
    executeTool(breadcrumb)
}
```

**Why:** Tags are composable, schema_name is not.

---

### Anti-Pattern 5: Environment Variable Config

```go
// FORBIDDEN
apiKey := os.Getenv("OPENROUTER_KEY")
model := os.Getenv("LLM_MODEL")

// CORRECT
config := loadServiceConfig(ctx, store, "storyteller")
apiKey := secretManager.GetSecret(config.APIKeyRef)
model := config.LLM.Model
```

**Why:** Environment variables aren't observable, versionable, or runtime-updatable.

---

### Anti-Pattern 6: Bypassing Context Builder

```go
// FORBIDDEN (in agent)
tools, _ := store.QueryByTags(ctx, tenantID, []string{"interpret:executable"}, 100)
messages, _ := store.QueryByTags(ctx, tenantID, []string{"session:" + sessionID}, 50)
context := formatManually(tools, messages)

// CORRECT
// Subscribe to context.packet events from context-builder
// Let context-builder assemble everything including stories
```

---

### Anti-Pattern 7: Silent Fallbacks

```go
// FORBIDDEN
result, err := primaryService()
if err != nil {
    return fallbackService()  // Silent!
}

// CORRECT
result, err := primaryService()
if err != nil {
    return nil, fmt.Errorf("primary service failed: %w", err)
}
```

---

## Part VII: Validation Checklist

### Is it RCRT v2 Compliant?

**Every component must satisfy:**

- [ ] Uses breadcrumbs for state (not memory)
- [ ] Uses events for communication (not polling)
- [ ] Uses `interpret:*` tags for interpretation (not schema_name)
- [ ] Uses `llm-section:*` tags for context placement
- [ ] Fire-and-forget execution (no waiting)
- [ ] Agents use context-builder (no direct queries)
- [ ] Agents orchestrate via tool requests (no direct execution)
- [ ] Services are stateless (can restart anytime)
- [ ] Creates observable breadcrumb trail
- [ ] No fallbacks (fail fast with clear errors)
- [ ] Configuration in breadcrumbs (not environment)
- [ ] Multi-tenant aware (tenant_id on all queries)

**All must be TRUE. No exceptions.**

---

## Part VIII: Design Philosophy

### Simple Primitives, Complex Outcomes

**Like the internet: IP + TCP + HTTP → Everything**

**RCRT: Breadcrumbs + Events + Tags → Intelligent agent orchestration**

### Emergence from Simplicity

**From Breadcrumbs:**
- Versioning (optimistic locking)
- Search (tags + vector)
- Expiry (TTL)
- History (immutable)
- Collaboration (shared state)
- Multi-tenancy (tenant isolation)

**From Events:**
- Real-time updates
- Decoupled services
- Scalability
- Resilience
- Observability

**From Tags:**
- Interpretation (what IS it)
- Event routing
- Context placement
- Semantic search
- State management
- Permissions
- Identity
- Custody

**Complex emergent functionality from simple, well-built primitives.**

### The RCRT Philosophy

1. **Favor simplicity over features** — Three primitives, not thirty
2. **Favor explicitness over convenience** — No fallbacks
3. **Favor data over code** — Configuration in breadcrumbs
4. **Favor events over calls** — Fire-and-forget
5. **Favor observability over debugging** — Breadcrumb trails
6. **Favor composition over inheritance** — Tags combine
7. **Favor discovery over registration** — Query, don't hardcode
8. **Favor symmetry over special cases** — All actors equal

---

## Part IX: Enterprise Access Control

### Doctrine 12: Hierarchical Multi-Tenancy

**RCRT v2 implements a four-level permission hierarchy designed for enterprise deployments.**

The hierarchy from top to bottom:

```
Platform
└── Organizations (many)
    └── Workspaces/Tenants (many per org)
        └── Users (many per workspace)
```

**Each level has distinct responsibilities:**

| Level | Scope | Controls |
|-------|-------|----------|
| **Platform** | Entire deployment | All organizations, all users, system settings |
| **Organization** | Single org boundary | Workspaces in org, org members, domain policies |
| **Workspace** | Single tenant | Breadcrumbs, tools, agents, services, members |
| **User** | Individual access | Personal permissions within workspace |

**Why this hierarchy:**
- **Enterprise isolation** — Organizations can't see each other's data
- **Team autonomy** — Org admins manage their own workspaces
- **Granular control** — Different roles for different responsibilities
- **Auditability** — Every permission change is logged

---

### The Seven Roles

#### Platform Level

| Role | Description |
|------|-------------|
| **Platform Admin** | God-mode access to entire system. Can manage all orgs, all users, all resources. Few should have this role (1-3 per deployment). |

#### Organization Level

| Role | Description |
|------|-------------|
| **Org Owner** | Full control of one organization. Can delete org, configure domains, create workspaces, manage all members. |
| **Org Admin** | Manages org members and workspaces. Cannot delete org or transfer ownership. |

#### Workspace Level

| Role | Description |
|------|-------------|
| **Workspace Owner** | Full control of one workspace. Can delete workspace, manage API keys, all member management. |
| **Workspace Admin** | Manages workspace members. Cannot delete workspace. Has full CRUD on resources. |
| **Member** | Standard user. Full CRUD on breadcrumbs, can use and create tools/agents. |
| **Viewer** | Read-only access. Can only read breadcrumbs they are explicitly tagged on. |

---

### Permission Inheritance

**Permissions flow downward through the hierarchy.**

```
Platform Admin
    └── Has Org Owner access to ALL organizations
        └── Has Workspace Owner access to ALL workspaces in org
            └── Inherits all lower permissions
```

**Key rules:**
1. Platform Admins see everything
2. Org Owners have full control of all workspaces in their org
3. Users can have different roles in different workspaces
4. A user must be an org member before joining any of its workspaces
5. You cannot grant a role higher than your own

---

### Granular Permissions

**Beyond roles, specific capabilities can be granted individually:**

| Permission | Code | Purpose |
|------------|------|---------|
| **Secrets Access** | `secrets_access` | Access service credentials and API keys |
| **Invite Users** | `invite_users` | Send workspace invitations |
| **Manage Agents** | `manage_agents` | Create and modify agents |
| **API Key Access** | `api_key_access` | Generate workspace API keys |

**Philosophy:**
> Use roles for broad access levels, granular permissions for specific capabilities. A member with `secrets_access` is more precise than promoting them to admin.

---

### Domain-Based Auto-Join

**Organizations can define email domains for automatic membership.**

When a user signs up with `user@acme.com`:
1. System checks for organizations with `acme.com` in allowed_domains
2. User automatically joins matching organization
3. User receives the organization's default auto-join role
4. User still needs explicit workspace invitations

**Configuration:**
```json
{
  "tags": ["interpret:organization"],
  "content": {
    "name": "Acme Corp",
    "slug": "acme",
    "allowed_domains": ["acme.com", "acme.co.nz"],
    "auto_join_role": "member"
  }
}
```

---

### RBAC Integration with Breadcrumbs

**Every breadcrumb query is scoped by tenant:**

```go
// All queries MUST include tenant_id
breadcrumbs, err := store.QueryByTags(ctx, tenantID, tags, limit)
```

**Viewer role uses tag-based filtering:**
```go
// Viewers only see breadcrumbs where they're explicitly tagged
tags := []string{"viewer:" + userID}
breadcrumbs, err := store.QueryByTags(ctx, tenantID, tags, limit)
```

**This is automatic** — the API Gateway enforces tenant isolation at the HTTP layer.

---

### Audit Trail

**Every permission change is logged:**

| Action | Description |
|--------|-------------|
| `grant_role` | Role changed (increased) |
| `revoke_role` | Role changed (decreased) |
| `grant_permission` | Granular permission added |
| `revoke_permission` | Granular permission removed |
| `create_invitation` | Invitation sent |
| `accept_invitation` | User accepted invitation |
| `create_org` | Organization created |
| `create_tenant` | Workspace created |

**Audit logs include:**
- Who made the change (actor_id)
- What changed (old_value, new_value)
- When it happened (created_at)
- Context (IP address, user agent)

**Query audit logs:**
```bash
GET /v1/orgs/:id/audit          # Organization audit
GET /v1/tenants/:id/audit       # Workspace audit
```

---

### Security Principles

1. **Principle of Least Privilege** — Grant minimum necessary access
2. **Defense in Depth** — Multiple layers (role + permissions + tenant isolation)
3. **Explicit Over Implicit** — No automatic permission escalation
4. **Audit Everything** — All permission changes logged
5. **Fail Closed** — Deny by default, allow explicitly

---

### Anti-Patterns (Access Control)

#### Anti-Pattern: Bypassing Tenant Isolation

```go
// FORBIDDEN
breadcrumbs, err := store.QueryAll(ctx)  // No tenant!

// CORRECT
breadcrumbs, err := store.QueryByTags(ctx, tenantID, tags, limit)
```

#### Anti-Pattern: Hardcoded Admin Checks

```go
// FORBIDDEN
if user.Email == "admin@company.com" {
    allowDelete = true
}

// CORRECT
if hasRole(user, tenantID, RoleWorkspaceOwner) {
    allowDelete = true
}
```

#### Anti-Pattern: Role Caching

```go
// FORBIDDEN (in service)
var userRoles = map[string]string{}  // Cached roles

// CORRECT
role, err := authStore.GetUserRole(ctx, tenantID, userID)  // Always fresh
```

---

### The Access Control Test

**Before shipping any feature, verify:**

- [ ] Tenant isolation enforced on all queries
- [ ] Role checks before destructive operations
- [ ] Permission checks for sensitive resources
- [ ] Audit log entries for permission changes
- [ ] No hardcoded admin emails or IDs
- [ ] Viewer role properly restricts to tagged breadcrumbs
- [ ] Cross-org access blocked
- [ ] API keys scoped to single workspace

**All must be TRUE. No exceptions.**

---

## Appendix A: Quick Reference

### The Three Primitives
1. **Breadcrumbs** — Universal data (versioned, searchable, observable, tenant-isolated)
2. **Events** — Universal communication (fire-and-forget, real-time)
3. **Tags** — Universal interpretation + routing + state + custody

### The Core Pattern
```
Event → Process → Create Breadcrumb → EXIT
```

### Key Tag Prefixes
```
interpret:*         → How to process
llm-section:*       → Where in LLM context
consumer:*          → Who receives
tool:*              → Tool identity
agent:*             → Agent identity
session:*           → Session scope
service:*           → Service identity
source:*            → Event origin (scheduler, user, system)
reports-to:*        → Agent hierarchy (specialist → coordinator)
deferred-to:*       → Task delegation
suggested-agent:*   → Intent-based routing
bee:*               → Busy Bee identity
```

### The Critical Services
- **context-builder** — Assembles LLM context from tags
- **storyteller** — Generates agent narrative memory
- **packet-transformer** — Invokes LLM, routes responses
- **scheduler** — Proactive trigger system

### The Non-Negotiables
1. Fire-and-forget execution
2. Everything is a breadcrumb
3. Events drive everything
4. Tags determine interpretation
5. No fallbacks
6. Stateless services
7. Observable by default
8. Data-driven configuration
9. Multi-tenant isolation

### The Test
**Ask:** Does this violate the RCRT way?
- Does it wait for responses?
- Does it hold state in memory?
- Does it hardcode configuration?
- Does it use fallbacks?
- Does it bypass context-builder?
- Does it use schema_name instead of tags?
- Does it ignore tenant isolation?

**If yes to any: STOP. Rethink. Rebuild.**

---

## Appendix B: Migration from v1

### Key Transformations (v1 → v2)

| v1 | v2 |
|----|-----|
| `schema_name: "tool"` | `tags: ["interpret:executable"]` |
| `schema_name: "agent"` | `tags: ["interpret:promptable"]` |
| `schema_name: "knowledge"` | `tags: ["interpret:knowledge", "knowledge-type:reference"]` |
| `schema_name: "chat.message"` | `tags: ["llm-section:conversation"]` |
| `schema_name: "tool.response"` | `tags: ["interpret:observation"]` |
| `schema_name: "ui.tool-response"` | `tags: ["interpret:renderable"]` |
| `context: {...}` | `content: {...}` |
| Single tenant | `tenant_id` on all breadcrumbs |

> **Note (Jan 2026)**: `llm-section:knowledge` has been replaced by `interpret:knowledge`.

### Migration Script Pattern

```go
func migrate(old OldBreadcrumb) NewBreadcrumb {
    tags := old.Tags
    
    // Transform schema_name to interpretation tags
    switch old.SchemaName {
    case "tool":
        tags = append(tags, "interpret:executable", "llm-section:capabilities")
    case "agent":
        tags = append(tags, "interpret:promptable", "llm-section:capabilities")
    case "chat.message":
        tags = append(tags, "llm-section:conversation")
    case "tool.response":
        tags = append(tags, "interpret:observation")
    case "knowledge":
        // Updated: use interpret:knowledge instead of llm-section:knowledge
        tags = append(tags, "interpret:knowledge", "knowledge-type:reference")
    }
    
    return NewBreadcrumb{
        TenantID: defaultTenantID,
        Title:    old.Title,
        Content:  old.Context,  // context → content
        Tags:     tags,
        CreatedBy: old.CreatedBy,
        Version:  old.Version,
    }
}
```

---

## Part X: Advanced Patterns

### The Coordinator + Specialist Pattern

**For complex domains, a single agent cannot do everything well.**

RCRT supports a hierarchical agent architecture where:
- **Coordinator** — The "big brain" that plans, delegates, and synthesizes
- **Specialists** — Focused agents with narrow expertise

```
┌─────────────────────────────────────────────────────────┐
│                    PA Coordinator                        │
│  - Goal & plan management                               │
│  - Delegation decisions                                 │
│  - Observation synthesis                                │
│  - Proactive discovery                                  │
└────────────┬──────────┬──────────┬──────────┬──────────┘
             │          │          │          │
       ┌─────▼───┐ ┌────▼────┐ ┌───▼───┐ ┌───▼────┐
       │Calendar │ │  Email  │ │Research│ │Contacts│
       │Specialist│ │Specialist│ │Specialist│ │Specialist│
       └─────────┘ └─────────┘ └────────┘ └────────┘
```

**Communication Flow:**

1. Coordinator issues `task` breadcrumbs (tag: `interpret:task`)
2. Specialists process tasks using their tools
3. Specialists report back with `observation` breadcrumbs (tag: `interpret:observation`)
4. Coordinator synthesizes observations, decides next steps

**Why this works with RCRT:**
- Still event-driven and fire-and-forget
- Each agent has focused context (smaller, faster)
- Coordinator uses powerful model for reasoning
- Specialists use smaller models for execution
- All communication via breadcrumbs (observable)

**Agent Definition Tags:**
```json
// Coordinator
{"tags": ["interpret:promptable", "agent:pa-coordinator"]}

// Specialist
{"tags": ["interpret:promptable", "agent:calendar", "reports-to:pa-coordinator"]}
```

**The Defer Pattern:**

General-purpose agents (like Chat) can defer complex requests:
```
User → Chat Agent → "I need to plan a trip"
                  ↓
           Chat uses `defer` tool
                  ↓
           Creates breadcrumb with `deferred-to:pa-coordinator`
                  ↓
           PA Coordinator takes over planning
```

---

### The Proactive System

**RCRT agents don't just react — they initiate.**

The scheduler service creates breadcrumbs on a schedule, triggering proactive behavior:

```
┌──────────────┐
│  Scheduler   │
│  (Cloud Run) │
└──────┬───────┘
       │ Creates breadcrumbs with source:scheduler
       ▼
┌─────────────────────────────────────────┐
│         interpret:coordinator-*          │
│  - coordinator-curiosity (explore data)  │
│  - coordinator-review (check pending)    │
│  - coordinator-briefing (daily summary)  │
└─────────────────────────────────────────┘
       │
       ▼
   PA Coordinator activated without user input
```

**Proactive Trigger Types:**

| Trigger | Purpose | Schedule |
|---------|---------|----------|
| `coordinator-curiosity` | Discover interesting data | Every 15 min |
| `coordinator-review` | Review pending observations | Every 5 min |
| `coordinator-briefing` | Prepare user summary | Daily 7am |

**Example: Proactive Email Discovery**

```
1. Scheduler creates breadcrumb (source:scheduler, interpret:coordinator-curiosity)
2. Context-builder builds packet for PA Coordinator
3. PA Coordinator decides to check email
4. Issues task to Email Specialist
5. Email Specialist finds important IRD email buried in inbox
6. Reports observation back
7. PA Coordinator creates pending-approval for user notification
8. User sees notification in extension
```

**No hardcoded scenarios** — the Coordinator's LLM decides what to explore.

---

### The Busy Bee Pattern

**Small, focused async workers for background processing.**

Busy Bees are lightweight services that:
- Run asynchronously (triggered by Pub/Sub)
- Use small, fast models (Qwen-3B, Gemini Flash)
- Handle specific narrow tasks
- Are configured via breadcrumbs (not code)

```
┌────────────────────────────────────────────────────────┐
│                    Busy Bee Services                    │
├────────────────────────────────────────────────────────┤
│                                                        │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐    │
│  │   Intent    │  │   Promise   │  │   Routing   │    │
│  │  Enricher   │  │  Classifier │  │  Classifier │    │
│  │  (Qwen-3B)  │  │(Gemini Flash)│  │(Gemini Flash)│    │
│  └─────────────┘  └─────────────┘  └─────────────┘    │
│                                                        │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐    │
│  │    Loop     │  │   Hygiene   │  │ Storyteller │    │
│  │  Detector   │  │   Worker    │  │   (async)   │    │
│  │ (rule-based)│  │ (rule-based)│  │(Gemini Flash)│    │
│  └─────────────┘  └─────────────┘  └─────────────┘    │
│                                                        │
└────────────────────────────────────────────────────────┘
```

**Configuration via Breadcrumbs:**

```json
{
  "title": "Intent Enricher Bee",
  "tags": ["interpret:bee-config", "bee:intent-enricher"],
  "content": {
    "bee_id": "intent-enricher",
    "enabled": true,
    "model": {
      "provider": "openrouter",
      "name": "qwen/qwen3-3b"
    },
    "rate_limit": {
      "requests_per_minute": 60,
      "per_tenant": true
    },
    "trigger": {
      "event_type": "breadcrumb.created",
      "filter_tags": ["llm-section:conversation"]
    }
  }
}
```

**Why Busy Bees:**
- **Cost efficient** — Small models for simple tasks
- **Scalable** — Cloud Functions scale to zero
- **Observable** — All config in breadcrumbs
- **Tunable** — Change models/prompts without deploy
- **RCRT compliant** — Fire-and-forget, event-driven

**Standard Bee Interface:**

```go
type BeeProcessor interface {
    Process(ctx context.Context, bc *Breadcrumb, config *BeeConfig) (*BeeResult, error)
}

type BeeResult struct {
    TagsToAdd     []string
    NewBreadcrumb *Breadcrumb  // Optional: create follow-up
    Metadata      map[string]any
}
```

---

### The Dual Story System

**For coordinators, one story isn't enough.**

Standard agents have a single narrative memory (story). The PA Coordinator needs two:

| Story Type | Purpose | Update Frequency |
|------------|---------|------------------|
| **Core Story** | Long-term user knowledge | Weekly/On significant events |
| **Working Memory** | Active goals, tasks, context | Every interaction |

**Why dual stories:**
- Core Story provides stable user understanding
- Working Memory tracks in-flight work
- Prevents context pollution
- Enables long-term + short-term reasoning

**Context Assembly:**

```
┌─────────────────────────────────────────────┐
│            PA Coordinator Context            │
├─────────────────────────────────────────────┤
│ CORE STORY (stable)                         │
│ "David is a software developer in Auckland. │
│  He has two children, prefers concise       │
│  responses, and values proactive help..."   │
├─────────────────────────────────────────────┤
│ WORKING MEMORY (dynamic)                    │
│ "Active Goals:                              │
│  - Plan family vacation to Fiji (deadline:  │
│    March 15)                                │
│  - Review tax documents (pending IRD email) │
│                                             │
│  Pending Tasks:                             │
│  - Email specialist checking flight prices  │
│  - Calendar specialist finding free weeks"  │
├─────────────────────────────────────────────┤
│ CAPABILITIES                                │
│ [task, emit-thought, pending-approval, ...] │
└─────────────────────────────────────────────┘
```

**Storyteller handles both:**

```json
{
  "tags": ["interpret:bee-config", "bee:storyteller"],
  "content": {
    "coordinator_story": {
      "enabled": true,
      "core_story": {
        "update_frequency": "weekly",
        "max_words": 300,
        "prompt": "Update the long-term user profile..."
      },
      "working_memory": {
        "update_frequency": "per_interaction",
        "max_words": 200,
        "prompt": "Update the active goals and tasks..."
      }
    }
  }
}
```

---

### Sensitive Domain Handling

**Some actions require explicit user approval.**

The PA Coordinator operates across sensitive domains:

| Domain | Read Permission | Act Permission |
|--------|-----------------|----------------|
| `finance` | View balances | Transfer funds |
| `security` | View settings | Change passwords |
| `health` | View records | Share with third party |
| `legal` | View documents | Sign agreements |

**The Pending Approval Pattern:**

```
1. PA Coordinator determines action is sensitive
2. Creates pending-approval breadcrumb
3. User sees approval request in UI
4. User approves/rejects
5. If approved, action executes
```

**Agent Configuration:**

```json
{
  "content": {
    "sensitive_domains": {
      "finance": {"read": true, "act": false},
      "security": {"read": false, "act": false},
      "health": {"read": true, "act": false}
    }
  }
}
```

**Pending Approval Breadcrumb:**

```json
{
  "tags": ["interpret:pending-action", "domain:finance"],
  "content": {
    "service": "finance",
    "display": {
      "title": "Transfer $500 to Savings",
      "summary": "Move funds from checking to savings account"
    },
    "payload": {
      "action": "transfer",
      "amount": 500,
      "from": "checking",
      "to": "savings"
    }
  }
}
```

---

## Conclusion

**RCRT is not just a system. It's a way of thinking.**

It's the belief that:
- **Simplicity beats features**
- **Explicitness beats convenience**
- **Data beats code**
- **Events beat calls**
- **Observability beats debugging**

It's the discipline to:
- **Resist complexity**
- **Reject fallbacks**
- **Demand clarity**
- **Embrace constraints**

It's the confidence that:
- **Three primitives are enough**
- **Fire-and-forget scales**
- **Tags solve everything**
- **Simple primitives create complex outcomes**

**This is THE RCRT way.**

---

**Version:** 2.1  
**Status:** Living Document  
**Last Updated:** January 9, 2026  
**Maintained By:** RCRT Community

**This manifesto is itself a breadcrumb. It evolves. It adapts. It improves.**

**But the core principles? Those are eternal.**

**Welcome to the RCRT v2 way.**
