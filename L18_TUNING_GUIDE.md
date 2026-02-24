# L18 Context System Tuning Guide

This guide explains how to tune the L18 orthogonal array context system for different use cases and agent types.

---

## Quick Reference

| Parameter | Default | Location | Impact |
|-----------|---------|----------|--------|
| Token Budget | 4000 | `context_config.token_budget` | Max tokens in context |
| Conversation Weight | 0.4 | Dimension config | Importance of session context |
| Task Weight | 0.25 | Dimension config | Importance of task context |
| Semantic Weight | 0.2 | Dimension config | Importance of meaning similarity |
| Goal Weight | 0.15 | Dimension config | Importance of goal alignment |
| Streak Multiplier | 0.05 | `context_config.streak_bonus_multiplier` | Per-turn bonus |
| Streak Cap | 0.15 | `context_config.streak_bonus_cap` | Max momentum bonus (15%) |

---

## Configuration Inheritance

Configs are resolved in order, with later levels overriding earlier:

```
1. System Defaults (DefaultAgentContextConfig)
      ↓
2. Agent Definition (context_config field)
      ↓
3. Story Override (context_config_override in story breadcrumb)
      ↓
   Final Config
```

This allows:
- **Platform**: Sensible defaults for all agents
- **Agent**: Role-specific tuning (PA needs more goals, Chat needs more conversation)
- **Tenant**: Usage-pattern tuning via storyteller

---

## Dimension Configuration

### Default Configuration

```go
func DefaultAgentContextConfig() *AgentContextConfig {
    return &AgentContextConfig{
        Dimensions: []ContextDimension{
            {Name: "conversation", Weight: 0.4, MaxItems: 15, MaxAgeSec: 86400},   // 24h
            {Name: "task", Weight: 0.25, MaxItems: 10, MaxAgeSec: 604800},         // 1 week
            {Name: "goal", Weight: 0.15, MaxItems: 5, MaxAgeSec: 0},               // No limit
            {Name: "semantic", Weight: 0.2, MaxItems: 10, MaxAgeSec: 2592000},     // 30 days
        },
        TokenBudget:           4000,  // 4000 tokens total
        StreakBonusMultiplier: 0.05,  // +5% per consecutive turn
        StreakBonusCap:        0.15,  // Max 15% bonus
    }
}
```

### Dimension Parameters

#### Weight (0.0 - 1.0)
How much this dimension contributes to the total score.

```
TotalScore = Σ(dimension_score × dimension_weight)
```

**Guidelines:**
- Weights should sum to ~1.0 for interpretability
- Higher weight = more influence on final ranking
- Doesn't affect L18 coverage (that's factor-based)

#### MaxItems
Maximum candidates to fetch from this dimension.

**Guidelines:**
- Higher = more candidates for L18 to choose from
- Lower = faster queries, less memory
- Should be >= Budget for good coverage

#### MaxAgeSec
Maximum age of items to consider (0 = no limit).

**Guidelines:**
- Goals: No limit (they persist until completed)
- Tasks: 1 week (stale tasks should be reviewed)
- Conversation: 24h (older context via semantic dimension)
- Semantic: 30 days (knowledge can be older)

---

## Tuning for Different Agent Types

### Chat Agent (Default)

Optimized for conversational coherence with access to user context:

```json
{
  "context_config": {
    "dimensions": [
      {"name": "conversation", "weight": 0.40, "max_items": 15, "max_age_sec": 86400},
      {"name": "task", "weight": 0.25, "max_items": 10, "max_age_sec": 604800},
      {"name": "semantic", "weight": 0.20, "max_items": 10, "max_age_sec": 2592000},
      {"name": "goal", "weight": 0.15, "max_items": 5, "max_age_sec": 0}
    ],
    "token_budget": 4000
  }
}
```

### PA Coordinator

Prioritizes goals and tasks over conversation for proactive planning:

```json
{
  "context_config": {
    "dimensions": [
      {"name": "goal", "weight": 0.35, "max_items": 15, "max_age_sec": 0},
      {"name": "task", "weight": 0.30, "max_items": 15, "max_age_sec": 604800},
      {"name": "semantic", "weight": 0.20, "max_items": 10, "max_age_sec": 2592000},
      {"name": "conversation", "weight": 0.15, "max_items": 10, "max_age_sec": 86400}
    ],
    "token_budget": 5000
  }
}
```

### Knowledge Agent

Heavy semantic search for fact-based responses:

```json
{
  "context_config": {
    "dimensions": [
      {"name": "semantic", "weight": 0.50, "max_items": 20, "max_age_sec": 0},
      {"name": "conversation", "weight": 0.30, "max_items": 10, "max_age_sec": 86400},
      {"name": "goal", "weight": 0.10, "max_items": 5, "max_age_sec": 0},
      {"name": "task", "weight": 0.10, "max_items": 5, "max_age_sec": 604800}
    ],
    "token_budget": 4000
  }
}
```

### Specialist Agent (e.g., Calendar, Email)

Minimal general context, focused on tool-specific needs:

```json
{
  "context_config": {
    "dimensions": [
      {"name": "conversation", "weight": 0.60, "max_items": 10, "max_age_sec": 3600},
      {"name": "task", "weight": 0.30, "max_items": 5, "max_age_sec": 86400},
      {"name": "goal", "weight": 0.10, "max_items": 3, "max_age_sec": 0}
    ],
    "token_budget": 2000
  }
}
```

---

## Tuning the Streak System

### Streak Bonus Function

```go
func streakBonus(streak int) float64 {
    if streak <= 0 { return 0 }
    bonus := float64(streak) * 0.05
    if bonus > 0.15 { return 0.15 }  // Cap
    return bonus
}
```

