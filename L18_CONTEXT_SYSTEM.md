# L18 Orthogonal Array Context System

## Overview

The L18 Context System is a novel approach to context assembly that uses **Taguchi's L18 orthogonal array** from Design of Experiments (DoE) to ensure balanced, diverse context selection. Instead of simple windowing or session boundaries, it treats context selection as a multi-factor optimization problem.

This document explains the principles, architecture, and behavior of the system.

---

## The Problem: Session Tyranny

Traditional chatbot context systems use **sessions as gatekeepers**:

```
Session A ──► [Only sees Context from Session A]
Session B ──► [Only sees Context from Session B]
```

This creates several problems:

1. **Goals are invisible** - A goal created in one session is invisible in another
2. **Tasks get lost** - Task context doesn't carry across sessions
3. **Knowledge is siloed** - Relevant knowledge from past interactions is locked away
4. **Context window waste** - Recent but irrelevant items dominate, pushing out important context

---

## The Solution: Sessions as Dimensions

The L18 system treats sessions as **one dimension among many**, not a gatekeeper:

```
                    ┌─────────────────┐
                    │  L18 Selection  │
                    └────────┬────────┘
                             │
        ┌────────────────────┼────────────────────┐
        │                    │                    │
        ▼                    ▼                    ▼
┌───────────────┐   ┌───────────────┐   ┌───────────────┐
│  Conversation │   │     Goals     │   │   Semantic    │
│   Dimension   │   │   Dimension   │   │   Dimension   │
│ (Session-scoped)  │ (User-scoped) │   │(Tenant-scoped)│
└───────────────┘   └───────────────┘   └───────────────┘
```

**Key Insight**: Sessions provide **conversational coherence** (recent messages in this session are weighted higher), but they don't **block** access to goals, tasks, or semantically relevant knowledge from other contexts.

---

## Why Orthogonal Arrays?

### The Bias Problem

Simple scoring algorithms tend to be biased:

- **Recency bias**: Recent items always win, even if irrelevant
- **Dimension dominance**: High scores in one dimension overshadow others
- **Coverage gaps**: Some factor combinations are never represented

### The Orthogonal Array Solution

An orthogonal array is a mathematical structure that guarantees **balanced coverage** across all factor combinations. The L18 array specifically:

- Has **18 rows** representing 18 distinct factor combinations
- Covers **8 factors** (1 binary, 7 three-level)
- Guarantees **pairwise coverage** - every pair of factor levels appears equally often
- Ensures **no bias** - selection is balanced across all dimensions

### Statistical Foundation

The L18 (2¹ × 3⁷) orthogonal array was developed by Genichi Taguchi for industrial quality control. It allows testing 8 factors in only 18 runs instead of 2×3⁷ = 4,374 full factorial runs, while maintaining statistical validity.

We apply this same principle to context selection: instead of exhaustively evaluating all possible context combinations, we select items that cover the 18 key factor profiles.

---

## The 7 Factors

Each context item is classified across 7 factors:

### Factor 1: Source Type (2 levels)
- **Level 0**: User-created (messages, goals set by user)
- **Level 1**: Agent/System-created (responses, observations, tool results)

### Factor 2: Conversation Score (3 levels)
How relevant is this item to the current conversation?
- **Level 0 (Low)**: Score < 0.33
- **Level 1 (Medium)**: Score 0.33-0.66
- **Level 2 (High)**: Score > 0.66

### Factor 3: Task Score (3 levels)
How related is this item to active tasks?
- Same scoring thresholds as above

### Factor 4: Goal Score (3 levels)
How aligned is this item with user goals?
- Same scoring thresholds as above

### Factor 5: Semantic Score (3 levels)
How semantically similar is this to the trigger?
- Based on embedding cosine similarity

### Factor 6: Content Type (3 levels)
What kind of content is this?
- **Level 0**: Conversation (messages, responses)
- **Level 1**: Knowledge (facts, documentation, capabilities)
- **Level 2**: Goal/Plan (user objectives, tasks, plans)

### Factor 7: Recency (3 levels)
How old is this item?
- **Level 0 (Old)**: > 24 hours
- **Level 1 (Medium)**: 1-24 hours
- **Level 2 (Recent)**: < 1 hour

---

## The L18 Array

The actual L18 orthogonal array used in selection:

