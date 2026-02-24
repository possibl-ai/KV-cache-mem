---
name: LOD Memory System
overview: Replace the L18 chunk-selection context system with a unified-embedding LOD memory system. Agent memory is a continuous field in 2560-dimensional embedding space. The L18 array generates 18 orthogonal viewpoints (like a view frustum), FAISS computes distances from viewpoints to memory nodes, and distance determines resolution. The storyteller becomes a multi-layer resolution engine. A new LOD trace UI visualizes player position moving through semantic space. Clean-slate -- database torn down and reset.
todos:
  - id: types
    content: "Add LOD types to pkg/rcrt/types.go: MemoryNodeContent, LODConfig, PlayerPosition, ViewpointSet, ResolutionAssignment, LODTraceData. Remove legacy L18 scoring types."
    status: completed
  - id: tags
    content: "Add LOD tag constants and helpers to pkg/rcrt/tags.go: interpret:memory-node, memory-topic:*, parent-topic:*, resolution-ready"
    status: completed
  - id: storyteller-layers
    content: "Rewrite storyteller for LOD: identifyTopics(), findOrCreateMemoryNode(), regenerateLayers(), cascade logic. Replace flat story generation."
    status: completed
  - id: storyteller-prompts
    content: Create LOD prompt template in storyteller/prompts.go for single-call R0-R3 layer generation
    status: completed
  - id: player-position
    content: "Implement computePlayerPosition() in context/builder.go: weighted blend of trigger/goal/task/conversation/causal embeddings with momentum from previous position"
    status: completed
  - id: viewpoint-generation
    content: Implement generateViewpoints() using L18 array rows as weight variations to produce 18 orthogonal positions in embedding space
    status: completed
  - id: faiss-batch
    content: Add batch search endpoint to faiss-service/main.py for 18-viewpoint distance query. Update Builder.faissSearch to use batch mode.
    status: completed
  - id: lod-renderer
    content: "Implement renderLODContext(): player position -> viewpoints -> FAISS batch distances -> distance-to-resolution mapping -> budget fitting -> compose"
    status: completed
  - id: budget-integration
    content: Add LOD component to budget tracking with demote/promote fitting
    status: completed
  - id: builder-integration
    content: Wire LOD renderer as the primary path in BuildL18Packet(), removing old selection flow
    status: completed
  - id: storyteller-integration
    content: Wire memory node maintenance into storyteller HandleAgentResponse() -- LOD is the only path
    status: completed
  - id: trace-backend
    content: "LOD trace data: player position coordinates, viewpoint positions, per-node distances + resolution assignments, budget fitting log, momentum vector"
    status: completed
  - id: trace-ui
    content: "LOD trace UI: semantic space visualization (UMAP projection of player + nodes), resolution heatmap, budget waterfall, attention movement across turns"
    status: completed
  - id: bootstrap-config
    content: Update all agent definitions in bootstrap/ with LOD-native context_config
    status: completed
  - id: design-doc
    content: Update docs/LOD-Memory.md with unified embedding model design
    status: completed
isProject: false
---

# LOD Memory System -- Unified Embedding Model

**Clean-slate build.** Database torn down and reset. No backwards compatibility. LOD is the only context rendering system.

## Design Philosophy

**The core insight:** In a 3D game, LOD is determined by distance from the camera to each object in the same 3D space. In RCRT, every memory node already lives in a 2560-dimensional embedding space (via FAISS). The L18 factors don't produce scores -- they produce **movement** in that space. Resolution is **distance**, not a derived metric.

The L18 orthogonal array generates 18 viewpoints (like a view frustum with 18 cameras) arranged to cover all factor combinations without redundancy. One batched FAISS query computes distances from all 18 viewpoints to all memory nodes. Each node's resolution is the best (closest) distance across all viewpoints.

The scoring pipeline collapses from "compute 8 independent factors per node, weight, combine, classify" into "compute one player position, generate 18 viewpoints, one FAISS batch query." Everything stays in embedding space. No information loss from dimension reduction.

**RCRT compliance:** Memory nodes are breadcrumbs. Resolution layers live in breadcrumb content. Topic structure uses tags. Everything observable, event-driven, fire-and-forget.

---

## Architecture Overview