### Adjustment Options

**More Persistent Context** (items persist longer):
```go
bonus := float64(streak) * 0.08  // Higher per-turn bonus
if bonus > 0.25 { return 0.25 }  // Higher cap
```

**Less Persistent Context** (faster context turnover):
```go
bonus := float64(streak) * 0.03  // Lower per-turn bonus
if bonus > 0.10 { return 0.10 }  // Lower cap
```

**No Streak System**:
```go
return 0  // Always return 0
```

---

## Tuning Factor Thresholds

### Score Level Thresholds

Default thresholds for converting 0-1 scores to 0-2 levels:

```go
func scoreToLevel(score float64) int {
    if score < 0.33 { return 0 }      // Low
    else if score < 0.66 { return 1 } // Medium
    return 2                           // High
}
```

**Tighter High Threshold** (fewer items classified as "high"):
```go
if score < 0.25 { return 0 }
else if score < 0.75 { return 1 }
return 2
```

**Looser High Threshold** (more items classified as "high"):
```go
if score < 0.40 { return 0 }
else if score < 0.60 { return 1 }
return 2
```

### Recency Thresholds

Default:
```go
if age < time.Hour { recencyLvl = 2 }       // Recent
else if age < 24*time.Hour { recencyLvl = 1 } // Medium
else { recencyLvl = 0 }                       // Old
```

**Faster Decay** (for rapid conversations):
```go
if age < 15*time.Minute { recencyLvl = 2 }
else if age < 2*time.Hour { recencyLvl = 1 }
else { recencyLvl = 0 }
```

**Slower Decay** (for slower-paced interactions):
```go
if age < 4*time.Hour { recencyLvl = 2 }
else if age < 48*time.Hour { recencyLvl = 1 }
else { recencyLvl = 0 }
```

---

## Adding New Dimensions

To add a new dimension:

### 1. Add to Dimension Config

```go
{Name: "project", Weight: 0.15, MaxItems: 5, MaxAgeSec: 0}
```

### 2. Add Case to fetchDimension()

```go
case "project":
    projectID := rcrt.GetTagValue(trigger.Tags, "project:")
    if projectID != "" {
        bcs, err := b.store.QueryByTags(ctx, trigger.TenantID, []string{
            "project:" + projectID,
        }, dim.MaxItems)
        // ... add to items
    }
```

### 3. Add Scoring Logic to scoreDimension()

```go
case "project":
    triggerProject := rcrt.GetTagValue(trigger.Tags, "project:")
    bcProject := rcrt.GetTagValue(bc.Tags, "project:")
    if triggerProject != "" && triggerProject == bcProject {
        return 1.0
    }
    return 0.2
```

### 4. (Optional) Add L18 Factor

If you want the new dimension to be a factor in L18 selection, you'll need to:
- Extend `L18FactorProfile` struct
- Update `classifyItemL18()` 
- Update `matchesL18Row()`
- Choose an appropriate L18 array (L18 supports 8 factors)

---

## Monitoring and Debugging

### Key Log Messages

```
Multi-dimensional context assembly complete selected=X total_candidates=Y
```
- `selected`: Items chosen for context
- `total_candidates`: Items available before selection

```
L18 orthogonal array selection with streak complete l18_rows_filled=X items_with_streak=Y max_streak=Z
```
- `l18_rows_filled`: How many L18 rows got items (max 18)
- `items_with_streak`: Items with streak > 1
- `max_streak`: Longest current streak

### Diagnostic Queries

**Check goal dimension is working:**
```sql
SELECT COUNT(*) FROM breadcrumbs 
WHERE tenant_id = ? 
AND tags @> ARRAY['interpret:user-goal', 'goal-status:active'];
```

**Check task dimension is working:**
```sql
SELECT COUNT(*) FROM breadcrumbs 
WHERE tenant_id = ? 
AND tags @> ARRAY['interpret:goal-task', 'task-status:pending'];
```

**Check streak persistence:**
```sql
SELECT content->'item_streaks' FROM breadcrumbs
WHERE schema = 'context'
AND tags @> ARRAY['agent:chat']
ORDER BY created_at DESC
LIMIT 1;
```

---

## Common Issues

### No Goals/Tasks in Context

**Symptom:** `total_candidates=0` for goal/task dimensions

**Causes:**
1. Wrong tags on goals/tasks (check `interpret:user-goal`, `goal-status:active`)
2. Missing `user:` tag on breadcrumbs
3. User ID not being extracted from trigger

**Fix:** Verify tags match the dimension queries in `fetchDimension()`

### Context Too Repetitive

**Symptom:** Same items appearing every turn despite topic changes

**Causes:**
1. Streak bonus too high
2. Not enough candidates for L18 diversity
3. Semantic dimension not finding new relevant items

**Fix:** 
- Lower streak cap
- Increase `MaxItems` on dimensions
- Check embedding generation is working

### Context Missing Recent Items

**Symptom:** Recent conversation not appearing

**Causes:**
1. Session tag not on trigger
2. `MaxAgeSec` too restrictive
3. Conversation dimension weight too low

**Fix:**
- Verify `session:` tag propagation
- Increase `MaxAgeSec` for conversation
- Increase conversation weight

---

## Future Enhancements

Potential tuning opportunities for future development:

1. **Per-Agent Configs**: Store dimension configs in agent definitions
2. **Dynamic Weighting**: Adjust weights based on trigger type
3. **Negative Dimensions**: Explicitly exclude certain content types
4. **Cross-User Context**: Tenant-wide context for shared knowledge
5. **Temporal Patterns**: Weight by time-of-day or day-of-week relevance
6. **Feedback Loop**: Adjust weights based on user satisfaction signals