```
Row | Source | Conv | Task | Goal | Sem | Content | Recency
----|--------|------|------|------|-----|---------|--------
  1 |   0    |  0   |  0   |  0   |  0  |    0    |   0
  2 |   0    |  0   |  1   |  1   |  1  |    1    |   1
  3 |   0    |  0   |  2   |  2   |  2  |    2    |   2
  4 |   0    |  1   |  0   |  0   |  1  |    1    |   2
  5 |   0    |  1   |  1   |  1   |  2  |    2    |   0
  6 |   0    |  1   |  2   |  2   |  0  |    0    |   1
  7 |   0    |  2   |  0   |  1   |  0  |    2    |   1
  8 |   0    |  2   |  1   |  2   |  1  |    0    |   2
  9 |   0    |  2   |  2   |  0   |  2  |    1    |   0
 10 |   1    |  0   |  0   |  2   |  2  |    1    |   0
 11 |   1    |  0   |  1   |  0   |  0  |    2    |   1
 12 |   1    |  0   |  2   |  1   |  1  |    0    |   2
 13 |   1    |  1   |  0   |  1   |  2  |    0    |   1
 14 |   1    |  1   |  1   |  2   |  0  |    1    |   2
 15 |   1    |  1   |  2   |  0   |  1  |    2    |   0
 16 |   1    |  2   |  0   |  2   |  1  |    2    |   1
 17 |   1    |  2   |  1   |  0   |  2  |    0    |   2
 18 |   1    |  2   |  2   |  1   |  0  |    1    |   0
```

Each row represents a unique combination of factor levels. The selection algorithm tries to fill each row with an item that best matches that profile.

---

## Dimension Scoping

Different dimensions query different scopes:

### Conversation Dimension - Session-Scoped
```go
Tags: ["conversation:X" OR "session:X", "llm-section:conversation"]
```
- Provides coherence within the current conversation
- "You just said X" needs session context
- Recent messages weighted by recency decay

### Goal Dimension - User-Scoped
```go
Tags: ["interpret:user-goal", "goal-status:active", "user:X"]
```
- All active goals for THIS USER
- Crosses session boundaries
- Goals persist until completed/cancelled

### Task Dimension - User-Scoped
```go
Tags: ["interpret:goal-task", "task-status:pending", "user:X"]
```
- All pending tasks for THIS USER
- Crosses session boundaries
- Tasks from any session are visible

### Semantic Dimension - Organization-Scoped (via FAISS)
```go
Method: faissSearchWithInheritance() - multi-tenant search
Scope: Platform tenant + all tenants in the same org
```
- Ignores ALL tag boundaries
- Finds "relevant by meaning" context
- **Searches across all workspaces in the org** for knowledge sharing
- Includes platform-scoped content (shared across all orgs)
- The "escape hatch" for unexpected relevance

---

## The Selection Algorithm

### Phase 1: L18 Coverage

For each of the 18 rows in the L18 array:
1. Find items whose factor profile matches the row
2. Select the best matching item (highest match score, then highest adjusted score)
3. Mark the item as used

This guarantees that context includes items across all 18 factor combinations.

### Phase 2: Score-Based Fill

If budget remains after L18 coverage:
1. Sort remaining items by adjusted score (includes streak bonus)
2. Fill remaining budget with highest-scoring unused items

### Streak Bonus

Items that have been selected in consecutive turns get a **momentum bonus**:

| Streak | Bonus |
|--------|-------|
| 0 | +0% |
| 1 | +5% |
| 2 | +10% |
| 3+ | +15% (capped) |

This creates persistent context through L18's streak system. Consistently relevant items naturally stay in context longer via score bonuses.

---

## Data Flow

```
┌─────────────────────────────────────────────────────────────┐
│                       TRIGGER                                │
│  (User message, scheduled event, tool result, etc.)         │
└─────────────────────────────────┬───────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────┐
│                  DIMENSION FETCHING                          │
│  ┌─────────────┐ ┌─────────────┐ ┌─────────────┐ ┌────────┐ │
│  │Conversation │ │    Goal     │ │    Task     │ │Semantic│ │
│  │  (Session)  │ │   (User)    │ │   (User)    │ │(Tenant)│ │
│  └──────┬──────┘ └──────┬──────┘ └──────┬──────┘ └───┬────┘ │
└─────────┼───────────────┼───────────────┼────────────┼──────┘
          │               │               │            │
          ▼               ▼               ▼            ▼
┌─────────────────────────────────────────────────────────────┐
│                  CROSS-DIMENSION SCORING                     │
│  Each item scored across ALL dimensions                      │
│  TotalScore = Σ(dimension_score × dimension_weight)          │
└─────────────────────────────────┬───────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────┐
│                   L18 CLASSIFICATION                         │
│  Each item classified into 7-factor profile                  │
│  Streak bonus applied to adjusted score                      │
└─────────────────────────────────┬───────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────┐
│                   L18 SELECTION                              │
│  Phase 1: Fill 18 L18 rows with best-matching items         │
│  Phase 2: Fill remaining budget by score                     │
└─────────────────────────────────┬───────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────┐
│                    FORMATTING                                │
│  Group by content type: Knowledge → Goals → Conversation     │
│  Sub-group conversation by recency: Recent → Earlier         │
└─────────────────────────────────┬───────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────┐
│                   CONTEXT PACKET                             │
│  Balanced, diverse context ready for LLM                     │
└─────────────────────────────────────────────────────────────┘
```