```mermaid
flowchart TD
    subgraph async [Phase 1: Layer Generation - Async via Storyteller]
        NewContent[Agent Response Event] --> TopicExtractor[Topic Extraction]
        TopicExtractor --> MemoryNode[Memory Node Breadcrumb]
        MemoryNode --> StorytellerLOD[Storyteller generates R0-R3]
        StorytellerLOD --> UpdateNode[Update Node + Embedding]
        UpdateNode -->|"If R1 changed"| CascadeParent[Cascade Parent]
    end

    subgraph sync [Phase 2: Resolution Rendering - Sync per-request]
        Trigger[Message Trigger] --> PlayerPos[Compute Player Position]
        PlayerPos -->|"Weighted blend of embeddings"| Viewpoints[L18 Generates 18 Viewpoints]
        Viewpoints -->|"One batched query"| FAISSQuery[FAISS Batch Distance Query]
        FAISSQuery --> DistToRes["Distance to Resolution (min across viewpoints)"]
        DistToRes --> Momentum[Apply Momentum from Previous Position]
        Momentum --> BudgetFit[Fit to Token Budget]
        BudgetFit --> Render[Compose Mixed-Resolution Context]
        Render --> UserContext[PacketInput.UserContext]
    end

    subgraph feedback [Phase 3: Feedback - Async]
        Response[Agent Response] --> UsageTrack[Track Node Usage]
        UsageTrack --> TuneWeights[Tune Factor Weights]
    end
```



## The Unified Embedding Model

### Player Position

The "player" is the agent's current point of attention in embedding space. It's computed as a weighted blend of reference embeddings:

```go
func (b *Builder) computePlayerPosition(
    triggerEmbedding []float32,     // Where the message is
    goalEmbeddings [][]float32,     // Where active goals are
    taskEmbeddings [][]float32,     // Where pending tasks are
    conversationCentroid []float32, // Where recent conversation has been
    causalGravity []float32,        // Pull from causally linked expanded nodes
    previousPosition []float32,     // Momentum from last turn
    weights *LODConfig,
) []float32 {
    position := make([]float32, 2560)

    // Each factor contributes a displacement in embedding space
    addWeighted(position, triggerEmbedding, weights.SemanticWeight)
    addWeighted(position, goalCentroid(goalEmbeddings), weights.GoalWeight)
    addWeighted(position, taskCentroid(taskEmbeddings), weights.TaskWeight)
    addWeighted(position, conversationCentroid, weights.ConversationWeight)
    addWeighted(position, causalGravity, weights.CausalWeight)

    // Apply momentum (smooth camera movement)
    if previousPosition != nil {
        for i := range position {
            position[i] = (1-weights.MomentumFactor)*position[i] +
                          weights.MomentumFactor*previousPosition[i]
        }
    }

    return normalize(position)
}
```

### L18 as View Frustum

Each row of the L18 array defines a different weighting of the factors. This produces 18 slightly different player positions -- like 18 cameras arranged orthogonally:

```go
func (b *Builder) generateViewpoints(playerPos []float32, config *LODConfig) [][]float32 {
    viewpoints := make([][]float32, 18)

    for i, row := range L18 {
        // Each L18 row modulates the factor weights
        modWeights := modulateWeights(config, row)
        // Recompute position with modulated weights
        viewpoints[i] = b.computePlayerPosition(
            triggerEmb, goalEmbs, taskEmbs, convCentroid,
            causalGravity, previousPos, modWeights,
        )
    }
    return viewpoints
}
```

Without L18: single point in space -> spherical relevance -> bimodal collapse (everything near = R3, everything far = R0).
With L18: 18 orthogonal viewpoints -> guaranteed coverage gradient -> smooth resolution distribution across the field.

### FAISS Batch Distance Query

One call to FAISS returns distances from all 18 viewpoints to all memory nodes:

```go
// New batch endpoint on faiss-service
POST /batch-search
{
    "tenant_id": "...",
    "queries": [embedding1, embedding2, ..., embedding18],
    "k": 100  // all memory nodes
}
// Returns: distances[viewpoint_idx][node_idx] -> float64
```

### Distance to Resolution Mapping

Each node's resolution = f(minimum distance across all 18 viewpoints):

```go
func distanceToResolution(minDistance float64, thresholds *ResolutionThresholds) int {
    // Closer = higher resolution (inner product: higher = closer)
    if minDistance > thresholds.R3 { return R3Detailed }   // Very close
    if minDistance > thresholds.R2 { return R2Summary }    // Medium
    if minDistance > thresholds.R1 { return R1Skeleton }   // Far
    return R0Existence                                      // Very far
}
```

