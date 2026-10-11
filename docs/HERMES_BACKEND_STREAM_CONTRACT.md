# Hermes to NanoSoft Backend Stream Contract

## Purpose

NanoSoft is the public chat gateway. It authenticates the browser request,
owns the frontend protocol, and formats the response. Hermes is the internal
LLM execution service.

## Request

NanoSoft calls `POST /stream` with a bearer token and:

```json
{
  "user_id": 123,
  "message": "Show the open work orders",
  "conversation_id": "optional-uuid"
}
```

Hermes validates the user profile, restores recent history, executes the
configured Hermes profile, requires a successful PostgreSQL data query, and
persists the conversation.

## Response

Hermes returns SSE events:

- `run.started`
- `activity.update`
- `session.started`
- `tool.started` / `tool.completed`
- `message.delta`
- `message.completed`
- `run.completed`
- `run.error`

NanoSoft consumes these events and returns its existing frontend envelope:

```json
{
  "session_id": "...",
  "response": "..."
}
```

followed by `[DONE]`. Tool metadata, SQL, credentials, prompts, and private
model reasoning are never forwarded to the browser.

## Error mapping

| Hermes status | NanoSoft response |
| --- | --- |
| `401` | Hermes authentication configuration error |
| `403` | User is not provisioned for Hermes |
| `404` | Conversation not found |
| `409` | Conversation is already processing |
| `5xx` or `run.error` | Terminal Hermes service error |

## Current integration notes

- `HERMES_USER_ID_MAP` is a temporary migration setting for legacy client IDs.
- Production authentication must replace client-supplied `userId` with the
  verified backend principal before enabling arbitrary user access.
- `HERMES_BYPASS_QUOTA=true` disables the legacy NanoSoft quota gate while
  Hermes owns model execution.
