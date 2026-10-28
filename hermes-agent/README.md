# ASK-AI Hermes Agent

Hermes is the data-verification and LLM service used by the ASK-AI backend.
It runs a Hermes CLI profile behind a FastAPI gateway and exposes a protected
Server-Sent Events (SSE) API.

The service is responsible for:

- restoring the last five verified conversation exchanges;
- running the configured Hermes profile;
- discovering and querying authorized PostgreSQL data through a read-only MCP
  server;
- persisting conversations, messages, tool events, and Hermes session IDs;
- streaming normalized run, tool, and answer events to the NanoSoft backend.

The NanoSoft backend remains responsible for browser authentication, frontend
delivery, response formatting, and dashboard composition. Hermes must not
receive frontend-supplied credentials or be used to bypass PostgreSQL
authorization.

## Architecture

```text
Frontend
   |
   v
NanoSoft backend :8001
   |  POST /stream
   |  Authorization: Bearer <HERMES_API_KEY>
   v
Hermes FastAPI gateway :9123
   |
   v
Hermes CLI profile (ask-ai-dev)
   |
   v
Read-only PostgreSQL MCP server
   |
   v
PostgreSQL / authorized hermes_access views
```

The gateway only releases a successful answer after it observes a successful
PostgreSQL query event. It does not expose model chain-of-thought.

## Repository layout

```text
hermes-agent/
â”œâ”€â”€ app/main.py                 FastAPI gateway and SSE endpoints
â”œâ”€â”€ agent/postgre_mcp.py        Read-only PostgreSQL MCP server
â”œâ”€â”€ agent/setup.py              Profile validation and Windows server startup
â”œâ”€â”€ agent/create_profile.py     Profile setup entry point
â”œâ”€â”€ adapters/hermes_adapter.py  Legacy HTTP adapter example; not used by /stream
â”œâ”€â”€ config/agent.yaml           Hermes profile, model, prompt, skills, and tools
â”œâ”€â”€ config/tools.yaml           Read-only MCP registration and query limits
â”œâ”€â”€ config/settings.py          Environment loading and runtime settings
â”œâ”€â”€ prompt/system.md            Hermes system instructions
â”œâ”€â”€ skills/                     Hermes skills loaded by the profile
â”œâ”€â”€ tools/                      Optional local tool modules
â”œâ”€â”€ tests/                      Hermes tests
â”œâ”€â”€ .env.example                Configuration template; use placeholders
â”œâ”€â”€ pyproject.toml              Python dependencies and project metadata
â””â”€â”€ .runtime/                   Local PID, logs, and runtime state
```

`docker-compose.yml` is currently empty and is not a working deployment
definition. Use the native Python/Hermes setup described below.

## Requirements

- Windows PowerShell or another supported shell.
- Python 3.11 or newer.
- A working Hermes CLI installation available as `hermes` on `PATH`.
- A Gemini API key for the configured model provider.
- PostgreSQL reachable from this machine.
- A database user/role with read-only access to the authorized operational
  views.
- An administrator database connection for the gateway's conversation and
  profile tables.
- The NanoSoft backend, if the service is being used by the full application.

Confirm the local tools before continuing:

```powershell
python --version
hermes --version
```

## Installation

From the repository root:

