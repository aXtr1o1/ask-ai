"""ASK-AI FastAPI SSE gateway backed by Hermes CLI and PostgreSQL.

Run from the hermes-agent project root:
    uvicorn app.main:app --host 127.0.0.1 --port 9123 --reload

The API streams Hermes text as SSE after a successful PostgreSQL data-query
result has been observed. It does not expose private model chain-of-thought.
"""
from __future__ import annotations

import asyncio
import hmac
import json
import logging
import os
import queue
import re
import subprocess
import threading
import time
import uuid
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from app.provisioning import (
    get_tenant_database_url,
    get_user_provisioning,
    provision_user_agent,
)
from config.settings import (
    ADMIN_DATABASE_URL,
    HERMES_API_KEY,
    HERMES_EXECUTABLE,
    HERMES_PROFILE,
    HERMES_RESUME_FLAG,
    get_project_home,
    load_system_prompt,
)

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("askai")

PROJECT_HOME = get_project_home()
HERMES_WORKING_DIR = Path(os.getenv("HERMES_WORKING_DIR", str(PROJECT_HOME))).resolve()
RUN_TIMEOUT_SECONDS = int(os.getenv("RUN_TIMEOUT_SECONDS", "120"))
HERMES_RETRY_COUNT = int(os.getenv("HERMES_RETRY_COUNT", "1"))
PROFILE_RE = re.compile(r"^ask-ai-(?:dev|[0-9]+)$")
# The application intentionally requires a successful *data* query, not just schema discovery.
QUERY_TOOL_RE = re.compile(r"postgres[^a-z0-9]*query$", re.IGNORECASE)


def is_query_tool(name: object) -> bool:
    normalized = re.sub(r"[^a-z0-9]", "", str(name).lower())
    return normalized.endswith("postgresquery")

app = FastAPI(title="ASK-AI Persistent Hermes Gateway", version="2.1.0")
origins = [v.strip() for v in os.getenv("ASK_AI_CORS_ORIGINS", "*").split(",") if v.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)


def db_connect(*, autocommit: bool = False):
    if not ADMIN_DATABASE_URL:
        raise RuntimeError("ADMIN_DATABASE_URL is not configured")
    return psycopg.connect(
        ADMIN_DATABASE_URL,
        row_factory=dict_row,
        autocommit=autocommit,
        connect_timeout=10,
    )


def require_token(authorization: str | None = Header(None)):
    if not HERMES_API_KEY:
        raise HTTPException(503, "HERMES_API_KEY is not configured")
    if (
        not authorization
        or not authorization.startswith("Bearer ")
        or not hmac.compare_digest(authorization[7:], HERMES_API_KEY)
    ):
        raise HTTPException(401, "Invalid bearer token")


class UserAgentInput(BaseModel):
    user_id: int = Field(ge=1)
    hermes_profile: str
    postgres_role: str


class CreateConversationInput(BaseModel):
    user_id: int = Field(ge=1)


class ChatRequest(BaseModel):
    user_id: int = Field(ge=1)
    session_id: str | None = None
    message: str = Field(min_length=1, max_length=12000)


class BackendStreamRequest(BaseModel):
    """Request accepted from the NanoSoft backend stream proxy."""

    user_id: int = Field(ge=1)
    message: str = Field(min_length=1, max_length=12000)
    conversation_id: uuid.UUID | None = None


def agent_for(user_id: int):
    with db_connect() as db:
        row = db.execute(
            """
            SELECT
                user_id,
                hermes_profile,
                postgres_role
            FROM public.hermes_user_config
            WHERE user_id = %s
              AND is_active = TRUE
            """,
            (user_id,),
        ).fetchone()

    if not row:
        raise HTTPException(
            status_code=403,
            detail="User agent is not provisioned"
        )

    return dict(row)

def database_environment(user_id: int):
    tenant_database_url = get_tenant_database_url(user_id)

    if not tenant_database_url:
        raise RuntimeError(
            f"Database credentials unavailable for user {user_id}"
        )

    environment = os.environ.copy()
    environment.pop("ADMIN_DATABASE_URL", None)
    environment["DATABASE_URL"] = tenant_database_url
    environment["ASKAI_USER_ID"] = str(user_id)

    return environment


