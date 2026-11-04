"""ASK-AI FastAPI SSE gateway backed by Hermes CLI and PostgreSQL.

Run from the hermes-agent project root:
    uvicorn app.main:app --host 127.0.0.1 --port 9123 --reload

The API streams Hermes text as SSE after a successful PostgreSQL data-query
result has been observed. It does not expose private model chain-of-thought.
"""
from __future__ import annotations

import asyncio
import contextlib
import hmac
import json
import logging
import logging.handlers
import os
import queue
import re
import signal
import subprocess
import threading
import time
import uuid
from contextvars import ContextVar
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from app.provisioning import (
    get_tenant_database_url,
    get_user_provisioning,
    provision_user_agent,
)
from app.hermes_command import hermes_command
from app.model_catalog import SettingsError, catalog_payload, resolve_run_settings
from app.schema_brief import get_schema_brief, invalidate_schema_brief
from config.settings import (
    ADMIN_DATABASE_URL,
    HERMES_API_KEY,
    HERMES_EXECUTABLE,
    HERMES_PROFILE,
    HERMES_RESUME_FLAG,
    HERMES_RETRY_COUNT,
    RUN_TIMEOUT_SECONDS,
    get_project_home,
    load_system_prompt,
)

PROJECT_HOME = get_project_home()

# Console + rotating file (logs/hermes-gateway.log) so a slow or failed request can be
# inspected afterwards. Timing lines are tagged "[timing]"; failures log the stderr tail.
_LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
_LOG_DIR.mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.handlers.RotatingFileHandler(
            _LOG_DIR / "hermes-gateway.log", maxBytes=5_000_000, backupCount=5, encoding="utf-8"
        ),
    ],
)
log = logging.getLogger("askai")


class RunTimer:
    """Logs how long each stage of one request took: total since start and since the last stage."""

    def __init__(self, label: str, **context):
        self.label = label
        self.context = " ".join(f"{k}={v}" for k, v in context.items())
        self.start = self.last = time.monotonic()

    def mark(self, stage: str, **info) -> None:
        now = time.monotonic()
        detail = " ".join(f"{k}={v}" for k, v in info.items())
        log.info(
            "[timing] %s %s stage=%s total=%.1fs step=%.1fs %s",
            self.label, self.context, stage, now - self.start, now - self.last, detail,
        )
        self.last = now


# ── Run journal ──────────────────────────────────────────────────────────────────────────
# The per-run story (question, thoughts, total time, tokens, errors) is written to ONE file by
# NanoSoft: nanosoft-ai-backend/hermes_advance.log. The gateway no longer keeps a second run log;
# its own errors still go to the application log (logs/hermes-gateway.log).
journal_log = logging.getLogger("askai.journal")
journal_log.addHandler(logging.NullHandler())
journal_log.propagate = False


def _one_line(value: object, limit: int) -> str:
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


class RunJournal:
    """One readable line per thing that happens in a run, tagged with the run and elapsed time."""

    def __init__(self, run_id: str, user_id: int):
        self.tag = f"run {run_id[:8]} user {user_id}"
        self.start = time.monotonic()
        self.last = "nothing yet"            # the most recent thing that happened

    def say(self, text: str) -> None:
        self.last = text
        journal_log.info("%s | +%6.1fs | %s", self.tag, time.monotonic() - self.start, text)


def _summarise_tool_output(output: object) -> str:
    """Turn a tool result into one readable sentence (success, rows, truncation, or the error)."""
    text = output if isinstance(output, str) else json.dumps(output, default=str)
    inner = None
    try:
        inner = json.loads(text)
        if isinstance(inner, dict) and isinstance(inner.get("result"), str):
            inner = json.loads(inner["result"])
    except ValueError:
        inner = None
    if isinstance(inner, dict) and "success" in inner:
        if not inner.get("success"):
            return f"FAILED - {_one_line(inner.get('error', 'no error text'), 400)}"
        rows = inner.get("rows") or []
        summary = f"OK - {inner.get('row_count', len(rows))} row(s)"
        if inner.get("truncated"):
            summary += ", TRUNCATED (more rows exist than were returned)"
        if len(rows) == 1:
            summary += f" -> {_one_line(json.dumps(rows[0], default=str), 160)}"
        elif rows:
            summary += f" (columns: {', '.join(map(str, inner.get('columns', [])))[:120]})"
        return summary
    # Hermes cuts long tool output (about 5,000 characters), which leaves invalid JSON. The
    # leading fields are still readable, so report what can be recovered.
    success = re.search(r'success\\*"\s*:\s*(true|false)', text)
    if success:
        if success.group(1) == "false":
            error = re.search(r'error\\*"\s*:\s*\\*"(.{0,300}?)\\*"', text)
            return f"FAILED - {error.group(1) if error else 'no error text recovered'}"
        count = re.search(r'row_count\\*"\s*:\s*(\d+)', text)
        return (f"OK - {count.group(1) if count else '?'} row(s) "
                "(output longer than Hermes keeps in its event stream; the full result went to the model)")
    return _one_line(text, 300)