```powershell
Set-Location .\hermes-agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

If PowerShell blocks activation, either allow scripts for the current user or
run the virtual-environment executables directly:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

The project also contains `uv.lock`. If `uv` is installed, the equivalent
dependency installation is:

```powershell
uv sync --extra dev
```

## Environment configuration

Copy the template and replace every placeholder with a local secret or valid
connection value:

```powershell
Copy-Item .\.env.example .\.env
```

Never commit `.env`, print it in logs, or paste its values into tickets or
documentation.

Required variables:

| Variable | Purpose |
| --- | --- |
| `GOOGLE_API_KEY` | API key for the model provider configured in `agent.yaml`. |
| `DATABASE_URL` | Read-only PostgreSQL connection used by the MCP server. |
| `ADMIN_DATABASE_URL` | Administrative PostgreSQL connection used by the gateway for Hermes metadata and message persistence. |
| `HERMES_API_KEY` | Bearer token required by protected FastAPI endpoints. |
| `PROJECT_HOME` | Absolute path to this `hermes-agent` directory. |

Important runtime variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `HERMES_EXECUTABLE` | `hermes` | Hermes CLI executable name or path. |
| `HERMES_RESUME_FLAG` | `--resume` | Resume flag retained for CLI compatibility. |
| `RUN_TIMEOUT_SECONDS` | `180` | Maximum runtime of one Hermes run. Read once in `config/settings.py` and used by `app/main.py`. `HERMES_TIMEOUT_SECONDS` is accepted as an alias when `RUN_TIMEOUT_SECONDS` is not set. |
| `HERMES_RETRY_COUNT` | `0` | Fresh retries allowed, only when Hermes produced no output and ran no tool (see below). |
| `HERMES_WORKING_DIR` | `PROJECT_HOME` | Working directory for Hermes CLI runs. |
| `ASK_AI_CORS_ORIGINS` | `*` | Comma-separated allowed browser origins. Restrict this outside local development. |
| `HERMES_PROFILE` | `ask-ai-dev` | Single Hermes profile used for all authenticated users. |
| `ASK_AI_LOG_SQL` | unset | Optional local SQL logging flag used by supporting code. |

`DATABASE_URL` is passed to every Hermes subprocess unchanged. `HERMES_API_URL` and `API_KEY` may exist in older local configuration, but the
FastAPI gateway in `app/main.py` does not use them for `/stream`. The gateway
authenticates with `HERMES_API_KEY`; the Hermes CLI is started locally by the
profile setup.

## PostgreSQL prerequisites

The gateway expects these tables in the `public` schema:

- `public.hermes_user_config`
- `public.hermes_sessions`
- `public.askai_messages`

The exact columns used by the application are:

- `hermes_user_config.user_id`
- `hermes_user_config.hermes_profile`
- `hermes_user_config.postgres_role`
- `hermes_user_config.is_active`
- `hermes_sessions.id`
- `hermes_sessions.user_id`
- `hermes_sessions.hermes_profile`
- `hermes_sessions.hermes_session_id`
- `hermes_sessions.status`
- `hermes_sessions.title`
- `hermes_sessions.created_at`
- `hermes_sessions.updated_at`
- `askai_messages.conversation_id`
- `askai_messages.user_id`
- `askai_messages.run_id`
- `askai_messages.role`
- `askai_messages.content`
- `askai_messages.tool_events`

The `DATABASE_URL` role used by the MCP server must be restricted to
read-only access. The MCP server additionally enforces:

- only `SELECT` and `WITH` statements;
- a maximum of 100 rows by default;
- a 15-second PostgreSQL statement timeout by default;
- no writes, DDL, permission changes, or session-setting changes.

Use authorized, tenant-scoped `hermes_access` views whenever they are
available. Do not use `public.askai_messages`, `public.hermes_events`, or
`public.hermes_sessions` as sources of facility operational facts.

## Configure the shared profile and database

Set one read-only connection in `.env`:

```dotenv
DATABASE_URL=******host:5432/database
HERMES_PROFILE=ask-ai-dev
```

Register the single MCP server:

```powershell
Set-Location .\hermes-agent
.\.venv\Scripts\python.exe -m agent.postgre_mcp --register --profile ask-ai-dev
```

All authenticated users use this profile and database connection. User access
and conversation ownership remain enforced by the gateway metadata database.

## Complete implementation sequence

Follow these steps in order for a new machine or a clean deployment:

1. Install Python, Hermes CLI, and the repository dependencies.
2. Create `.env` from `.env.example`.
3. Set `GOOGLE_API_KEY`, `DATABASE_URL`, `ADMIN_DATABASE_URL`,
   `HERMES_API_KEY`, and `PROJECT_HOME`.
4. Confirm `config/agent.yaml` points to the intended model, system prompt,
   skill directories, and `ask-ai-dev` profile.
5. Confirm `config/tools.yaml` enables exactly one read-only
   `postgres_query` MCP entry with `agent.postgre_mcp`.
6. Run `agent/setup.py` to validate configuration and create/start the Hermes
   profile.
7. Register the PostgreSQL MCP server with `agent.postgre_mcp`.
8. Verify all six MCP tools with `hermes -p ask-ai-dev mcp list` and test the
   server with `hermes -p ask-ai-dev mcp test postgres-query`.
9. Ensure the gateway metadata tables exist in the administrative database.
10. Register each authenticated user through `PUT /admin/user-agents`, using
    the shared `HERMES_PROFILE` and that user's approved PostgreSQL role name.
11. Start the Hermes FastAPI gateway on port `9123`.
12. Configure NanoSoft with the gateway URL, bearer key, and enabled flag.
13. Start NanoSoft and the frontend.
14. Send a new Advance request and verify the SSE sequence, successful
    `postgres_query`, final formatting, dashboard response, and persisted
    assistant message.

For an existing installation, restart the gateway after changing `.env`,
`config/agent.yaml`, `prompt/system.md`, `skills/`, or `config/tools.yaml`.
Start a new chat session after changing MCP registration or the model profile.
## Configure the Hermes profile

Review these files before setup:

- `config/agent.yaml` â€” profile name, model, prompt, skills, host, and port.
- `config/tools.yaml` â€” MCP module, read-only policy, row limit, and timeout.
- `prompt/system.md` â€” data verification, security, tenancy, and response rules.

The default development profile is:

```text
ask-ai-dev
```

The default Hermes CLI port in `config/agent.yaml` is `9120`. The FastAPI
gateway is normally started separately on port `9123`.

Validate the profile configuration and start the Hermes CLI server on Windows:

```powershell
Set-Location .\hermes-agent
.\.venv\Scripts\python.exe .\agent\setup.py
```

The setup script:

1. checks that `hermes` is available;
2. validates the model key, prompt file, skill directories, tools directory,
   working directory, host, and port;
3. creates or reuses the configured Hermes profile;
4. starts the Hermes CLI server in the background;
5. writes `.runtime\hermes-server.log` and `.runtime\hermes-server.pid`.

The setup script validates the configured prompt, skills, and tools. The
current implementation prints that these are validated but not registered by
the script itself; MCP registration is performed explicitly in the next
step.

## Register the PostgreSQL MCP server

Run this from the project root after the profile exists:

```powershell
Set-Location .\hermes-agent
.\.venv\Scripts\python.exe -m agent.postgre_mcp --register
```

The registration command adds the local Python MCP module to the configured
Hermes profile. Verify registration:

```powershell
hermes -p ask-ai-dev mcp list
hermes -p ask-ai-dev mcp test postgres-query
```

The registered server must expose these read-only tools:

- `list_schemas`
- `list_tables`
- `describe_table`
- `search_schema`
- `get_relationships`
- `postgres_query`

Use the profile configured by `HERMES_PROFILE`.

## Start the FastAPI gateway

Start the gateway in another PowerShell window:

```powershell
Set-Location .\hermes-agent
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 9123 --reload
```

The gateway should be reachable at:

```text
http://127.0.0.1:9123
```

Check health:

```powershell
Invoke-RestMethod http://127.0.0.1:9123/health
```

Expected health fields include:

```json
{
  "status": "ok",
  "streaming": "SSE",
  "history_exchanges": 5,
  "tool_verification": "successful PostgreSQL query event required",
  "mode": "Hermes CLI stream-json"
}
```

## API contract

### Authentication

All endpoints except `/health` require:

```http
Authorization: Bearer <HERMES_API_KEY>
```

### Backend stream endpoint

NanoSoft normally calls:

```http
POST /stream
Content-Type: application/json
Authorization: Bearer <HERMES_API_KEY>
```

Request:

```json
{
  "user_id": 590,
  "message": "How many assets are there?",
  "conversation_id": null
}
```

`conversation_id` is optional. When omitted, Hermes creates a conversation
owned by the supplied authenticated backend user. When present, it must belong
to that user and must not be archived.

The endpoint returns SSE events. Common events are:

```text
run.started
activity.update
session.started
tool.started
tool.completed
message.delta
message.completed
run.completed
run.error
```

Example PowerShell request:

```powershell
$headers = @{
  Authorization = "Bearer $env:HERMES_API_KEY"
  Accept = "text/event-stream"
}
$body = @{
  user_id = 590
  message = "How many assets are there?"
} | ConvertTo-Json