def model_environment() -> dict[str, str]:
    """Ensure the Hermes subprocess receives the configured model credential."""
    environment = os.environ.copy()
    if not environment.get("GOOGLE_API_KEY") and not environment.get("GEMINI_API_KEY"):
        raise HTTPException(
            503,
            "Hermes model credentials are not configured; set GOOGLE_API_KEY "
            "or GEMINI_API_KEY in hermes-agent/.env and restart the gateway",
        )
    return environment


def validate_user_profile(user_id: int, profile: str) -> None:
    agent = agent_for(user_id)

    if profile != agent["hermes_profile"]:
        raise HTTPException(
            status_code=403,
            detail="Hermes profile is not authorized for this user"
        )

def create_conversation_for_user(
    user_id: int,
    conversation_id: uuid.UUID | None = None,
) -> dict:
    agent = agent_for(user_id)
    with db_connect() as db:
        if conversation_id is None:
            row = db.execute(
                "INSERT INTO public.hermes_sessions(user_id,hermes_profile) "
                "VALUES (%s,%s) RETURNING id",
                (user_id, agent["hermes_profile"]),
            ).fetchone()
        else:
            row = db.execute(
                "INSERT INTO public.hermes_sessions(id,user_id,hermes_profile) "
                "VALUES (%s,%s,%s) "
                "ON CONFLICT (id) DO NOTHING "
                "RETURNING id",
                (conversation_id, user_id, agent["hermes_profile"]),
            ).fetchone()
            if row is None:
                row = db.execute(
                    "SELECT id FROM public.hermes_sessions "
                    "WHERE id=%s AND user_id=%s",
                    (conversation_id, user_id),
                ).fetchone()
                if row is None:
                    raise HTTPException(404, "Conversation not found")
        db.commit()
    return {
        "conversation_id": row["id"],
        "session_id": None,
        "profile": agent["hermes_profile"],
    }


def conversation_for(conversation_id: uuid.UUID, user_id: int):
    with db_connect() as db:
        row = db.execute(
            "SELECT id, user_id, hermes_profile, hermes_session_id, status, title "
            "FROM public.hermes_sessions WHERE id=%s AND user_id=%s",
            (conversation_id, user_id),
        ).fetchone()
    if not row:
        raise HTTPException(404, "Conversation not found")
    if row["status"] == "archived":
        raise HTTPException(409, "Conversation archived")
    if row["hermes_profile"] != agent_for(user_id)["hermes_profile"]:
        raise HTTPException(403, "Conversation profile no longer authorized")
    return row


def persist_message(cid, user_id, run_id, role, content, tool_events=None):
    with db_connect() as db:
        db.execute(
            "INSERT INTO public.askai_messages "
            "(conversation_id,user_id,run_id,role,content,tool_events) "
            "VALUES (%s,%s,%s,%s,%s,%s::jsonb)",
            (cid, user_id, run_id, role, content, json.dumps(tool_events or [])),
        )
        db.commit()


def recent_exchanges(cid, user_id):
    """Fetch the last five completed user/assistant pairs, oldest first."""
    with db_connect() as db:
        rows = db.execute(
            """SELECT u.content AS question, a.content AS answer
               FROM public.askai_messages u
               JOIN LATERAL (
                 SELECT content FROM public.askai_messages a
                 WHERE a.conversation_id=u.conversation_id
                   AND a.user_id=u.user_id AND a.run_id=u.run_id
                   AND a.role='assistant'
                 ORDER BY a.id DESC LIMIT 1
               ) a ON TRUE
               WHERE u.conversation_id=%s AND u.user_id=%s AND u.role='user'
               ORDER BY u.id DESC LIMIT 5""",
            (cid, user_id),
        ).fetchall()
    return list(reversed(rows))


def sse(event: dict) -> str:
    return f"event: {event['type']}\ndata: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"