Thresholds need empirical calibration based on the Qwen3-4B embedding model's distance distribution. Stored in LODConfig as breadcrumb (tunable at runtime).

---

## Data Model: Memory Node as Breadcrumb

No schema changes needed. Memory nodes are breadcrumbs with specific tags and content structure.

```go
// Tags for a memory node breadcrumb
tags: [
    "interpret:memory-node",         // Interpretation
    "memory-topic:{topic-id}",       // Topic identity
    "agent:{agent-id}",              // Agent scope
    "scope:tenant",                  // Visibility
    "resolution-ready",              // All layers computed
    "parent-topic:{parent-id}",      // Hierarchy (optional)
]

// Content structure
content: {
    "topic_id":    "l18-context-system",
    "topic_label": "L18 Context System",
    "entities":    ["L18", "Taguchi", "context builder"],

    // Pre-computed resolution layers (narratives, not keywords)
    "R0": "L18 context system discussion",
    "R1": "Developed orthogonal array for balanced context selection...",
    "R2": "The L18 system uses Taguchi's L18 array to ensure...",
    "R3": "Detailed 400-token narrative with decisions and rationale...",

    // R4 is references to source breadcrumbs (not duplicated text)
    "source_breadcrumbs": ["uuid1", "uuid2", "uuid3"],

    // Graph structure
    "parent_topic":  "rcrt-architecture",
    "child_topics":  ["l18-streaks", "l18-factors", "l18-budget"],
    "causal_links":  ["context-budget-design", "session-tyranny-problem"],

    // Metadata
    "layer_tokens":     {"R0": 5, "R1": 28, "R2": 105, "R3": 410},
    "last_layer_update": "2026-02-19T10:00:00Z",
    "source_count":      12,
    "access_streak":     3
}
```

The embedding on the breadcrumb itself enables FAISS-based semantic scoring -- memory nodes get indexed alongside everything else.

---

## Phase 1: Memory Node Infrastructure

### 1a. New Types in [pkg/rcrt/types.go](pkg/rcrt/types.go)

**Memory Node:**

- `MemoryNodeContent` struct -- typed content for memory node breadcrumbs (R0-R3 layers, source refs, graph links, metadata)

**LOD Config (replaces `L18ContextConfig`):**

- `LODConfig` struct on `AgentDefinition`:
  - `SemanticWeight`, `GoalWeight`, `TaskWeight`, `ConversationWeight`, `CausalWeight` -- factor weights for player position computation
  - `MomentumFactor` -- how much previous position influences current (0-1, default 0.3)
  - `ResolutionThresholds` -- distance thresholds for R0/R1/R2/R3 mapping
  - `TokenBudget` -- max tokens for LOD context
  - `TopicRateLimit` -- seconds between topic node regeneration

**Resolution Types:**

- `PlayerPosition` struct -- 2560-dim embedding + metadata (turn number, factor contributions)
- `ViewpointSet` -- 18 viewpoints with their L18 row provenance
- `ResolutionAssignment` struct -- node ID + distance + assigned R level + token cost
- Resolution level constants: `R0Existence = 0`, `R1Skeleton = 1`, `R2Summary = 2`, `R3Detailed = 3`, `R4Verbatim = 4`

**Trace Types:**

- `LODTraceData` -- player position, viewpoints, per-node distances + resolutions, budget fitting log, momentum
- Remove: `L18ContextConfig`, `L18ConfigOverride`, `L18Dimension`, `L18FactorProfile`, old scoring types

### 1b. New Tags in [pkg/rcrt/tags.go](pkg/rcrt/tags.go)

- `TagInterpretMemoryNode = "interpret:memory-node"`
- `PrefixMemoryTopic = "memory-topic:"`
- `PrefixParentTopic = "parent-topic:"`
- `TagResolutionReady = "resolution-ready"`
- Helper functions: `MemoryTopicTag()`, `ParentTopicTag()`

### 1c. No Database Migration

The `breadcrumbs` table handles everything. Memory nodes are breadcrumbs. JSONB `content` holds resolution layers. `tags` handles topic identity and hierarchy. `embedding` column (vector(2560)) enables FAISS indexing of memory nodes alongside everything else.

### 1d. FAISS Batch Endpoint

New endpoint in [faiss-service/main.py](faiss-service/main.py):