---

## Token Budget vs Item Count

The L18 system uses **token budget** instead of item count for context allocation. This aligns context selection with actual LLM constraints.

### Why Token Budget?

With item count budget (e.g., "20 items max"):
- A 50-token goal costs the same as a 500-token conversation
- Large items quickly fill the budget, starving small but important context
- Budget doesn't correlate with actual LLM context window

With token budget (e.g., "4000 tokens max"):
- Small items (goals, tasks) fit more easily
- Large items are naturally limited
- Budget directly maps to LLM capacity

### How It Works

```
Phase 1 (L18 Coverage): For each row:
  1. Find best matching item
  2. Check: tokens_used + item_tokens <= token_budget?
  3. If yes: add item, update tokens_used
  4. If no: skip (item doesn't fit)

Phase 2 (Score Fill): For remaining items by score:
  1. Check: would item fit in remaining budget?
  2. If yes: add it
  3. Continue until budget exhausted
```

### Token Estimation

Tokens are estimated using a simple heuristic:
```
tokens = len(content) / 4  // ~4 chars per token for English
```

This is approximate but sufficient for budget allocation.

---

## Per-Agent Configuration

Each agent can have its own L18 configuration, allowing different agents to have different attention profiles.

### Configuration in AgentDefinition

```json
{
  "agent_id": "pa-coordinator",
  "context_config": {
    "dimensions": [
      {"name": "goal", "weight": 0.35, "max_items": 10, "max_age_sec": 0},
      {"name": "task", "weight": 0.30, "max_items": 10, "max_age_sec": 604800},
      {"name": "conversation", "weight": 0.15, "max_items": 5, "max_age_sec": 86400},
      {"name": "semantic", "weight": 0.20, "max_items": 5, "max_age_sec": 2592000}
    ],
    "token_budget": 5000,
    "streak_bonus_multiplier": 0.05,
    "streak_bonus_cap": 0.15
  }
}
```

### Configuration Inheritance

The system supports a 3-level inheritance model:

```
Platform Agent (defaults)
    ↓ inherit/override
Org Agent (org-wide customization)
    ↓ inherit/override  
Tenant Story (tenant-specific tuning)
    ↓
Final Config Used by L18
```

1. **Platform level**: Base agent definitions with sensible defaults
2. **Org level**: Organization-wide customizations
3. **Tenant level**: Per-workspace tuning stored in story breadcrumb

### Story-Based Tuning

The storyteller can analyze context performance and recommend weight adjustments:

```json
// Story breadcrumb content
{
  "story_text": "Narrative memory...",
  "context_config_override": {
    "dimensions": [
      {"name": "goal", "weight": 0.30}
    ],
    "token_budget": 4500,
    "last_tuned": "2026-01-12T15:30:00Z",
    "tuning_confidence": 0.92,
    "tuning_reason": "Increased goal weight after goal amnesia events"
  }
}
```

This allows each tenant's usage patterns to inform their agent's attention profile.

---

## Why This Matters

### 1. Eliminates Session Tyranny
Goals and tasks are ALWAYS accessible regardless of which session the user is in.

### 2. Guarantees Diversity
The L18 array ensures no context type is ever completely excluded, even if it scores lower.

### 3. Enables Infinite Conversation
Topic shifts naturally decay old context (recency drops) while surfacing new relevant items (semantic similarity rises). No manual "context clearing" needed.

### 4. Deterministic Selection
Given the same inputs, produces the same outputs. No LLM variance in context assembly.

### 5. Tunable
Weights, thresholds, age limits, and budget are all configurable per agent or globally.

### 6. Observable
Streak tracking provides insight into what context is "sticking" and why.

---

## Implementation Reference

The L18 system is implemented in:

- **`internal/context/builder.go`** - Core implementation
  - `AssembleContextMultiDimensional()` - Main entry point
  - `fetchDimension()` - Dimension-specific queries
  - `scoreAcrossDimensions()` - Cross-dimension scoring
  - `selectWithCoverageAndStreak()` - L18 selection with streaks
  - `classifyItemL18()` - Factor classification
  - `FormatL18ContextForLLM()` - Output formatting

- **`cmd/context-builder/main.go`** - Service integration
  - Calls `BuildPacket()` for context assembly
  - Persists streaks in context breadcrumb

See [L18_TUNING_GUIDE.md](L18_TUNING_GUIDE.md) for configuration options.
