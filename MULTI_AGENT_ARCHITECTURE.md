# Multi-Agent Conversation Architecture

## Overview

RCRT v2.1 introduces multi-agent conversations where multiple agents can participate in a session simultaneously. This document describes the architecture, current implementation, and known gaps.

## Core Concepts

### Session Participants

Sessions can have multiple agent participants. Each participant is tracked via `interpret:session-participant` breadcrumbs:

```json
{
  "tags": [
    "interpret:session-participant",
    "session:abc123",
    "agent:chat",
    "participant-status:active"
  ],
  "content": {
    "agent_id": "chat",
    "status": "active",
    "consecutive_silent": 0,
    "invited_by": "user-mentioned",
    "joined_at": "2026-01-29T10:00:00Z",
    "last_active_at": "2026-01-29T10:05:00Z"
  }
}
```

### Invocation Model

**Key Design Decision:** Only USER messages invoke participants. Agent messages do NOT invoke other agents.

This prevents infinite loops by design:
```
User Message → Invoke ALL participants (parallel LLM calls)
Agent Message → Context only (no invocation)
```

### The [[SILENT]] Protocol

Agents can respond with `[[SILENT]]` to indicate "I processed this but have nothing to add."

**3 Strikes Rule:** After 3 consecutive `[[SILENT]]` responses, an agent is automatically removed from the session.

### Invite vs Defer

| Old Pattern | New Pattern |
|-------------|-------------|
| `defer` = handoff (inviter leaves) | `invite-agent` = collaboration (inviter stays) |

The `defer` tool is deprecated and now behaves like `invite-agent`.

## Tag Taxonomy

| Tag | Purpose |
|-----|---------|
| `interpret:session-participant` | Session participant record |
| `participant-status:{status}` | active, idle, left |
| `invited-by:{agent-id}` | Who invited this agent |
| `invited:{agent-id}` | Who was invited (on invitation breadcrumb) |
| `triggers-agent:{id}` | Explicit agent invocation |
| `target-agent:{id}` | UI-selected target agent |

## API Endpoints

```
GET  /v1/sessions/{id}/participants     # List participants
POST /v1/sessions/{id}/participants     # Add participant
DELETE /v1/sessions/{id}/participants/{agent_id}  # Remove participant
GET  /v1/sessions/{id}/stream           # SSE stream for session
```

## Tools

### invite-agent

Bring another agent into the conversation as a participant.

```json
{
  "target": "app-builder",
  "reason": "User wants to build an application backend"
}
```

### leave-session

Remove yourself from the conversation.

```json
{
  "message": "Happy to help! Let me know if you need anything else."
}
```

## RCRT Compliance

### ✅ Fully Compliant

- **Everything is a Breadcrumb** - Participants are breadcrumbs
- **Tags are Universal** - Using proper tag taxonomy
- **Fire-and-Forget** - Tools return immediately
- **Observable by Default** - All changes create breadcrumbs
- **No Fallbacks** - Errors fail fast
- **Events Drive Everything** - Real-time SSE via Pub/Sub (no polling)

### Architecture

#### Real-time SSE (Pub/Sub Integration)

The API Gateway now uses a proper event-driven architecture:

1. **Subscriber** (`internal/event/subscriber.go`): 
   - Subscribes to Pub/Sub `breadcrumb-created` topic
   - Dispatches events to registered handlers by filter key

2. **SSEConnectionManager** (`internal/event/subscriber.go`):
   - Tracks active SSE connections per session
   - Registers handlers with subscriber
   - Broadcasts events to connected clients

3. **Publisher** (`internal/event/publisher.go`):
   - Includes `session_tag` in message attributes for filtering
   - Uses `PublishWithAttributes()` for efficient routing

4. **StreamSessionEvents** (`cmd/api-gateway/main.go`):
   - Creates connection and registers with manager
   - Receives events via channel (not polling)
   - Falls back to polling only if Pub/Sub unavailable

#### Extension SSE Client

The extension uses SSE with auth token via query parameter:

```typescript
// EventSource doesn't support headers, so token is passed via query param
const url = `${apiUrl}/v1/sessions/${sessionId}/stream?token=${token}`;
const eventSource = new EventSource(url);
```

- Primary: Real-time messages via SSE
- Supplementary polling: Only for thoughts, actions, proactive activity (at reduced frequency)

## Infrastructure Requirements

### Pub/Sub Subscription

Create the subscription for SSE events:

```bash
gcloud pubsub subscriptions create api-gateway-sse \
  --topic=breadcrumb-created \
  --ack-deadline=30 \
  --message-retention-duration=10m
```

Set the environment variable:
```
SSE_SUBSCRIPTION=api-gateway-sse
```

## Future Work

### Phase 1: WebSocket Support (Medium Priority)

For clients that can't use SSE (some mobile apps), add WebSocket endpoint with same event format.

### Phase 2: Presence Heartbeats (Low Priority)

Add periodic heartbeat breadcrumbs from agents to track "typing" state for richer UI.

### Phase 3: Filter Optimization (Low Priority)

Use Pub/Sub message filtering instead of client-side filtering for better scalability:

```go
// Create subscription with filter
filter := fmt.Sprintf(`attributes.session_tag = "%s"`, sessionTag)
```

## Testing

### Manual Testing

1. Start a session with default chat agent
2. Send `@app-builder help me build an app`
3. Verify:
   - App-builder joins session (check participants endpoint)
   - Both agents respond to subsequent messages
   - AgentPresence component shows both agents

### Automated Testing

```bash
# Add participant
curl -X POST /v1/sessions/test-session/participants \
  -d '{"agent_id": "app-builder", "invited_by": "chat"}'

# Check participants
curl /v1/sessions/test-session/participants

# Remove participant
curl -X DELETE /v1/sessions/test-session/participants/app-builder
```

## References

- RCRT Manifesto - Part X: Advanced Patterns (Coordinator + Specialist Pattern)
- HANDOFF_MOLTBOT_INTEGRATION.md - [[SILENT]] protocol
- bootstrap/knowledge-multi-participant-system.json - Agent awareness