```python
@app.post("/batch-search")
async def batch_search(request: BatchSearchRequest):
    """Search with multiple query vectors simultaneously.
    Returns distance matrix: queries x results."""
    results = []
    for query in request.queries:
        query_results = search_single(request.tenant_id, query, request.k)
        results.append(query_results)
    return {"results": results}
```

This enables the 18-viewpoint query in a single HTTP call instead of 18 sequential searches.

---

## Phase 2: Topic Extraction

This is the hardest unsolved problem. Topics need to be identified, segmented, and organized.

### Approach: Extend the Storyteller (not a separate service)

The storyteller already processes agent responses and generates narrative summaries. It becomes the **topic manager** -- identifying topics, creating memory nodes, and maintaining the resolution stack. Same event trigger (agent response), same async pattern, same fire-and-forget.

**Topic extraction strategy:**

1. **Primary signal: Agent-side tagging** -- The packet transformer already extracts `ResponseMeta` with topics and intent from agent responses. These topic tags (e.g., `topic:weather`, `topic:calendar`) become the initial topic identifiers.
2. **Secondary signal: Embedding clustering** -- When a new exchange doesn't match existing topic nodes well (cosine similarity < 0.7 against all existing R2 embeddings), create a new topic node.
3. **Merge signal** -- When two topic nodes become highly similar (cosine > 0.9), the storyteller merges them.

**Implementation in [internal/storyteller/storyteller.go](internal/storyteller/storyteller.go):**

`HandleAgentResponse()` is rewritten -- the old flat story generation is replaced entirely:

```go
func (s *Service) HandleAgentResponse(ctx context.Context, tenantID uuid.UUID,
    agentID string, sessionTag string, responseMeta *rcrt.ResponseMeta) error {
    
    if !s.shouldGenerate(agentID) {
        return nil
    }
    
    // 1. Get topics from agent-side tagging + embedding match
    topics := s.identifyTopics(ctx, tenantID, agentID, responseMeta)
    
    // 2. For each topic, find or create memory node
    for _, topic := range topics {
        node := s.findOrCreateMemoryNode(ctx, tenantID, agentID, topic)
        
        // 3. Add source breadcrumbs from recent exchange
        s.addSourceBreadcrumbs(ctx, node, sessionTag)
        
        // 4. Regenerate R0-R3 layers (single LLM call)
        s.regenerateLayers(ctx, tenantID, node)
        
        // 5. Check if parent needs cascade update
        s.cascadeIfNeeded(ctx, tenantID, node)
    }
    
    s.recordUpdate(agentID)
    return nil
}
```

**Rate limiting:** Per-topic rate limit of 60 seconds (configurable). Topics that change frequently get batched.

---

## Phase 3: Multi-Layer Generation (Storyteller Rewrite)

### The Single-Call Pattern

One LLM call produces all layers for a topic node. This replaces the old single-story generation.

**New prompt template:**

```
You are updating a memory node for an AI agent's topic-based memory system.

TOPIC: {{topic_label}}
EXISTING LAYERS:
  R1 (skeleton): {{existing_R1}}
  R2 (summary):  {{existing_R2}}
  R3 (detailed): {{existing_R3}}

NEW SOURCE MATERIAL:
{{new_exchanges}}

Generate updated layers. Each layer MUST be a narrative (not keywords or JSON).
Preserve important information. Incorporate new learnings. Note causality and decisions.

R0_TAG: (3-5 word topic label)
R1_SKELETON: (1 sentence, ~25 tokens)
R2_SUMMARY: (key points with reasoning, ~100 tokens)
R3_DETAILED: (full narrative with decisions and rationale, ~400 tokens)
```

**Model:** Storyteller's configured model (currently `anthropic/claude-haiku-4.5`). Cheap, fast, sub-second.

### Cascade Logic

When a node's R1 changes, trigger parent regeneration:

```go
func (s *Service) cascadeIfNeeded(ctx context.Context, tenantID uuid.UUID, node *MemoryNodeContent) {
    if node.ParentTopic == "" {
        return
    }
    if node.previousR1 == node.R1 {
        return
    }
    s.regenerateParentFromChildren(ctx, tenantID, node.ParentTopic)
}
```

Parent regeneration only uses children's R1 layers (one sentence each), so the parent LLM call is very cheap.

---

## Phase 4: LOD Renderer (Context Builder Rewrite)

This replaces `FormatL18ContextForLLM()`, `selectWithCoverageAndStreak()`, `scoreAcrossDimensions()`, and the entire old scoring pipeline in [internal/context/builder.go](internal/context/builder.go).