def journal_raw_event(journal: RunJournal, raw: dict) -> None:
    """Describe one Hermes stream event in plain words."""
    kind = raw.get("type")
    name = str(raw.get("name") or raw.get("tool") or "tool").replace("mcp__postgres_query__", "")
    if kind == "system" and raw.get("subtype") == "init":
        journal.say(f"Hermes started: model {raw.get('model')}, session {raw.get('session_id')}")
    elif kind == "tool_use":
        args = raw.get("input") or {}
        if isinstance(args, dict) and "query" in args:
            detail = "SQL: " + _one_line(args["query"], 600)
        else:
            detail = "arguments: " + _one_line(json.dumps(args, default=str), 300)
        journal.say(f"TOOL CALL  {name} | {detail}")
    elif kind == "tool_result":
        ms = raw.get("duration_ms")
        took = f" ({ms} ms)" if ms is not None else ""
        if raw.get("is_error"):
            journal.say(f"TOOL ERROR {name}{took} | {_one_line(raw.get('output') or raw.get('error') or '', 500)}")
        else:
            journal.say(f"TOOL RESULT {name}{took} | {_summarise_tool_output(raw.get('output'))}")
    elif kind == "reasoning":
        journal.say("THOUGHT: " + _one_line(raw.get("text") or "", 400))
    elif kind == "result":
        tokens = raw.get("tokens") or {}
        journal.say(
            f"Hermes finished: exit code {raw.get('exit_code')}, "
            f"tokens in/out {tokens.get('input')}/{tokens.get('output')}, "
            f"Hermes-reported time {raw.get('duration_ms')} ms"
        )


HERMES_WORKING_DIR = Path(os.getenv("HERMES_WORKING_DIR", str(PROJECT_HOME))).resolve()
# RUN_TIMEOUT_SECONDS and HERMES_RETRY_COUNT come from config/settings.py (one source of truth).
KEEPALIVE_SECONDS = 12          # silence before the client gets a real "still working" event
PROFILE_CHECK_TTL_SECONDS = 600  # how long a successful profile/MCP check is trusted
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
        # Keep the long-lived lock session from being dropped as idle during slow model runs.
        keepalives=1,
        keepalives_idle=30,
        keepalives_interval=10,
        keepalives_count=3,
    )


_pool: ConnectionPool | None = None
_pool_lock = threading.Lock()


def _db_pool() -> ConnectionPool:
    """The shared pool, created on first use."""
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                if not ADMIN_DATABASE_URL:
                    raise RuntimeError("ADMIN_DATABASE_URL is not configured")
                pool = ConnectionPool(
                    ADMIN_DATABASE_URL,
                    min_size=1,
                    max_size=6,
                    kwargs={
                        "row_factory": dict_row,
                        "connect_timeout": 10,
                        # A connection that sat idle can be silently dropped on the way to the
                        # remote database; keepalives find that early, and idle ones are recycled.
                        "keepalives": 1,
                        "keepalives_idle": 30,
                        "keepalives_interval": 10,
                        "keepalives_count": 3,
                    },
                    max_idle=90,
                    check=ConnectionPool.check_connection,
                    name="askai-gateway",
                    open=False,
                )
                pool.open(wait=False)
                _pool = pool
    return _pool


@contextlib.contextmanager
def db_pooled():
    """Pooled connection for short per-request queries: `with db_pooled() as db:`.

    Commits on success, rolls back on error and returns the connection to the pool.
    If the pool cannot supply a healthy connection within a few seconds (for example a
    stale one to the remote database), a direct connection is used instead so the request
    does not fail. The conversation advisory lock does NOT use this; it needs its own
    dedicated session for the whole run (db_connect).
    """
    with contextlib.ExitStack() as stack:
        try:
            conn = stack.enter_context(_db_pool().connection(timeout=8))
        except (PoolTimeout, psycopg.OperationalError):
            log.warning("[db] pooled connection unavailable; using a direct connection for this call")
            conn = stack.enter_context(db_connect())
        yield conn


# One request looks up the user's agent several times (conversation, profile check, run).
# Within a request those lookups share one result; a new request always asks the database,
# so a deactivated user is refused on the very next request.
_request_agents: ContextVar[dict | None] = ContextVar("askai_request_agents", default=None)

# user_id -> time.monotonic() of the last successful "profile exists + MCP registered" check.
_profile_checked: dict[int, float] = {}


def invalidate_profile_cache(user_id: int) -> None:
    _profile_checked.pop(user_id, None)


def kill_process_tree(process) -> None:
    """Kill the hermes process and the children it started (the postgre_mcp server),
    so no orphan MCP process keeps a database connection open."""
    if process is None or process.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(process.pid)],
                capture_output=True, timeout=15, check=False,
            )
        else:
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
    except Exception:
        log.warning("Could not kill process tree for pid=%s; killing the process only", process.pid)
    finally:
        if process.poll() is None:
            process.kill()


@app.on_event("shutdown")
def _close_db_pool() -> None:
    if _pool is not None:
        _pool.close()


class HermesEarlyExit(RuntimeError):
    """Hermes ended before producing any event or tool call (safe to retry)."""