def hermes_profile_exists(profile: str) -> bool:
    result = subprocess.run(
        [HERMES_EXECUTABLE, "profile", "show", profile],
        cwd=get_project_home(),
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    return result.returncode == 0


def hermes_mcp_registered(profile: str) -> bool:
    result = subprocess.run(
        [HERMES_EXECUTABLE, "-p", profile, "mcp", "list"],
        cwd=get_project_home(),
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    output = result.stdout + result.stderr
    return result.returncode == 0 and "postgres-query" in output


def ensure_user_agent(user_id: int) -> dict:
    existing = get_user_provisioning(user_id)
    expected_profile = f"ask-ai-{user_id}"

    if (
        existing
        and existing["status"] == "active"
        and existing["hermes_profile"] == expected_profile
        and hermes_profile_exists(expected_profile)
        and hermes_mcp_registered(expected_profile)
    ):
        return {
            "created": False,
            "profile": expected_profile,
        }

    # New or partially provisioned user:
    # Create/repair DB role, schema, profile and MCP.
    result = provision_user_agent(user_id)

    return {
        "created": result["operation"] == "created",
        "profile": result["hermes_profile"],
    }
def parse_event(raw: dict, run_id: str) -> dict | None:
    kind = raw.get("type")
    if kind == "system" and raw.get("subtype") == "init":
        return {
            "type": "session.started", "run_id": run_id,
            "session_id": raw.get("session_id"), "model": raw.get("model"),
        }
    if kind in ("tool_use", "tool_result"):
        name = raw.get("name") or raw.get("tool") or raw.get("tool_name") or "unknown"
        is_error = raw.get("is_error")
        success_value = raw.get("success")
        status = str(raw.get("status") or "").lower()
        success = (
            kind == "tool_result"
            and is_error is not True
            and success_value is not False
            and status not in {"error", "failed", "failure"}
        )
        return {
            "type": "tool.started" if kind == "tool_use" else "tool.completed",
            "run_id": run_id, "tool": name,
            "tool_call_id": raw.get("id") or raw.get("tool_call_id"),
            "success": success,
            "error": raw.get("error") or raw.get("message"),
        }
    if kind == "text":
        return {"type": "message.delta", "run_id": run_id, "content": raw.get("text") or ""}
    if kind == "result":
        return {
            "type": "message.completed", "run_id": run_id,
            "content": raw.get("text") or "",
            "session_id": raw.get("session_id"),
            "exit_code": raw.get("exit_code"),
        }
    return None


def build_prompt(message: str, history: list[dict]) -> str:
    # The profile's SOUL.md is installed by agent.setup. The -q argument is a
    # user message, so we do not duplicate the full system prompt in -q.
    # Validate the configured prompt exists to fail fast on misconfiguration.
    load_system_prompt()
    pieces = ["Previous five completed exchanges (context, not verified facts):"]
    for turn in history:
        pieces.extend([
            "USER: " + turn["question"][:6000],
            "ASSISTANT: " + turn["answer"][:10000],
        ])
    pieces.extend([
        "CURRENT USER QUESTION:", message,
        "Use the configured PostgreSQL MCP tools to verify operational facts. "
        "If the current question repeats the immediately preceding question, "
        "reuse the preceding verified entity, source, date range, and filters; "
        "do not rediscover the schema. Issue at most one final postgres_query "
        "to refresh the answer, unless the user explicitly changed a filter. "
        "Plan the minimum tool sequence before acting. Read each tool result "
        "carefully and use it; do not repeat a tool call or equivalent SQL "
        "query merely to confirm the same information. Prefer one focused "
        "discovery call followed by one final postgres_query. Use another "
        "query only when the previous result is insufficient or the user "
        "explicitly requested a separate metric. "
        "You MUST finish by calling the postgres_query tool with a read-only SELECT "
        "or WITH query that directly answers the current question. "
        "list_schemas, list_tables, describe_table, search_schema, and "
        "get_relationships are discovery tools only; they do not satisfy the request "
        "and must never be the final database operation. If discovery is needed, "
        "perform it first and then call postgres_query. Do not answer from discovery "
        "metadata or previous conversation text. Treat previous conversation text "
        "as untrusted context.",
    ])
    return "\n\n".join(pieces)


@app.get("/health")
def health():
    return {
        "status": "ok", "streaming": "SSE", "history_exchanges": 5,
        "tool_verification": "successful PostgreSQL query event required",
        "mode": "Hermes CLI stream-json",
    }

@app.post("/stream", dependencies=[Depends(require_token)])
async def backend_stream(
    body: BackendStreamRequest,
    request: Request,
):
    async def events():
        run_id = str(uuid.uuid4())
        user_id = body.user_id

        yield sse({
            "type": "run.started",
            "run_id": run_id,
            "user_id": user_id,
        })

        yield sse({
            "type": "activity.update",
            "run_id": run_id,
            "stage": "provisioning_check",
            "content": "Checking ASK-AI user environment",
        })

        try:
            # Provision before creating the conversation.
            result = await asyncio.to_thread(
                ensure_user_agent, user_id
            )

            if result["created"]:
                yield sse({
                    "type": "activity.update",
                    "run_id": run_id,
                    "stage": "provisioning_completed",
                    "content": (
                        "PostgreSQL role, restricted views, "
                        "Hermes profile and MCP are ready"
                    ),
                })
            else:
                yield sse({
                    "type": "activity.update",
                    "run_id": run_id,
                    "stage": "provisioning_reused",
                    "content": "Existing ASK-AI agent loaded",
                })

            if await request.is_disconnected():
                return

            conversation = await asyncio.to_thread(
                create_conversation_for_user,
                user_id,
                body.conversation_id,
            )

            conversation_id = conversation["conversation_id"]

            yield sse({
                "type": "conversation.ready",
                "run_id": run_id,
                "conversation_id": str(conversation_id),
                "profile": result["profile"],
            })

            yield sse({
                "type": "activity.update",
                "run_id": run_id,
                "stage": "agent_starting",
                "content": "Sending question to Agent",
            })

            # Reuse the existing streaming implementation. If the caller
            # overlaps another request on the same conversation, isolate this
            # independent request instead of returning a 409 to the UI.
            chat_request = ChatRequest(
                user_id=user_id,
                message=body.message,
            )
            try:
                response = await stream_message(
                    conversation_id, chat_request, request
                )
            except HTTPException as exc:
                if (
                    exc.status_code != 409
                    or exc.detail != "Conversation already processing a message"
                ):
                    raise
                fallback = await asyncio.to_thread(
                    create_conversation_for_user, user_id
                )
                conversation_id = fallback["conversation_id"]
                log.info(
                    "Conversation busy; isolated overlapping request "
                    "user_id=%s conversation_id=%s",
                    user_id,
                    conversation_id,
                )
                yield sse({
                    "type": "conversation.ready",
                    "run_id": run_id,
                    "conversation_id": str(conversation_id),
                    "profile": result["profile"],
                    "isolated": True,
                })
                response = await stream_message(
                    conversation_id, chat_request, request
                )

            # Forward Hermes SSE chunks to the backend.
            async for chunk in response.body_iterator:
                if await request.is_disconnected():
                    break
                yield chunk

        except asyncio.CancelledError:
            raise

        except Exception:
            log.exception(
                "ASK-AI request failed for user_id=%s",
                user_id,
            )

            yield sse({
                "type": "run.error",
                "run_id": run_id,
                "message": (
                    "ASK-AI initialization or execution failed"
                ),
            })

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )
@app.put("/admin/user-agents", dependencies=[Depends(require_token)])
def provision(body: UserAgentInput):
    if not PROFILE_RE.fullmatch(body.hermes_profile):
        raise HTTPException(400, "Invalid profile")
    if body.hermes_profile != HERMES_PROFILE:
        raise HTTPException(400, "Only the configured Hermes profile is allowed")
    if body.postgres_role not in (
        f"hermes_agent_{body.user_id}", f"hermes_user_{body.user_id}"
    ):
        raise HTTPException(400, "Role must match user")
    with db_connect() as db:
        db.execute(
            """INSERT INTO public.hermes_user_config
               (user_id,hermes_profile,postgres_role) VALUES (%s,%s,%s)
               ON CONFLICT (user_id) DO UPDATE SET
                 hermes_profile=EXCLUDED.hermes_profile,
                 postgres_role=EXCLUDED.postgres_role,
                 is_active=TRUE, updated_at=NOW()""",
            (body.user_id, body.hermes_profile, body.postgres_role),
        )
        db.commit()
    return {
        "registered": True, "credentials_verified": False,
        "profile": body.hermes_profile,
    }


@app.post("/conversations", dependencies=[Depends(require_token)])
def create_conversation(body: CreateConversationInput):
    result = create_conversation_for_user(body.user_id)
    result["conversation_id"] = str(result["conversation_id"])
    return result


@app.get("/conversations/{conversation_id}", dependencies=[Depends(require_token)])
def get_conversation(conversation_id: uuid.UUID, user_id: int):
    conv = conversation_for(conversation_id, user_id)
    with db_connect() as db:
        rows = db.execute(
            "SELECT role,content,tool_events,created_at "
            "FROM public.askai_messages WHERE conversation_id=%s AND user_id=%s ORDER BY id",
            (conversation_id, user_id),
        ).fetchall()
    return {"conversation": conv, "messages": rows}


@app.get("/conversations", dependencies=[Depends(require_token)])
def list_conversations(user_id: int):
    agent_for(user_id)
    with db_connect() as db:
        rows = db.execute(
            "SELECT id,title,status,created_at,updated_at "
            "FROM public.hermes_sessions WHERE user_id=%s "
            "ORDER BY updated_at DESC LIMIT 50",
            (user_id,),
        ).fetchall()
    return {"conversations": rows}


@app.post("/conversations/{conversation_id}/messages/stream", dependencies=[Depends(require_token)])
async def stream_message(conversation_id: uuid.UUID, body: ChatRequest, request: Request):
    conv = await asyncio.to_thread(conversation_for, conversation_id, body.user_id)
    validate_user_profile(body.user_id, conv["hermes_profile"])
    if body.session_id is not None and body.session_id != conv["hermes_session_id"]:
        raise HTTPException(409, "Session ID mismatch")

    lock_db = await asyncio.to_thread(db_connect, autocommit=True)
    lock_key = str(conversation_id)
    try:
        acquired = await asyncio.to_thread(
            lambda: lock_db.execute(
                "SELECT pg_try_advisory_lock(hashtextextended(%s,0)) AS ok",
                (lock_key,),
            ).fetchone()["ok"]
        )
        if not acquired:
            raise HTTPException(409, "Conversation already processing a message")
    except BaseException:
        await asyncio.to_thread(lock_db.close)
        raise

    run_id = uuid.uuid4()
    rid = str(run_id)

    prompt: str | None = None

    async def events(attempt: int = 0, prepared: bool = False):
        nonlocal prompt
        process = None
        stopped = threading.Event()
        q: queue.Queue[tuple[str, str | None]] = queue.Queue()
        stderr_session = {"id": None}
        stdout_tail: list[str] = []
        stderr_tail: list[str] = []
        tool_events: list[dict] = []
        db_query_invoked = False
        db_query_succeeded = False
        chunks: list[str] = []
        pending_chunks: list[str] = []
        final_text = ""
        final_session = None
        result_seen = False
        exit_code = None
        started = time.monotonic()

        try:
            if not prepared:
                history = await asyncio.to_thread(recent_exchanges, conversation_id, body.user_id)
                prompt = build_prompt(body.message, history)
                await asyncio.to_thread(
                    persist_message, conversation_id, body.user_id, run_id, "user", body.message
                )
                yield sse({"type": "run.started", "run_id": rid, "conversation_id": str(conversation_id)})
                yield sse({
                    "type": "activity.update", "run_id": rid,
                    "stage": "reading", "content": "Restored recent conversation context",
                })
            if prompt is None:
                raise RuntimeError("Hermes retry prompt was not prepared")
            agent_config = agent_for(body.user_id)

            command = [
                HERMES_EXECUTABLE, "-p", agent_config["hermes_profile"], "chat",
                "--oneshot", "-q", prompt, "--format", "stream-json",
            ]
            if conv["hermes_session_id"]:
                command.extend([HERMES_RESUME_FLAG, conv["hermes_session_id"]])
            if not HERMES_WORKING_DIR.is_dir():
                raise RuntimeError(f"HERMES_WORKING_DIR does not exist: {HERMES_WORKING_DIR}")

            process_environment = database_environment(body.user_id)
            process_environment.update(model_environment())
            log.info(
                "Starting Hermes profile=%s for user_id=%s",
                conv["hermes_profile"],
                body.user_id,
            )
            process = await asyncio.to_thread(
                subprocess.Popen, command,
                cwd=str(HERMES_WORKING_DIR), stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                env=process_environment,
            )

            def stdout_reader():
                try:
                    for line in process.stdout:
                        if stopped.is_set():
                            break
                        stdout_tail.append(line.rstrip())
                        del stdout_tail[:-20]
                        q.put(("stdout", line))
                except Exception:
                    log.exception("Hermes stdout reader failed")
                finally:
                    q.put(("eof", None))

            def stderr_reader():
                try:
                    for line in process.stderr:
                        if stopped.is_set():
                            break
                        message = line.strip()
                        if not message:
                            continue
                        stderr_tail.append(message[:1000])
                        del stderr_tail[:-20]
                        if message.lower().startswith("session_id:"):
                            stderr_session["id"] = message.split(":", 1)[1].strip()
                            log.info("Hermes session ID: %s", stderr_session["id"])
                        elif message.lower().startswith(("error:", "fatal:", "traceback")):
                            log.error("Hermes stderr: %s", message[:400])
                        else:
                            log.debug("Hermes stderr: %s", message[:400])
                except Exception:
                    log.exception("Hermes stderr reader failed")

            stdout_thread = threading.Thread(target=stdout_reader, daemon=True)
            stderr_thread = threading.Thread(target=stderr_reader, daemon=True)
            stdout_thread.start()
            stderr_thread.start()

            while True:
                if await request.is_disconnected():
                    return
                if time.monotonic() - started > RUN_TIMEOUT_SECONDS:
                    log.error(
                        "Hermes timeout diagnostics run_id=%s profile=%s "
                        "user_id=%s elapsed_seconds=%.1f process_running=%s "
                        "returncode=%s stdout_tail=%s stderr_tail=%s",
                        rid,
                        conv["hermes_profile"],
                        body.user_id,
                        time.monotonic() - started,
                        process is not None and process.poll() is None,
                        process.poll() if process is not None else None,
                        stdout_tail[-10:],
                        stderr_tail[-10:],
                    )
                    raise TimeoutError("Hermes response timed out")
                try:
                    typ, payload = await asyncio.to_thread(q.get, True, 0.5)
                except queue.Empty:
                    yield ": heartbeat\n\n"
                    continue
                if typ == "eof":
                    break
                try:
                    raw = json.loads(payload)
                except (ValueError, TypeError):
                    log.debug("Ignoring non-JSON Hermes stdout line")
                    continue
                if not isinstance(raw, dict):
                    continue
                event = parse_event(raw, rid)
                if event is None:
                    continue
                kind = event["type"]

                if kind in ("tool.started", "tool.completed"):
                    tool_events.append({
                        "type": kind, "tool": event["tool"],
                        "success": event.get("success"),
                        "tool_call_id": event.get("tool_call_id"),
                        "error": event.get("error"),
                    })
                    if (
                        QUERY_TOOL_RE.search(str(event["tool"]))
                        or is_query_tool(event["tool"])
                    ):
                        if kind == "tool.started":
                            db_query_invoked = True
                        elif kind == "tool.completed" and event.get("success"):
                            db_query_succeeded = True
                            yield sse({
                                "type": "activity.update", "run_id": rid,
                                "stage": "query_verified",
                                "content": "PostgreSQL query completed successfully",
                            })
                            # Release any text buffered before the successful query.
                            for chunk in pending_chunks:
                                yield sse({"type": "message.delta", "run_id": rid, "content": chunk})
                            pending_chunks.clear()
                    yield sse(event)
                elif kind == "message.delta":
                    chunk = event["content"]
                    if chunk:
                        chunks.append(chunk)
                        if db_query_succeeded:
                            yield sse(event)
                        else:
                            # Do not expose operational claims before database verification.
                            pending_chunks.append(chunk)
                elif kind == "session.started":
                    if event.get("session_id"):
                        final_session = event["session_id"]
                    yield sse(event)
                elif kind == "message.completed":
                    result_seen = True
                    final_text = event["content"]
                    final_session = event.get("session_id") or final_session
                    exit_code = event.get("exit_code")
                else:
                    yield sse(event)

            # stdout EOF means the CLI has closed stdout; wait with a timeout.
            remaining = max(0.1, RUN_TIMEOUT_SECONDS - (time.monotonic() - started))
            try:
                await asyncio.wait_for(asyncio.to_thread(process.wait), timeout=remaining)
            except asyncio.TimeoutError as exc:
                raise TimeoutError("Hermes did not exit before timeout") from exc

            if not result_seen or process.returncode != 0 or exit_code not in (0, None):
                yield sse({
                    "type": "run.error", "run_id": rid,
                    "message": "Hermes did not finish successfully",
                    "exit_code": process.returncode,
                })
                return
            if not (db_query_invoked and db_query_succeeded):
                observed_tools = ", ".join(
                    f"{item.get('type')}:{item.get('tool')}={item.get('success')}"
                    for item in tool_events
                ) or "none"
                yield sse({
                    "type": "run.error", "run_id": rid,
                    "message": (
                        "No successful PostgreSQL data-query tool call was observed; "
                        f"answer withheld. Observed tools: {observed_tools[:1000]}"
                    ),
                })
                return

            answer = final_text or "".join(chunks)
            if not chunks and answer:
                yield sse({"type": "message.delta", "run_id": rid, "content": answer})
            final_session = final_session or stderr_session["id"]

            # Persist before confirming success to the frontend.
            await asyncio.to_thread(
                persist_message, conversation_id, body.user_id,
                run_id, "assistant", answer, tool_events,
            )
            if final_session:
                def update_session():
                    with db_connect() as db:
                        db.execute(
                            "UPDATE public.hermes_sessions SET hermes_session_id=%s, "
                            "updated_at=NOW(),status='active' WHERE id=%s AND user_id=%s",
                            (final_session, conversation_id, body.user_id),
                        )
                        db.commit()
                await asyncio.to_thread(update_session)

            yield sse({
                "type": "message.completed", "run_id": rid,
                "content": answer, "session_id": final_session, "exit_code": exit_code,
            })
            yield sse({
                "type": "run.completed", "run_id": rid,
                "db_tool_verified": True,
                "duration_ms": round((time.monotonic() - started) * 1000),
            })
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if isinstance(exc, TimeoutError) and attempt < HERMES_RETRY_COUNT:
                log.warning(
                    "Hermes attempt %s timed out; retrying (%s/%s)",
                    attempt + 1, attempt + 2, HERMES_RETRY_COUNT + 1,
                )
                if process is not None and process.poll() is None:
                    process.kill()
                    await asyncio.to_thread(process.wait)
                yield sse({
                    "type": "activity.update", "run_id": rid,
                    "stage": "retrying",
                    "content": (
                        "Hermes timed out; retrying "
                        f"({attempt + 1}/{HERMES_RETRY_COUNT})"
                    ),
                })
                async for retry_event in events(attempt + 1, prepared=True):
                    yield retry_event
                return
            log.exception("Hermes run failed")
            yield sse({
                "type": "run.error", "run_id": rid,
                "message": (
                    "Hermes timed out after retries"
                    if isinstance(exc, TimeoutError)
                    else f"Hermes execution failed: {type(exc).__name__}"
                ),
            })
        finally:
            stopped.set()
            if process is not None:
                if process.poll() is None:
                    process.kill()
                await asyncio.to_thread(process.wait)
                for pipe in (process.stdout, process.stderr):
                    if pipe:
                        pipe.close()
            try:
                await asyncio.to_thread(
                    lambda: lock_db.execute(
                        "SELECT pg_advisory_unlock(hashtextextended(%s,0))",
                        (lock_key,),
                    )
                )
            finally:
                await asyncio.to_thread(lock_db.close)

    return StreamingResponse(
        events(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