### Core Method: `renderLODContext()`

The entire scoring pipeline collapses into: compute position -> generate viewpoints -> FAISS distances -> resolution mapping -> budget fit -> compose.

```go
func (b *Builder) renderLODContext(
    ctx context.Context,
    trigger *rcrt.Breadcrumb,
    agent *rcrt.AgentDefinition,
    tokenBudget int,
    previousPosition []float32,
    currentTurn int,
) (string, []float32, *LODTraceData, error) {

    // 1. Load ALL memory nodes for this agent
    nodes := b.loadMemoryNodes(ctx, trigger.TenantID, agent.AgentID)

    // 2. Gather reference embeddings for player position
    goalEmbs := b.loadActiveGoalEmbeddings(ctx, trigger.TenantID, trigger.CreatedBy)
    taskEmbs := b.loadActiveTaskEmbeddings(ctx, trigger.TenantID, trigger.CreatedBy)
    convCentroid := b.computeConversationCentroid(ctx, trigger)
    causalGravity := b.computeCausalGravity(nodes, previousPosition)

    // 3. Compute player position (weighted blend + momentum)
    playerPos := b.computePlayerPosition(
        trigger.Embedding, goalEmbs, taskEmbs, convCentroid,
        causalGravity, previousPosition, agent.LODConfig,
    )

    // 4. Generate 18 orthogonal viewpoints via L18 array
    viewpoints := b.generateViewpoints(playerPos, agent.LODConfig)

    // 5. FAISS batch query: distances from 18 viewpoints to all nodes
    distanceMatrix := b.faissBatchSearch(ctx, trigger.TenantID, viewpoints, len(nodes))

    // 6. For each node: resolution = f(min distance across viewpoints)
    assignments := b.assignResolutions(nodes, distanceMatrix, agent.LODConfig.Thresholds)

    // 7. Fit to token budget (demote/promote)
    assignments = b.fitLODBudget(assignments, tokenBudget)

    // 8. Build trace data
    traceData := b.buildLODTrace(playerPos, viewpoints, assignments, distanceMatrix, tokenBudget)

    // 9. Compose mixed-resolution context
    return b.composeLODContext(assignments), playerPos, traceData, nil
}
```

### Token Budget Fitting

Same algorithm as before -- works on distance-assigned resolutions:

```go
func (b *Builder) fitLODBudget(assignments []ResolutionAssignment, budget int) []ResolutionAssignment {
    totalTokens := sumTokens(assignments)

    // Over budget: demote most-distant nodes (lowest resolution value = most distant)
    // one level at a time, starting with furthest node above R0
    for totalTokens > budget {
        worst := findMostDistantAboveR0(assignments)
        worst.Resolution--
        totalTokens = sumTokens(assignments)
    }

    // Under budget: promote closest non-R4 nodes
    for {
        best := findClosestBelowR4(assignments)
        promotionCost := best.tokenCostAtLevel(best.Resolution + 1) - best.currentTokenCost()
        if totalTokens + promotionCost > budget {
            break
        }
        best.Resolution++
        totalTokens += promotionCost
    }

    return assignments
}
```

### Composition Format

The rendered output reads as a mixed-resolution narrative:

```
## Memory Context

### Active Focus
[R3/R4 content for high-relevance topics -- full narrative detail]

### Related Context
[R2 content for medium-relevance topics -- key points]

### Background Awareness
[R1 content -- one-sentence summaries, grouped]

### Peripheral
[R0 content -- topic existence tags, comma-separated list]
```

The agent can say "I recall we discussed {R0 topic} but I don't have the details in focus."

---

## Phase 5: Context Builder Integration

In `BuildL18Packet()` ([internal/context/builder.go](internal/context/builder.go)):

LOD is the only path. The old `FormatL18ContextForLLM()` selection-based rendering is removed.

```go
// LOD rendering -- the primary and only context path
lodContext, lodStreaks, lodTrace, err := b.renderLODContext(ctx, trigger, agent,
    budgetTracker.RemainingForComponent(ComponentL18Context),
    previousStreaks, turnCount)
if err != nil {
    return nil, nil, nil, nil, fmt.Errorf("LOD rendering failed: %w", err)
}
packet.Input.UserContext += lodContext
```