Invoke-WebRequest `
  -Uri http://127.0.0.1:9123/stream `
  -Method Post `
  -Headers $headers `
  -ContentType "application/json" `
  -Body $body
```

### Conversation endpoints

Create a conversation:

```http
POST /conversations
```

```json
{
  "user_id": 590
}
```

List a user's conversations:

```http
GET /conversations?user_id=590
```

Read a conversation and its messages:

```http
GET /conversations/{conversation_id}?user_id=590
```

Stream a message into an existing conversation:

```http
POST /conversations/{conversation_id}/messages/stream
```

```json
{
  "user_id": 590,
  "message": "Show the open complaints from this month",
  "session_id": null
}
```

The gateway uses a PostgreSQL advisory lock per conversation and returns
`409` when another message is already running for that conversation.

### Register a user for the shared profile

The protected admin endpoint is:

```http
PUT /admin/user-agents
```

Request:

```json
{
  "user_id": 590,
  "hermes_profile": "ask-ai-dev",
  "postgres_role": "hermes_agent_590"
}
```

The profile must match `HERMES_PROFILE`. The PostgreSQL role must match
`hermes_agent_<user_id>` or `hermes_user_<user_id>`.

## NanoSoft backend integration

Configure the NanoSoft backend with:

```text
HERMES_API_URL=http://127.0.0.1:9123
HERMES_API_KEY=<same value as Hermes HERMES_API_KEY>
HERMES_ENABLED=true
```

