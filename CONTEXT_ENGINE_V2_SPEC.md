# RCRT Context Engine v2 Specification

## L18 Viewpoint Diversity + Level-of-Detail Allocation

**Status:** Reference implementation tested, ready for Go port  
**Date:** 22 February 2026  
**Reference implementation:** `kv-engine/src/lod/` (Python)  
**Test harness:** `kv-engine/tests/pa_scenarios.py`, `kv-engine/tests/pa_tuning.py`

---

## 1. Summary

This document specifies a redesigned context assembly pipeline for RCRT's Context Builder service. It replaces the current 7-factor discrete L18 classification + row-matching system with a continuous embedding-space approach that uses L18 to generate diverse viewpoints rather than classify items.

The redesign was validated over 27 automated tuning rounds across 15 realistic PA scenarios with 28 memory nodes, achieving 86-93% topic coverage.

---

## 2. Current System vs. Proposed Redesign

### Candidate Retrieval

| Aspect | Current (Go) | Proposed |
|--------|-------------|----------|
| **Method** | 4 separate tag-based Postgres queries (conversation, goal, task, semantic) | Single FAISS vector search returning top-K candidates across all scopes |
| **Network hops** | 4 DB queries + 1 FAISS service call + 1 Embedder service call | 1 in-process FAISS search + 1 embedding call (batched) |
| **Candidate pool** | Union of 4 dimension results (typically 40 items) | Top 100 nearest vectors |
| **Goal/task resolution** | Tag query: `interpret:user-goal, goal-status:active` | RCRT resolves goal/task IDs via tags, passes them as `goal_topic_ids` / `task_topic_ids` |

### Scoring

| Aspect | Current (Go) | Proposed |
|--------|-------------|----------|
| **Factors** | 7 (source type, conversation, task, goal, semantic, content type, recency) | 4 (query, goal, task, conversation) |
| **Score type** | Discrete: each factor bucketed into 0/1/2 levels | Continuous: cosine distance in embedding space |
| **L18 usage** | Classify each item into 7-factor profile, match to 18 rows, fill rows | Generate 18 viewpoints in embedding space, take min-distance per item |
| **Recency** | Separate factor with 3 time-based levels | Distance modifier: multiply distance by 0.85 (<1h) or 0.93 (<24h) |
| **Streak bonus** | Per-item counter persisted across turns | Player position momentum: blend previous position vector at 15% |

### Budget and Allocation