The rest of `BuildL18Packet()` is preserved: conversation routing, capability loading, goal loading, action population, temporal context. LOD only replaces the `UserContext` rendering -- the part that was previously handled by `selectWithCoverageAndStreak()` + `FormatL18ContextForLLM()`.

---

## Phase 6: LOD Trace UI

The current trace UI ([dashboard/src/components/ops/ContextTraceDetail.tsx](dashboard/src/components/ops/ContextTraceDetail.tsx)) visualizes L18 chunk selection with:

- 6x3 L18 grid showing which of 18 rows are filled
- Dimension breakdown bars (candidates vs selected per dimension)
- Budget segmented bar chart
- Selected items table with score breakdowns

This is replaced with a LOD-native visualization.

### LOD Trace Data Structure

New `LODTraceData` stored in trace breadcrumb content:

```go
type LODTraceData struct {
    // Summary
    TriggerID          string
    AgentID            string
    SessionID          string
    Timestamp          string
    AssemblyDurationMs int64

    // Player state
    PlayerPosition     []float32            // 2560-dim (stored as reduced UMAP 2D for trace UI)
    PlayerPosition2D   [2]float64           // Pre-computed UMAP projection for visualization
    PreviousPosition2D [2]float64           // Previous turn's position (for movement vector)
    MomentumApplied    float64              // How much previous position influenced current
    FactorContributions map[string]float64  // Which factor pulled the position where

    // Viewpoints
    ViewpointCount     int
    Viewpoints2D       [][2]float64         // 18 viewpoint positions in UMAP space

    // Memory field state
    TotalNodes         int
    NodesByResolution  map[int]int          // R0:45, R1:12, R2:5, R3:2, R4:0

    // Per-node assignments
    Nodes []LODTraceNode

    // Budget fitting
    TokenBudget        int
    TokensUsed         int
    Promotions         []BudgetAdjustment
    Demotions          []BudgetAdjustment

    // Budget breakdown
    BudgetStats        *ContextBudgetStats
}

type LODTraceNode struct {
    NodeID             string
    TopicLabel         string
    Position2D         [2]float64           // UMAP projection of node embedding
    MinDistance         float64              // Closest viewpoint distance
    ClosestViewpoint   int                  // Which of the 18 viewpoints was closest
    AssignedResolution int                  // 0-4 (after budget fitting)
    InitialResolution  int                  // Before budget fitting
    TokenCost          int
    SourceCount        int
    LastUpdated        string
}

type BudgetAdjustment struct {
    NodeID     string
    TopicLabel string
    From       int
    To         int
    Reason     string  // "over_budget" or "under_budget"
    TokenDelta int
}
```

The UMAP 2D projections are pre-computed during trace generation so the frontend doesn't need to run dimensionality reduction. The FAISS service can provide a cached UMAP projection via a new `/project` endpoint.

### LOD Trace UI Components

**Replacing the current `ContextTraceDetail.tsx` sections:**

#### Section 1: Semantic Space Map (the headline visualization)

A 2D scatter plot (UMAP projection) showing the agent's attention moving through semantic space:

- **Memory nodes** as circles, sized by token cost, colored by resolution level (R3=warm red, R2=orange, R1=yellow, R0=cool gray)
- **Player position** as a bright marker (the agent's current point of attention)
- **18 viewpoints** as smaller markers around the player (the L18 frustum)
- **Movement vector** -- arrow from previous turn's position to current position (shows how attention shifted)
- **Distance rings** -- concentric circles from player position showing R3/R2/R1/R0 threshold boundaries
- Hovering a node shows its topic label, resolution, distance, closest viewpoint
- Clicking a node shows its full R0-R3 layer text

When comparing traces across turns, you literally see the player dot moving through the node field, with nodes lighting up and dimming as the agent's attention sweeps through semantic space.

#### Section 2: Resolution Distribution

A stacked bar or donut chart showing the resolution pyramid:

- How many nodes at each level (R0: 45, R1: 12, R2: 5, R3: 2)
- Token budget allocation per level (R0: 225, R1: 300, R2: 525, R3: 820)
- A healthy LOD rendering shows a pyramid shape (many R0, few R3)

#### Section 3: Budget Fitting Waterfall

A waterfall chart showing the budget fitting process:

1. Initial assignments (before fitting) -- total tokens
2. Each demotion step -- which node dropped, how many tokens saved
3. Each promotion step -- which node gained, how many tokens spent
4. Final budget utilization

#### Section 4: Factor Contribution Breakdown

Shows how each factor (semantic, goal, task, conversation, causal) contributed to the player position. Visualized as a radial/spider chart showing the pull direction and magnitude of each factor. This makes it clear when a goal is pulling attention away from the conversation, or when causal links are surfacing an otherwise-distant topic.

#### Section 5: Node Detail Table

All memory nodes in a sortable, filterable table:

- Columns: topic label, resolution (R0-R4), initial vs final resolution, min distance, closest viewpoint, token cost, source count, last updated
- Expandable rows: show R0-R3 layer text, source breadcrumb IDs, distance to all 18 viewpoints
- Filter by resolution level, sort by any column

#### Section 6: LLM Prompt / Response (full mode only)

Same as current -- shows the assembled system prompt, messages array, and tool definitions. The `UserContext` section visually highlights the mixed-resolution output with color-coded resolution levels.

### Files Changed for Trace UI

- [dashboard/src/components/ops/ContextTraceDetail.tsx](dashboard/src/components/ops/ContextTraceDetail.tsx) -- Complete rewrite with LOD sections
- [dashboard/src/components/ops/ContextTraceList.tsx](dashboard/src/components/ops/ContextTraceList.tsx) -- Update summary cards (L18 rows filled -> resolution distribution, etc.)
- [dashboard/src/lib/api-client.ts](dashboard/src/lib/api-client.ts) -- Update types for LOD trace data
- [cmd/api-gateway/main.go](cmd/api-gateway/main.go) -- Update trace endpoints for LOD data shape

---

## Files Changed Summary


| File                                                  | Change                                                                                                                                                                                                                                                                               |
| ----------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `pkg/rcrt/types.go`                                   | Replace `L18ContextConfig` with `LODConfig` (factor weights, momentum, thresholds). Add `MemoryNodeContent`, `PlayerPosition`, `ViewpointSet`, `ResolutionAssignment`, `LODTraceData`, `LODTraceNode`, `BudgetAdjustment`. Remove legacy scoring types.                              |
| `pkg/rcrt/tags.go`                                    | Add `interpret:memory-node`, `memory-topic:*`, `parent-topic:*`, `resolution-ready`                                                                                                                                                                                                  |
| `internal/storyteller/storyteller.go`                 | Rewrite for LOD: `identifyTopics()`, `findOrCreateMemoryNode()`, `regenerateLayers()`, `cascadeIfNeeded()`. Remove flat story generation.                                                                                                                                            |
| `internal/storyteller/prompts.go`                     | New: `GetLayerGenerationPrompt()`. Remove old story prompts.                                                                                                                                                                                                                         |
| `internal/context/builder.go`                         | New: `computePlayerPosition()`, `generateViewpoints()`, `renderLODContext()`, `fitLODBudget()`, `composeLODContext()`, `buildLODTrace()`. Remove: `scoreAcrossDimensions()`, `classifyItemL18()`, `selectWithCoverageAndStreak()`, `FormatL18ContextForLLM()`, old scoring pipeline. |
| `internal/context/budget.go`                          | LOD-aware budget component                                                                                                                                                                                                                                                           |
| `faiss-service/main.py`                               | New `/batch-search` endpoint for 18-viewpoint query. New `/project` endpoint for UMAP 2D projections (for trace UI).                                                                                                                                                                 |
| `cmd/context-builder/main.go`                         | Wire LOD renderer as only path. Store + load player position between turns.                                                                                                                                                                                                          |
| `cmd/storyteller/main.go`                             | Handle LOD topic events                                                                                                                                                                                                                                                              |
| `cmd/api-gateway/main.go`                             | Update trace endpoints for LOD data shape                                                                                                                                                                                                                                            |
| `dashboard/src/components/ops/ContextTraceDetail.tsx` | Complete rewrite: semantic space map (UMAP scatter + player + viewpoints + distance rings), resolution distribution, budget waterfall, factor contribution spider chart, node detail table                                                                                           |
| `dashboard/src/components/ops/ContextTraceList.tsx`   | Update summary cards for LOD metrics (resolution distribution, player position delta, etc.)                                                                                                                                                                                          |
| `dashboard/src/lib/api-client.ts`                     | Update types for LOD trace data                                                                                                                                                                                                                                                      |
| `bootstrap/`                                          | All agent definitions with LOD-native `context_config` (factor weights, thresholds, momentum)                                                                                                                                                                                        |


**No database migrations.** No new tables. No schema changes. Breadcrumbs handle everything.