def _looks_like_missing_profile(lines: list[str]) -> bool:
    """True when Hermes output says the profile itself is missing, so the cached check is stale."""
    text = " ".join(lines).lower()
    return "profile" in text and ("not found" in text or "does not exist" in text or "no such" in text)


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
    # Optional per-request model and thinking setting (validated against config/agent.yaml).
    model: str | None = None
    reasoning_budget: Any = None     # Gemini 2.5 models: a token budget
    reasoning_level: Any = None      # Gemini 3 models: a thinking level


class BackendStreamRequest(BaseModel):
    """Request accepted from the NanoSoft backend stream proxy."""

    user_id: int = Field(ge=1)
    message: str = Field(min_length=1, max_length=12000)
    conversation_id: uuid.UUID | None = None
    session_id: str | None = None
    model: str | None = None
    reasoning_budget: Any = None
    reasoning_level: Any = None
    # The user's saved defaults ({"model", "reasoning_budget", "reasoning_level"}), sent by NanoSoft,
    # which owns user settings. They apply only where the request itself gives no value.
    saved_defaults: dict | None = None


class SettingsCheckInput(BaseModel):
    """A model and thinking choice to validate (NanoSoft calls this before saving a user's defaults)."""

    model: str | None = None
    reasoning_budget: Any = None
    reasoning_level: Any = None


def agent_for(user_id: int):
    request_cache = _request_agents.get()
    if request_cache is not None and user_id in request_cache:
        return request_cache[user_id]
    with db_pooled() as db:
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

    agent = dict(row)
    if request_cache is not None:
        request_cache[user_id] = agent
    return agent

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
    session_id: str | None = None,
) -> dict:
    agent = agent_for(user_id)
    with db_pooled() as db:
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
    with db_pooled() as db:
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
    with db_pooled() as db:
        db.execute(
            "INSERT INTO public.askai_messages "
            "(conversation_id,user_id,run_id,role,content,tool_events) "
            "VALUES (%s,%s,%s,%s,%s,%s::jsonb)",
            (cid, user_id, run_id, role, content, json.dumps(tool_events or [])),
        )
        db.commit()


def recent_exchanges(cid, user_id):
    """Fetch the last five completed user/assistant pairs, oldest first."""
    with db_pooled() as db:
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


_verified_sessions: dict[str, float] = {}
SESSION_CHECK_TTL_SECONDS = 7200
_prepare_locks: dict[int, threading.Lock] = {}
_prepare_locks_guard = threading.Lock()


def ensure_user_agent(user_id: int) -> dict:
    """Make sure the user's Hermes agent exists. One caller per user at a time, so a question
    that arrives while the agent is being prepared in the background waits for it instead of
    starting a second provisioning."""
    with _prepare_locks_guard:
        lock = _prepare_locks.setdefault(user_id, threading.Lock())
    with lock:
        result = _ensure_user_agent(user_id)
        sync_system_prompt(result["profile"])
        return result


def sync_system_prompt(profile: str) -> bool:
    """Make the profile's SOUL.md match prompt/system.md; returns True when it was updated.

    Hermes reads SOUL.md from the profile, which setup copies from system.md once. Comparing on
    each request means an edit to system.md reaches every existing agent on its next run, with no
    restart and no re-provisioning.
    """
    local = os.environ.get("LOCALAPPDATA")
    home = (Path(local) / "hermes" if local else Path.home() / ".hermes") / "profiles" / profile
    if not home.is_dir():
        return False
    wanted = load_system_prompt()
    soul = home / "SOUL.md"
    try:
        if soul.read_text(encoding="utf-8") == wanted:
            return False
    except OSError:
        pass
    soul.write_text(wanted, encoding="utf-8")
    log.info("System prompt updated for profile %s", profile)
    return True


def _ensure_user_agent(user_id: int) -> dict:
    existing = get_user_provisioning(user_id)
    expected_profile = f"ask-ai-{user_id}"

    if (
        existing
        and existing["status"] == "active"
        and existing["hermes_profile"] == expected_profile
    ):
        # The two `hermes` subprocess checks are slow; trust a recent success.
        # (The database is_active check still runs on every request in agent_for.)
        checked_at = _profile_checked.get(user_id)
        if checked_at is not None and time.monotonic() - checked_at < PROFILE_CHECK_TTL_SECONDS:
            return {"created": False, "profile": expected_profile}
        if (
            hermes_profile_exists(expected_profile)
            and hermes_mcp_registered(expected_profile)
        ):
            _profile_checked[user_id] = time.monotonic()
            return {"created": False, "profile": expected_profile}

    # New or partially provisioned user:
    # Create/repair DB role, schema, profile and MCP.
    invalidate_profile_cache(user_id)
    result = provision_user_agent(user_id)
    invalidate_schema_brief(user_id)   # provisioning may have rebuilt the user's views
    _profile_checked[user_id] = time.monotonic()

    return {
        "created": result["operation"] == "created",
        "profile": result["hermes_profile"],
    }