| Aspect | Current (Go) | Proposed |
|--------|-------------|----------|
| **Budget unit** | Token count (items fit or don't) | Token count with continuous position allocation per item |
| **Allocation curve** | Binary: item is included or excluded | Exponential decay: `positions = max_positions * exp(-distance * decay_factor)` |
| **Cutoff** | L18 Phase 1 fills rows, Phase 2 fills by score | Hard cutoff: sort by distance, fill budget closest-first, rest vanish |
| **Per-item resolution** | Full item content | Truncated: first N tokens of seed, where N is the allocated position count |

### Prompt Formatting

| Aspect | Current (Go) | Proposed |
|--------|-------------|----------|
| **Grouping** | Knowledge -> Goals -> Conversation, sub-grouped by recency | Content type: Goals -> Tasks -> Calendar -> Emails -> Tool Results -> Conversations -> Knowledge |
| **Pinned items** | No concept | RCRT-resolved active goals/tasks get full resolution, bypass LOD, deducted from budget first |
| **Conversation centroid** | Not used | Embed recent turns, blend centroid into player position for multi-turn coherence |

### New Capabilities (Not in Current System)

- **Recency boost**: 2-line distance modifier replaces entire recency factor
- **Conversation centroid**: Recent turn embeddings averaged and blended into player position
- **Momentum**: Previous player position returned in trace, passed back next turn, blended at configurable rate
- **Pinned items**: RCRT can pin memory IDs that bypass LOD and get full resolution
- **Content-type metadata**: Each breadcrumb carries `content_type` (calendar, email, task, goal, conversation, tool_result, knowledge) for prompt grouping
- **Tunable recency boost**: Configurable multipliers for <1h and <24h age bands

---

## 3. Algorithms

### 3.1 Player Position

The player position is a point in embedding space representing "where the user's attention is right now." It's a weighted blend of available signal sources.

**Inputs:**
- `query_embedding` (required): Embedding of the current user query
- `goal_embeddings` (optional): Embeddings of active goals, averaged to centroid
- `task_embeddings` (optional): Embeddings of pending tasks, averaged to centroid
- `conversation_centroid` (optional): Average embedding of recent conversation turns
- `previous_position` (optional): Player position from the previous turn

**Weights** (configurable per agent):
```
query:        0.45   -- what the user just said
goal:         0.20   -- what the user is trying to achieve
task:         0.15   -- what's pending
conversation: 0.20   -- what we've been talking about
```

**Algorithm:**
```
1. Collect available components (skip any that are None)
2. Re-normalise weights so they sum to 1.0 across available components
3. Blend: position = sum(component * normalised_weight)
4. Apply momentum: position = (1 - momentum) * position + momentum * previous_position
5. Normalise to unit vector
```

**Momentum**: Controls how much the previous turn's "attention area" carries forward. Set to 0.15 by default. RCRT passes the previous player_position back from the trace of the last call. Decays naturally because each new query shifts the position.

### 3.2 L18 Viewpoint Generation

The Taguchi L18(2^1 x 3^7) orthogonal array generates 18 distinct viewpoints by modulating the 4 factor weights.

**L18 Array** (18 rows x 8 columns, columns 1-4 used):

```
Row  Col1  Col2  Col3  Col4   (conversation, task, goal, query)
 1     0     0     0     0
 2     0     1     1     1
 3     0     2     2     2
 4     1     0     0     1
 5     1     1     1     2
 6     1     2     2     0
 7     2     0     1     0
 8     2     1     2     1
 9     2     2     0     2
10     0     0     2     1
11     0     1     0     2
12     0     2     1     0
13     1     0     1     2
14     1     1     2     0
15     1     2     0     1
16     2     0     2     2
17     2     1     0     0
18     2     2     1     1
```

**Level multipliers:**
```
Level 0 = 0.1x  (suppress this factor)
Level 1 = 1.0x  (normal weight)
Level 2 = 2.0x  (amplify this factor)
```

**Algorithm:**
```
For each of the 18 L18 rows:
  1. For each factor (conversation, task, goal, query):
     modulated_weight = base_weight * LEVEL_MULTIPLIERS[row[column]]
  2. Compute a player position using the modulated weights
     (same algorithm as 3.1, but with different weights)
  3. This position IS the viewpoint
```

**Result:** 18 unit vectors in embedding space, each "looking" in a different direction based on which factors are amplified or suppressed. A viewpoint with goal=2.0x and query=0.1x looks toward goal-relevant nodes regardless of query similarity.

### 3.3 LOD Allocation

For each candidate node, compute its relevance across all 18 viewpoints, apply recency boost, filter by threshold, then allocate a continuous token budget.

**Pipeline:**
```
For each candidate node with embedding:
  1. min_distance = min(cosine_distance(viewpoint, node) for all 18 viewpoints)
  2. Apply recency boost:
     if age < 1 hour:  min_distance *= 0.85
     if age < 24 hours: min_distance *= 0.93
  3. Filter: if min_distance > relevance_threshold (0.7): skip
  4. Allocate positions: positions = max_positions * exp(-min_distance * decay_factor)
  5. Cap: positions = min(positions, node.seed_tokens, max_positions_per_node)
  6. Skip if positions < 5
```

**Cosine distance:** `1.0 - dot(a, b) / (norm(a) * norm(b))`

Range: 0.0 (identical) to 2.0 (opposite). In practice, most distances fall in 0.1-0.8.

### 3.4 Budget Fitting

After LOD allocation, fit the results into a hard token budget.

```
1. Sort all allocations by distance (closest first)
2. Walk through sorted list:
   a. positions = min(allocated_positions, seed_tokens, max_per_node, remaining_budget)
   b. If positions < 5: skip
   c. Add to result, subtract from remaining budget
   d. If remaining budget <= 0: stop (everything else is dropped)
```

**Pinned items** (from RCRT's active goals/tasks) are deducted from the budget BEFORE LOD runs. They get full resolution (all seed tokens).

### 3.5 Prompt Assembly

Group selected items by content type, truncate each to its allocated position count, format as structured text.

**Content type ordering:**
1. Goals
2. Tasks
3. Calendar
4. Emails
5. Tool Results
6. Conversations
7. Knowledge

**Format:**
```
{personality_seed}

Goals:
- Goal Topic: {first N tokens of seed}

Tasks:
- Urgent Tasks: {first N tokens of seed}
- High Priority Tasks: {first N tokens of seed}

Calendar:
- Today Morning: {first N tokens of seed}

Emails:
- From HR: {first N tokens of seed}

[conversation turns as separate messages]

[user query]
```

Within each content type group, items are sorted by position allocation (most tokens first).

---

## 4. Configuration Parameters

All parameters are per-agent, passed via the agent's context config.

### LOD Config

| Parameter | Default | Description |
|-----------|---------|-------------|
| `relevance_threshold` | 0.7 | Max cosine distance before a node is invisible. Higher = more permissive. |
| `decay_factor` | 2.5 | Steepness of distance-to-positions curve. Higher = fewer tokens for distant nodes. |
| `max_positions_per_node` | 500 | Hard cap on tokens allocated to any single node. |
| `recency_boost_1h` | 0.85 | Distance multiplier for nodes created within the last hour. |
| `recency_boost_24h` | 0.93 | Distance multiplier for nodes created within the last 24 hours. |
| `momentum_factor` | 0.15 | Blend rate with previous player position (0.0 = no momentum). |

### Weight Profiles (Per-Agent Examples)

| Agent Type | query | goal | task | conversation |
|------------|-------|------|------|--------------|
| **Chat** (default) | 0.45 | 0.20 | 0.15 | 0.20 |
| **PA Coordinator** | 0.30 | 0.35 | 0.20 | 0.15 |
| **Knowledge Agent** | 0.55 | 0.10 | 0.10 | 0.25 |
| **Specialist** | 0.50 | 0.10 | 0.30 | 0.10 |

### Budget

| Parameter | Default | Description |
|-----------|---------|-------------|
| `position_budget` | 8192 | Total token budget for all memory context. |

---

## 5. Integration with RCRT

### What RCRT Provides to the Context Engine

| Input | Source | Description |
|-------|--------|-------------|
| `query` | User message breadcrumb | The user's current message |
| `conversation_turns` | Recent session breadcrumbs | Last 6 turns for conversation centroid + hot buffer |
| `goal_topic_ids` | Tag query: `interpret:user-goal, goal-status:active` | Active goals resolved by RCRT |
| `task_topic_ids` | Tag query: `interpret:goal-task, task-status:pending` | Pending tasks resolved by RCRT |
| `pinned_memory_ids` | Agent config / RCRT logic | Breadcrumb IDs that must be in context |
| `previous_player_position` | Previous response trace | Player position from last turn (for momentum) |
| `agent_config` | Agent definition breadcrumb | Personality seed, weights, LOD config |
| `scope` | Auth context | Platform/org/tenant/user for scope-filtered search |

### What the Context Engine Returns

| Output | Description |
|--------|-------------|
| `text` | LLM response (or tool calls) |
| `trace.player_position` | Computed player position (RCRT stores for next turn's momentum) |
| `trace.allocations` | Per-node: memory_id, topic, positions, distance, resolution_band |
| `trace.stage_timings_ms` | Per-stage latency for observability |
| `trace.memories_searched` | Number of FAISS candidates evaluated |
| `trace.total_positions_used` | Total tokens allocated to memory context |

### Breadcrumb Metadata

Each breadcrumb written to the memory field should include:

| Field | Values | Purpose |
|-------|--------|---------|
| `content_type` | calendar, email, task, goal, conversation, tool_result, knowledge | Prompt formatting group |
| `source_type` | user, agent, system | Provenance (informational) |

These map from RCRT tags: `interpret:user-goal` -> `content_type="goal"`, `llm-section:conversation` -> `content_type="conversation"`, etc.

---

## 6. Test Results

### Test Setup

- **Model**: Qwen3-8B AWQ Marlin on vLLM (L4 GPU)
- **Embeddings**: Qwen3-4B on Vertex AI (2560 dimensions)
- **Memory nodes**: 28 (profile, 5 calendar, 3 tasks, 5 conversations, 4 emails, 4 tool results, 3 knowledge, 3 Google Workspace docs, 1 Meet notes)
- **Scenarios**: 15 (morning briefing, meeting prep, priority reasoning, proactive surfacing, status overview, multi-turn T1+T2, draft Slack, decision support, board deck status, vendor comparison, draft email, meeting link lookup, sprint retro cross-reference, end-of-day summary)
- **Tuning rounds**: 27 automated rounds sweeping personality, threshold, decay, temperature, budget, recency, and weight parameters

### Optimal Configuration Found

```
personality:        "precise" (cite exact numbers, percentages, version numbers)
relevance_threshold: 0.7
decay_factor:        2.5
temperature:         0.1
position_budget:     8192
recency_boost_1h:    0.85
recency_boost_24h:   0.93
weights:             {query: 0.45, goal: 0.20, task: 0.15, conversation: 0.20}
momentum_factor:     0.15
```

### Per-Scenario Results (27-Round Averages)

| Scenario | Avg | Best | Tests |
|----------|-----|------|-------|
| Vendor Comparison | 100% | 100% | Google Sheets recall + contextual vendor data |
| Meeting Link Lookup | 100% | 100% | Exact factual recall from calendar |
| Multi-Turn Turn 1 | 100% | 100% | Factual recall with specific numbers |
| End of Day Summary | 99% | 100% | Temporal reasoning: tonight + tomorrow |
| Meeting Prep | 98% | 100% | Cross-reference 5+ sources for Diana meeting |
| Board Deck Status | 97% | 100% | Google Slides + Drive activity synthesis |
| Status Overview | 94% | 100% | Comprehensive task status with states |
| Sprint Retro | 92% | 100% | Cross-reference template + standup + history |
| Decision Support | 85% | 100% | Email + vendor context for DataMesh renewal |
| Proactive Surfacing | 83% | 100% | Non-obvious overdue items (dentist, birthday) |
| Draft Email | 81% | 100% | Technical email with specific version numbers |
| Multi-Turn Turn 2 | 77% | 100% | Calendar-aware follow-up in conversation |
| Draft Slack Message | 76% | 100% | Specific numbers (4.2%, tonight deadline) |
| Morning Briefing | 73% | 100% | Synthesis across calendar + tasks + emails |
| Priority Reasoning | 32% | 67% | Inference chain: standup -> Raj -> prep |

**Overall: 86-93% topic coverage (best single run: 93%)**

### Parameter Sensitivity

| Parameter | Finding |
|-----------|---------|
| **Personality seed** | Biggest lever. "Precise" (cite exact numbers) >> "concise" >> "structured" (numbered rules kill proactive surfacing) |
| **Temperature** | 0.0-0.1 optimal. 0.2 degrades precision. |
| **Threshold** | 0.7 optimal. 0.6 too restrictive, 0.75 roughly equal |
| **Decay** | 2.5-3.5 all perform similarly. Higher = fewer tokens per node |
| **Budget** | 8192 optimal. 4096 too small, 12288 doesn't help |
| **Weights** | Default profile works well. Goal-heavy helps coordinator agents |

---

## 7. Self-Hosted Inference Tier

Independent of the context engine redesign, the experiment validated self-hosted GPU inference as an RCRT model tier.

### Architecture

Add a `kv-engine` (or `self-hosted`) tier to the Packet Transformer alongside OpenRouter:

| Tier | Model | Use Case | Cost |
|------|-------|----------|------|
| **self-hosted** | Qwen3-8B AWQ on vLLM (L4) | 80% of queries: recall, synthesis, drafts, routing | Fixed ~$750/mo |
| **haiku** | Claude Haiku 4.5 (OpenRouter) | Fast external: summaries, simple reasoning | $0.80/$4 per M tokens |
| **sonnet** | Claude Sonnet 4.6 (OpenRouter) | Complex: planning, multi-step reasoning | $3/$15 per M tokens |
| **opus** | Claude Opus 4.6 (OpenRouter) | Heavy: tool creation, agent creation | $15/$75 per M tokens |

Routing is determined by the agent's `engine_config` in its definition breadcrumb. No runtime classification needed. The context assembly (L18 viewpoints, LOD, prompt formatting) is identical regardless of which model handles inference.

### vLLM Configuration

```
--model Qwen/Qwen3-8B-AWQ
--quantization awq_marlin
--max-model-len 16384
--enable-prefix-caching
--gpu-memory-utilization 0.90
```

`--enable-prefix-caching` gives automatic KV cache reuse for shared prompt prefixes across consecutive requests from the same user, without any explicit warmup or cache management.

---

## 8. Migration Path

### Phase 1: Port L18v2 to Go Context Builder

Replace the scoring and selection logic in `internal/context/builder.go`:
- Replace `classifyItemL18()` + `matchesL18Row()` with viewpoint generation + min-distance
- Replace item-count budget with token-based LOD allocation
- Add recency boost to distance scoring
- Add conversation centroid computation
- Add player position momentum (store in context breadcrumb, pass back next turn)
- Add pinned items support

### Phase 2: Add Content-Type Prompt Formatting

Update `FormatL18ContextForLLM()`:
- Group by content type instead of (or in addition to) current Knowledge/Goals/Conversation grouping
- Truncate each item to its allocated position count
- Support new content types: calendar, email, tool_result

### Phase 3: Add Self-Hosted Inference Tier

Add vLLM as a model option in the Packet Transformer:
- New engine type: `self-hosted` alongside `openrouter`
- OpenAI-compatible API (same format as OpenRouter)
- Agent definition determines routing
- Enable vLLM prefix caching for automatic cache reuse

### Phase 4: Embed FAISS In-Process

Move FAISS from a separate Cloud Run service to in-process within the Context Builder:
- Eliminates a network hop per request
- Load FAISS index from breadcrumb embeddings on startup
- Update incrementally on breadcrumb events
- Scope-partitioned indexes for tenant isolation