The NanoSoft backend sends the authenticated Hermes user ID and message to
`POST /stream`, consumes Hermes SSE events, and passes the verified answer to
its Formatting Agent. Dashboard components are produced by NanoSoft when the
verified answer contains structured JSON or a Markdown table.

For callers that need follow-up context, NanoSoft may send a stable
`conversation_id` for the authenticated user. Hermes creates that conversation
on the first request and resumes it on later requests. Never use a conversation
ID belonging to another user.

The Advance compatibility endpoint treats each request as independent and
generates a fresh `conversation_id` for it. This prevents simultaneous
independent requests from sharing history or contending for the same
conversation lock, so each request can run in its own Hermes subprocess. Use a
stable conversation ID only when requests intentionally need shared history.

The compatibility endpoint is:

```text
POST http://<nanosoft-host>:8001/api/advance/ask-ai
```

It forwards Hermes events to the frontend as:

| Hermes event | NanoSoft SSE status | Frontend behavior |
| --- | --- | --- |
| `run.started` | `running_start` | Starts the Hermes activity panel. |
| `activity.update` | `activity` | Shows a progress message. |
| `tool.started` | `tool_started` | Shows a running database operation. |
| `tool.completed` | `tool_completed` | Shows completed/failed status. |
| `message.delta` | `running_chunk` | Streams answer text. |
| `message.completed` | internal buffer | Provides final answer text. |
| `run.error` | `error` | Stops the request and displays the error. |
| completed formatting | `complete` | Renders the final answer/dashboard. |

The final Advance response is passed through the NanoSoft Formatting Agent
before it is rendered. The frontend saves the completed assistant message,
including `formatted_result.explanation` and the structured dashboard payload,
through `POST /api/session`.

## Testing

Run the Hermes tests:

```powershell
Set-Location .\hermes-agent
.\.venv\Scripts\python.exe -m pytest -q
```

Run a syntax check:

```powershell
.\.venv\Scripts\python.exe -m compileall app agent config adapters
```

For an end-to-end check:

1. Start or validate the Hermes CLI profile.
2. Register and test the PostgreSQL MCP server.
3. Confirm all six tools are enabled, including `postgres_query`.
4. Start the FastAPI gateway.
5. Confirm `/health`.
6. Provision an active `hermes_user_config` row for the test user.
7. Call `/stream` with a valid bearer token.
8. Confirm that a successful `tool.completed` PostgreSQL event occurs before
   `message.completed`.
9. Repeat the same request with the same `conversation_id` and confirm that
   Hermes resumes the conversation instead of rediscovering the schema.
10. Confirm that the NanoSoft backend forwards activity/tool events.
11. Confirm the Formatting Agent produces the final result.
12. Confirm the frontend saves and reloads the assistant response.

## Troubleshooting

### `No usable credentials found for provider 'gemini'`

The standalone `hermes` command does not automatically load this project's
`.env` file. For direct Windows CLI testing, load the key into the current
PowerShell process before starting Hermes:

```powershell
Set-Location C:\path\to\ask-ai\hermes-agent
$line = Get-Content .env | Where-Object { $_ -match '^\s*GOOGLE_API_KEY\s*=' } | Select-Object -First 1
if (-not $line) { throw "GOOGLE_API_KEY is missing from .env" }
$env:GOOGLE_API_KEY = ($line -split '=', 2)[1].Trim().Trim('"').Trim("'")
hermes -p ask-ai-dev chat
```

The preferred production path is to start the FastAPI gateway from this
project. It loads `.env`, passes the model credential to Hermes, and selects
the shared database URL. Restart the gateway after changing
`.env`.

Never print, commit, or paste the API key. Rotate it if it has been exposed.

### `503 HERMES_API_KEY is not configured`

Set `HERMES_API_KEY` in `hermes-agent\.env`, then restart the FastAPI gateway.
The value used by NanoSoft must match the gateway value exactly.

### `401 Invalid bearer token`

Check the `Authorization` header:

```text
Authorization: Bearer <HERMES_API_KEY>
```

Do not include quotes or an extra `Bearer` prefix.

### `403 No active Hermes profile for user`

The user does not have an active row in `public.hermes_user_config`. Provision
the user through `/admin/user-agents` with `hermes_profile` set to
`HERMES_PROFILE`, or insert the row through the approved administrative
migration process.

### MCP registration fails

Check all of the following:

- the command is run from `hermes-agent`;
- the virtual environment contains `mcp`, `psycopg`, and `python-dotenv`;
- `DATABASE_URL` exists in `.env`;
- `config/tools.yaml` points to `agent.postgre_mcp`;
- the configured profile exists;
- `hermes -p <profile> mcp list` shows the `postgres-query` server.

### No successful database query event

Hermes requires an actual successful PostgreSQL data query. Schema discovery
alone is not sufficient. Check the profile's MCP tools, the database role's
permissions, the tenant-scoped views, and the query timeout. The prompt and
skill require a minimum tool sequence: reuse existing verified context,
perform only necessary discovery, then finish with `postgres_query`.

### Repeated schema discovery on follow-up questions

Confirm that callers use a stable `conversation_id` when follow-up requests
are expected to share history. Independent Advance requests intentionally use
a new ID each time, so they can run concurrently without the
`Conversation already processing a message` conflict. Also create a new
conversation after changing MCP registration.

### Timeout and retry behavior

The gateway limits one Hermes run to `RUN_TIMEOUT_SECONDS` (default 180).
When the limit is reached the gateway kills the Hermes process **and its child
processes** (including the PostgreSQL MCP server) and emits a `run.error`:
"The model did not finish within N seconds".

A retry restarts the whole run, so it is off by default
(`HERMES_RETRY_COUNT=0`). When set above 0, a fresh attempt happens only if
the failed attempt produced **no output and ran no tool** (Hermes failed to
start, exited immediately, or hung before its first event). After any output or
tool call the run is never retried.

Where the related limits live, so they stay consistent:

| Setting | Where | Value |
| --- | --- | --- |
| Run limit | `RUN_TIMEOUT_SECONDS` in `.env` → `config/settings.py` → `app/main.py` | `180` |
| Profile check cache | `PROFILE_CHECK_TTL_SECONDS` in `app/main.py` | `600` s |
| Client keepalive | `KEEPALIVE_SECONDS` in `app/main.py` | `12` s |
| MCP query timeout | `config/tools.yaml` (`connection.timeout_seconds`) | `15` s |
| `runtime.timeout_seconds` | `config/agent.yaml` | `180` (keep equal to the run limit) |
| NanoSoft → Hermes HTTP timeout | `HERMES_TIMEOUT_SECONDS` in the **NanoSoft backend** `.env` (default `600`) | must be at least `RUN_TIMEOUT_SECONDS` |
| NanoSoft → browser keepalive | `KEEPALIVE_SECONDS` in `hermes_advance_compat.py` | `15` s |

During long silent periods the gateway sends an `activity.update` event
(`stage: "working"`) every `KEEPALIVE_SECONDS` plus an SSE `: heartbeat`
comment every 0.5 s. NanoSoft forwards the event to the browser as a
`keepalive` status that the UI ignores, so the connection never looks idle.

### Assistant response is empty in saved history

The final NanoSoft save must happen after the `complete` event. The frontend
extracts `formatted_result.explanation` and sends the completed assistant
message to `POST /api/session`. An early save containing only the user message
is expected during streaming; the final save must update the same session with
the assistant response.

### Port already in use

The CLI profile normally uses `9120`; the FastAPI gateway normally uses
`9123`. Check the configured ports in `config/agent.yaml` and the uvicorn
command. On Windows:

```powershell
Get-NetTCPConnection -LocalPort 9120,9123 -ErrorAction SilentlyContinue
```

### Inspect runtime logs

```powershell
Get-Content .\.runtime\hermes-server.log -Wait
```

The PID file is:

```text
.runtime\hermes-server.pid
```

Stop a specifically identified process using its PID:

```powershell
Stop-Process -Id <PID>
```

## Security rules

- Never commit `.env` or real API/database credentials.
- Use separate read-only and administrative PostgreSQL credentials.
- Keep `ASK_AI_CORS_ORIGINS` restricted in non-local environments.
- Use backend-derived user identity; do not trust a user ID from free-form
  prompt text.
- Keep tenant scoping in PostgreSQL roles/views.
- Do not expose raw SQL, credentials, private prompts, or model reasoning to
  the frontend.
- Do not use the MCP server for writes; it is intentionally SELECT-only.
- Rotate any credential that has been exposed outside the approved secret
  store.

## Current limitations

- `docker-compose.yml` is empty and does not provide a container deployment.
- `adapters/hermes_adapter.py` is a legacy `/chat/completions` example and is
  not the implementation used by the FastAPI `/stream` gateway.
- Profile setup and MCP registration are separate commands.
- The gateway depends on the expected PostgreSQL tables and migrations being
  present before it can create conversations or persist messages.
- The Hermes CLI profile and FastAPI gateway use separate ports and must both
  be running.