def _normal_sql(text: object) -> str:
    return " ".join(str(text or "").split()).rstrip(";").lower()


def collect_run_results(user_id: int, started_at: float, tool_trace: list[dict]) -> list[dict]:
    """The complete rows of this run's own data queries.

    The MCP server keeps each successful postgres_query result for the user (Hermes's event stream
    cuts long output). Only entries finished during this run AND whose SQL this run actually
    issued are returned, so another run of the same user can never leak into this one.
    """
    issued = {_normal_sql(t.get("detail")) for t in tool_trace if is_query_tool(t.get("tool"))}
    try:
        entries = json.loads((_LOG_DIR / "query-results" / f"{user_id}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [
        {k: e.get(k) for k in ("sql", "columns", "rows", "row_count", "truncated")}
        for e in entries
        if e.get("finished_at", 0) >= started_at - 1 and _normal_sql(e.get("sql")) in issued
    ]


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
        event = {
            "type": "tool.started" if kind == "tool_use" else "tool.completed",
            "run_id": run_id, "tool": name,
            "tool_call_id": raw.get("id") or raw.get("tool_call_id"),
            "success": success,
            "error": raw.get("error") or raw.get("message"),
        }
        if kind == "tool_use":
            args = raw.get("input") or {}
            # The SQL itself for a query, otherwise the arguments (which table, which schema).
            event["detail"] = (
                str(args["query"])[:2000] if isinstance(args, dict) and "query" in args
                else _one_line(json.dumps(args, default=str), 300)
            )
        else:
            event["duration_ms"] = raw.get("duration_ms")
            event["summary"] = (
                _one_line(raw.get("output") or raw.get("error") or "", 300) if is_error
                else _summarise_tool_output(raw.get("output"))
            )
        return event
    if kind == "reasoning":
        # The model's thought summary (only present when run through agent/hermes_thoughts.py).
        return {"type": "reasoning.delta", "run_id": run_id, "content": raw.get("text") or ""}
    if kind == "text":
        return {"type": "message.delta", "run_id": run_id, "content": raw.get("text") or ""}
    if kind == "result":
        return {
            "type": "message.completed", "run_id": run_id,
            "content": raw.get("text") or "",
            "session_id": raw.get("session_id"),
            "exit_code": raw.get("exit_code"),
            "tokens": raw.get("tokens") or {},
            "duration_ms": raw.get("duration_ms"),
        }
    return None


def build_prompt(message: str, history: list[dict], schema_brief: str = "") -> str:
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
    if schema_brief:
        pieces.extend(["Schema orientation (verify if unsure):", schema_brief])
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
    # Work out this request's model and thinking setting now, so a bad value is a clear 400 before
    # anything streams: the request's own values, else the user's saved ones (sent by NanoSoft),
    # else the defaults.
    try:
        run_settings = resolve_run_settings(
            body.model, body.reasoning_budget, body.reasoning_level, body.saved_defaults
        )
    except SettingsError as exc:
        raise HTTPException(400, str(exc))

    async def events():
        run_id = str(uuid.uuid4())
        user_id = body.user_id
        _request_agents.set({})   # a fresh per-request agent lookup cache
        timer = RunTimer("stream", run=run_id[:8], user=user_id)
        timer.mark("request_in", message_chars=len(body.message))

        yield sse({
            "type": "run.started",
            "run_id": run_id,
            "user_id": user_id,
        })

        session_key = (body.session_id or "").strip()
        user_key = f"user:{user_id}"
        cache_key = f"{user_id}:{session_key}" if session_key else user_key
        now = time.monotonic()
        is_session_verified = False
        if cache_key in _verified_sessions and (now - _verified_sessions[cache_key] < SESSION_CHECK_TTL_SECONDS):
            is_session_verified = True
        elif user_key in _verified_sessions and (now - _verified_sessions[user_key] < SESSION_CHECK_TTL_SECONDS):
            is_session_verified = True
        elif session_key and session_key in _verified_sessions and (now - _verified_sessions[session_key] < SESSION_CHECK_TTL_SECONDS):
            is_session_verified = True

        try:
            if is_session_verified:
                expected_profile = f"ask-ai-{user_id}"
                result = {"created": False, "profile": expected_profile}
                req_cache = _request_agents.get()
                if req_cache is not None:
                    req_cache[user_id] = {
                        "user_id": user_id,
                        "hermes_profile": expected_profile,
                        "postgres_role": f"hermes_user_{user_id}",
                    }
                timer.mark("session_cached", session_id=session_key)
            else:
                yield sse({
                    "type": "activity.update",
                    "run_id": run_id,
                    "stage": "provisioning_check",
                    "content": "Checking Iqqra user environment",
                })
                # Provision before creating the conversation.
                result = await asyncio.to_thread(
                    ensure_user_agent, user_id
                )
                timer.mark("provisioning_checked", created=result["created"], profile=result["profile"])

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
                _verified_sessions[cache_key] = now
                _verified_sessions[user_key] = now
                if session_key:
                    _verified_sessions[session_key] = now

            if await request.is_disconnected():
                return

            conversation = await asyncio.to_thread(
                create_conversation_for_user,
                user_id,
                body.conversation_id,
            )

            conversation_id = conversation["conversation_id"]
            timer.mark("conversation_ready", conversation=str(conversation_id)[:8])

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
                model=run_settings.model,
                reasoning_budget=run_settings.thinking_value if run_settings.thinking_kind == "budget" else None,
                reasoning_level=run_settings.thinking_value if run_settings.thinking_kind == "level" else None,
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
            timer.mark("forwarding_hermes_stream")
            async for chunk in response.body_iterator:
                if await request.is_disconnected():
                    log.warning(
                        "[timing] stream run=%s user=%s caller disconnected after %.1fs",
                        run_id[:8], user_id, time.monotonic() - timer.start,
                    )
                    break
                yield chunk
            timer.mark("stream_closed")

        except asyncio.CancelledError:
            log.warning(
                "[timing] stream run=%s user=%s cancelled after %.1fs (caller closed the connection)",
                run_id[:8], user_id, time.monotonic() - timer.start,
            )
            raise

        except Exception:
            log.exception(
                "ASK-AI request failed for user_id=%s run=%s after %.1fs",
                user_id, run_id[:8], time.monotonic() - timer.start,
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
@app.get("/models", dependencies=[Depends(require_token)])
def list_models():
    """The models a request may choose and the thinking setting each one accepts."""
    return catalog_payload()


@app.post("/settings/check", dependencies=[Depends(require_token)])
def check_settings(body: SettingsCheckInput):
    """Validate a model and thinking choice and return it in its final form.

    NanoSoft calls this before saving a user's defaults, so the rules (which models exist, which
    budgets or levels each accepts) stay in one place: config/agent.yaml, read by this service.
    """
    try:
        chosen = resolve_run_settings(body.model, body.reasoning_budget, body.reasoning_level)
    except SettingsError as exc:
        raise HTTPException(400, str(exc))
    return {
        "model": chosen.model,
        "reasoning_budget": chosen.thinking_value if chosen.thinking_kind == "budget" else None,
        "reasoning_level": chosen.thinking_value if chosen.thinking_kind == "level" else None,
    }


@app.post("/admin/prepare-user/{user_id}", dependencies=[Depends(require_token)])
async def prepare_user(user_id: int, refresh_schema: bool = False):
    """Create or verify a user's Hermes agent ahead of their first question.

    Called by the NanoSoft backend when a user logs in, so the (slow) first-time setup is done
    before they open Advance. Safe to call repeatedly: an agent that already exists is only
    verified, and that check is cached. `refresh_schema` drops the cached schema brief; the
    backend sets it once a user's data migration has finished so the brief reflects real data.
    """
    if user_id < 1:
        raise HTTPException(400, "A positive user_id is required")
    started = time.monotonic()
    try:
        result = await asyncio.to_thread(ensure_user_agent, user_id)
    except Exception:
        log.exception("[prepare] could not prepare the Hermes agent for user_id=%s", user_id)
        raise HTTPException(502, "Could not prepare the user's Hermes agent")
    if refresh_schema:
        invalidate_schema_brief(user_id)
    seconds = round(time.monotonic() - started, 1)
    log.info(
        "[prepare] user_id=%s profile=%s created=%s refresh_schema=%s in %.1fs",
        user_id, result["profile"], result["created"], refresh_schema, seconds,
    )
    journal_log.info("prepare user %s | agent %s (%s) in %.1fs",
                     user_id, result["profile"], "created" if result["created"] else "already existed", seconds)
    return {"user_id": user_id, "profile": result["profile"], "created": result["created"], "seconds": seconds}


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
    with db_pooled() as db:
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
    with db_pooled() as db:
        rows = db.execute(
            "SELECT role,content,tool_events,created_at "
            "FROM public.askai_messages WHERE conversation_id=%s AND user_id=%s ORDER BY id",
            (conversation_id, user_id),
        ).fetchall()
    return {"conversation": conv, "messages": rows}


@app.get("/conversations", dependencies=[Depends(require_token)])
def list_conversations(user_id: int):
    agent_for(user_id)
    with db_pooled() as db:
        rows = db.execute(
            "SELECT id,title,status,created_at,updated_at "
            "FROM public.hermes_sessions WHERE user_id=%s "
            "ORDER BY updated_at DESC LIMIT 50",
            (user_id,),
        ).fetchall()
    return {"conversations": rows}


@app.post("/conversations/{conversation_id}/messages/stream", dependencies=[Depends(require_token)])
async def stream_message(conversation_id: uuid.UUID, body: ChatRequest, request: Request):
    # This run's model and thinking setting. It lives only in this request (flags and environment
    # of its own Hermes process); the shared profile is never changed, so concurrent requests from
    # different users can use different models safely.
    try:
        run_settings = resolve_run_settings(body.model, body.reasoning_budget, body.reasoning_level)
    except SettingsError as exc:
        raise HTTPException(400, str(exc))
    if _request_agents.get() is None:
        _request_agents.set({})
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
    timer = RunTimer("hermes", run=rid[:8], user=body.user_id, conv=str(conversation_id)[:8])
    journal = RunJournal(rid, body.user_id)
    timer.mark("lock_acquired")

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
        events_seen = 0
        run_model = run_settings.model       # replaced by the model Hermes reports in its init event
        run_tokens: dict = {}
        hermes_ms = None
        tool_trace: list[dict] = []          # one entry per tool call, for the run summary
        started = time.monotonic()
        started_at = time.time()             # wall clock, to match the MCP server's saved results

        try:
            if not prepared:
                history = await asyncio.to_thread(recent_exchanges, conversation_id, body.user_id)
                timer.mark("history_loaded", exchanges=len(history))
                try:
                    schema_brief = await asyncio.to_thread(get_schema_brief, body.user_id)
                except Exception:
                    log.exception("[schema_brief] unavailable; continuing without it")
                    schema_brief = ""
                timer.mark("schema_brief", chars=len(schema_brief))
                prompt = build_prompt(body.message, history, schema_brief)
                await asyncio.to_thread(
                    persist_message, conversation_id, body.user_id, run_id, "user", body.message
                )
                timer.mark("prompt_ready", prompt_chars=len(prompt))
                journal.say(f'QUESTION: "{_one_line(body.message, 300)}"')
                journal.say(
                    f"Context sent to the model: {len(history)} earlier exchange(s), "
                    + (f"schema brief of {len(schema_brief)} characters" if schema_brief
                       else "NO schema brief (not ready yet, so the model must discover the schema itself)")
                    + f"; prompt {len(prompt)} characters"
                )
                yield sse({"type": "run.started", "run_id": rid, "conversation_id": str(conversation_id)})
                yield sse({
                    "type": "activity.update", "run_id": rid,
                    "stage": "reading", "content": "Restored recent conversation context",
                })
            if prompt is None:
                raise RuntimeError("Hermes retry prompt was not prepared")
            agent_config = agent_for(body.user_id)

            command = hermes_command([
                "-p", agent_config["hermes_profile"], "chat",
                "--oneshot", "-q", prompt, "--format", "stream-json",
                *run_settings.hermes_args(),
            ])
            if conv["hermes_session_id"]:
                command.extend([HERMES_RESUME_FLAG, conv["hermes_session_id"]])
            if not HERMES_WORKING_DIR.is_dir():
                raise RuntimeError(f"HERMES_WORKING_DIR does not exist: {HERMES_WORKING_DIR}")

            process_environment = database_environment(body.user_id)
            process_environment.update(model_environment())
            process_environment.update(run_settings.hermes_env())
            journal.say(
                f"Model for this run: {run_settings.model}, thinking {run_settings.thinking_kind} "
                f"{run_settings.thinking_value}"
            )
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
                start_new_session=(os.name != "nt"),
            )
            timer.mark(
                "hermes_process_started", attempt=attempt + 1, pid=process.pid,
                resumed=bool(conv["hermes_session_id"]),
                timeout_s=RUN_TIMEOUT_SECONDS, max_attempts=HERMES_RETRY_COUNT + 1,
            )
            journal.say(
                f"Starting Hermes (profile {agent_config['hermes_profile']}, attempt {attempt + 1}, "
                f"time limit {RUN_TIMEOUT_SECONDS}s)"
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
                            log.error("[hermes stderr] run=%s %s", rid[:8], message[:400])
                        else:
                            # Model retries, rate limits (429) and slow-provider warnings show up here.
                            log.info("[hermes stderr] run=%s %s", rid[:8], message[:300])
                except Exception:
                    log.exception("Hermes stderr reader failed")

            stdout_thread = threading.Thread(target=stdout_reader, daemon=True)
            stderr_thread = threading.Thread(target=stderr_reader, daemon=True)
            stdout_thread.start()
            stderr_thread.start()

            last_event = "none yet"
            last_event_at = time.monotonic()
            next_silence_log = last_event_at + 20
            last_keepalive_at = last_event_at
            tool_started_at: dict[str, float] = {}
            first_text_seen = False

            while True:
                if await request.is_disconnected():
                    timer.mark("caller_disconnected", last_event=last_event)
                    journal.say(
                        "STOPPED: the caller (NanoSoft or the browser) closed the connection, so this run "
                        f"was abandoned. Last thing that happened: {journal.last}"
                    )
                    return
                if time.monotonic() - started > RUN_TIMEOUT_SECONDS:
                    timer.mark("timeout", last_event=last_event, tools_seen=len(tool_events))
                    quiet_for = time.monotonic() - last_event_at
                    if tool_started_at:
                        pending = ", ".join(sorted(tool_started_at))
                        waiting_on = f"a tool call that never returned ({pending})"
                    elif last_event == "none yet":
                        waiting_on = "Hermes itself, which produced no output at all"
                    else:
                        waiting_on = "the model, which was thinking and had no tool call running"
                    journal.say(
                        f"TIMEOUT: no final answer after {RUN_TIMEOUT_SECONDS}s. Silent for {quiet_for:.0f}s, "
                        f"waiting on {waiting_on}. Last thing that happened: {journal.last}. "
                        f"Tool events so far: {len(tool_events)}."
                    )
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
                    now = time.monotonic()
                    if now >= next_silence_log:
                        # Long gaps here are model "thinking" time or provider retries, not the database.
                        log.info(
                            "[timing] hermes run=%s waiting: no output for %.0fs (last event: %s)",
                            rid[:8], now - last_event_at, last_event,
                        )
                        next_silence_log = now + 20
                    if now - max(last_event_at, last_keepalive_at) >= KEEPALIVE_SECONDS:
                        # A real event (not only an SSE comment) so every hop up to the browser
                        # sees traffic. The text states a fact; it does not invent progress.
                        last_keepalive_at = now
                        yield sse({
                            "type": "activity.update", "run_id": rid, "stage": "working",
                            "content": f"Model is working ({int(now - started)}s elapsed)",
                        })
                    yield ": heartbeat\n\n"
                    continue
                if typ == "eof":
                    timer.mark("hermes_stdout_closed")
                    break
                try:
                    raw = json.loads(payload)
                except (ValueError, TypeError):
                    # Plain-text lines from Hermes are usually warnings; they are worth reading.
                    notice = (payload or "").strip()
                    if notice:
                        journal.say("Hermes notice: " + _one_line(notice, 300))
                    continue
                if not isinstance(raw, dict):
                    continue
                journal_raw_event(journal, raw)
                event = parse_event(raw, rid)
                if event is None:
                    continue
                kind = event["type"]
                events_seen += 1
                last_event, last_event_at = kind, time.monotonic()
                next_silence_log = last_event_at + 20

                if kind == "session.started":
                    run_model = event.get("model") or run_model
                    timer.mark("hermes_session_started", model=event.get("model"))
                elif kind == "message.delta" and not first_text_seen and event.get("content"):
                    first_text_seen = True
                    timer.mark("first_text", db_query_succeeded=db_query_succeeded)
                elif kind in ("tool.started", "tool.completed"):
                    call_key = str(event.get("tool_call_id") or event["tool"])
                    if kind == "tool.started":
                        tool_started_at[call_key] = time.monotonic()
                        timer.mark("tool_started", tool=event["tool"])
                    else:
                        began = tool_started_at.pop(call_key, None)
                        timer.mark(
                            "tool_completed", tool=event["tool"], success=event.get("success"),
                            tool_s=f"{time.monotonic() - began:.1f}" if began else "?",
                            error=str(event.get("error") or "")[:200] or "-",
                        )

                if kind == "tool.started":
                    tool_trace.append({"tool": event["tool"], "detail": event.get("detail"),
                                       "call": str(event.get("tool_call_id") or event["tool"])})
                elif kind == "tool.completed":
                    open_call = next(
                        (t for t in reversed(tool_trace)
                         if t["call"] == str(event.get("tool_call_id") or event["tool"]) and "ok" not in t),
                        None)
                    if open_call is not None:
                        open_call.update(ok=bool(event.get("success")), ms=event.get("duration_ms"),
                                         result=event.get("summary"))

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
                    run_tokens = event.get("tokens") or {}
                    hermes_ms = event.get("duration_ms")
                else:
                    yield sse(event)

            # stdout EOF means the CLI has closed stdout; wait with a timeout.
            remaining = max(0.1, RUN_TIMEOUT_SECONDS - (time.monotonic() - started))
            try:
                await asyncio.wait_for(asyncio.to_thread(process.wait), timeout=remaining)
            except asyncio.TimeoutError as exc:
                raise TimeoutError("Hermes did not exit before timeout") from exc
            timer.mark(
                "hermes_process_exited", returncode=process.returncode,
                result_seen=result_seen, db_query_invoked=db_query_invoked,
                db_query_succeeded=db_query_succeeded,
            )

            if not result_seen or process.returncode != 0 or exit_code not in (0, None):
                if _looks_like_missing_profile(stderr_tail + stdout_tail):
                    invalidate_profile_cache(body.user_id)
                journal.say(
                    f"FAILED: Hermes ended without a result (exit code {process.returncode}). "
                    f"Last stderr lines: {_one_line(' | '.join(stderr_tail[-3:]) or 'none', 300)}"
                )
                if events_seen == 0 and not tool_events:
                    raise HermesEarlyExit(
                        f"Hermes exited with code {process.returncode} before producing any output"
                    )
                log.error(
                    "[hermes failed] run=%s returncode=%s result_seen=%s stderr_tail=%s stdout_tail=%s",
                    rid[:8], process.returncode, result_seen, stderr_tail[-5:], stdout_tail[-5:],
                )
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
                log.error("[answer withheld] run=%s no successful data query. tools=%s", rid[:8], observed_tools[:500])
                failed_calls = [t for t in tool_events if t.get("type") == "tool.completed" and not t.get("success")]
                journal.say(
                    "ANSWER WITHHELD: the rule requires a successful PostgreSQL data query before an answer is "
                    + ("released, and none ran. " if not db_query_invoked
                       else "released, but the query that ran did not succeed. ")
                    + f"{len(failed_calls)} tool call(s) failed"
                    + (": " + ", ".join(str(t.get('tool')) for t in failed_calls[:6]) if failed_calls else "")
                    + ". Tools the model called: "
                    + (", ".join(dict.fromkeys(str(t.get('tool')) for t in tool_events)) or "none")
                    + ". See the TOOL ERROR / TOOL RESULT lines above for the reason."
                )
                held_back = final_text or "".join(chunks)
                if held_back:
                    journal.say(f'The reply that was held back: "{_one_line(held_back, 400)}"')
                yield sse({
                    "type": "run.error", "run_id": rid,
                    "message": (
                        "No successful PostgreSQL data-query tool call was observed; "
                        f"answer withheld. Observed tools: {observed_tools[:1000]}"
                    ),
                    # Lets the caller tell this case apart. The reply that was held back is passed
                    # along so a caller that decides the message needed no data (a greeting, say)
                    # can show it; nothing is released from here.
                    "code": "no_data_query",
                    "held_back_reply": held_back[:3000],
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
                    with db_pooled() as db:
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
            timer.mark("completed", tool_calls=len(tool_events) // 2, answer_chars=len(answer))
            journal.say(f'ANSWER ({len(answer)} chars): "{_one_line(answer, 400)}"')
            journal.say(
                f"DONE in {time.monotonic() - started:.1f}s with {len(tool_events) // 2} tool call(s); "
                "the answer is released to the caller"
            )
            total_ms = round((time.monotonic() - started) * 1000)
            tokens_in, tokens_out = run_tokens.get("input"), run_tokens.get("output")
            journal.say(
                f"SUMMARY model {run_model}, thinking {run_settings.thinking_kind} {run_settings.thinking_value}, "
                f"tokens in/out {tokens_in}/{tokens_out}, Hermes {hermes_ms} ms of {total_ms} ms total, "
                f"{len(tool_trace)} tool call(s)"
            )
            yield sse({
                "type": "run.summary", "run_id": rid,
                "model": run_model,
                "thinking": {"type": run_settings.thinking_kind, "value": run_settings.thinking_value},
                "tokens": {"input": tokens_in, "output": tokens_out},
                "hermes_ms": hermes_ms, "total_ms": total_ms,
                "tool_calls": [{k: v for k, v in t.items() if k != "call"} for t in tool_trace],
                "results": await asyncio.to_thread(collect_run_results, body.user_id, started_at, tool_trace),
            })
            yield sse({
                "type": "run.completed", "run_id": rid,
                "db_tool_verified": True,
                "duration_ms": round((time.monotonic() - started) * 1000),
            })
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if isinstance(exc, (TimeoutError, OSError, HermesEarlyExit)):
                # A failure here means Hermes may have left a stale or missing profile behind.
                if _looks_like_missing_profile(stderr_tail + stdout_tail):
                    invalidate_profile_cache(body.user_id)
            # Retry only when nothing has been received and no tool has run. A retry restarts
            # the whole run, so after any output or tool call it would only repeat the wait.
            if (
                isinstance(exc, (TimeoutError, OSError, HermesEarlyExit))
                and attempt < HERMES_RETRY_COUNT
                and events_seen == 0
                and not tool_events
            ):
                log.warning(
                    "Hermes attempt %s failed after %.0fs with no output (%s); retrying (%s/%s)",
                    attempt + 1, time.monotonic() - started, type(exc).__name__,
                    attempt + 2, HERMES_RETRY_COUNT + 1,
                )
                if process is not None and process.poll() is None:
                    await asyncio.to_thread(kill_process_tree, process)
                    await asyncio.to_thread(process.wait)
                yield sse({
                    "type": "activity.update", "run_id": rid,
                    "stage": "retrying",
                    "content": (
                        "Hermes did not respond; retrying "
                        f"({attempt + 1}/{HERMES_RETRY_COUNT})"
                    ),
                })
                async for retry_event in events(attempt + 1, prepared=True):
                    yield retry_event
                return
            timer.mark("failed", error=type(exc).__name__, attempt=attempt + 1)
            journal.say(
                f"FAILED: {type(exc).__name__}: {_one_line(exc, 300) or '(no message)'}. "
                f"Last thing that happened: {journal.last}"
            )
            log.exception("Hermes run failed")
            yield sse({
                "type": "run.error", "run_id": rid,
                "message": (
                    f"The model did not finish within {RUN_TIMEOUT_SECONDS} seconds"
                    if isinstance(exc, TimeoutError)
                    else f"Hermes execution failed: {type(exc).__name__}"
                ),
            })
        finally:
            stopped.set()
            if process is not None:
                if process.poll() is None:
                    await asyncio.to_thread(kill_process_tree, process)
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
            except psycopg.Error:
                # A session-level lock is released when its connection closes, so a dropped
                # connection here must not hide the run's real outcome (e.g. the timeout message).
                log.warning("Advisory unlock failed (connection dropped); the lock is released with the session")
            finally:
                await asyncio.to_thread(lock_db.close)

    return StreamingResponse(
        events(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
