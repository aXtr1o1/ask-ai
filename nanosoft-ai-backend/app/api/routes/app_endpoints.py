from fastapi import APIRouter, HTTPException
import logging
import asyncio
import time
import psycopg2
from app.models.schemas import (
    SessionRequest, 
    ClientInsertionRequest, 
    UserLimitsUpdate
)
from app.services.session_service import get_sessions_for_user, get_chat_history_for_session
from app.services.postgres_service import save_session_to_postgres_service
from app.state import frontend_saved_sessions
from app.api.database.postgres_client import get_db_cursor
from app.services.sync.migrate_user import migrate_user
from app.services.hermes_client import HermesClient
from app.config import settings
from app.services.user_profile_service import (
    get_or_create_user_profile,
    get_user_usage_stats,
    get_user_profile,
    update_user_limits,
)

logger = logging.getLogger('app_endpoints')
app_endpoints_router = APIRouter()

@app_endpoints_router.post("/session")
async def sessions_endpoint(request: SessionRequest):
    user_name  = request.userName.strip()
    session_id = request.sessionId.strip()
    incoming_history = request.chatHistory or []

    if not user_name:
        logger.info("invalid user name")
        raise HTTPException(status_code=400, detail="userName is required")

    
    # ── Case 1: chatHistory present → save session to PostgreSQL ──
    if incoming_history:
        logger.info(
            f"💾 Saving chat history | user_name={user_name} | "
            f"session_id={session_id} | messages={len(incoming_history)}"
        )

        # Convert flat message list [{role,user/ai,text}] → [{query, assistant}] pairs
        history_pairs = []
        pending_query = None
        pending_is_audio = False

        for msg in incoming_history:
            role = (msg.role or "").lower()

            if role == "user":
                pending_query = msg.text or ""
                pending_is_audio = getattr(msg, "isAudio", False)

            elif role == "ai":
                if pending_query is not None:
                    history_entry = {
                        "query": pending_query,
                        "assistant": msg.text or "",
                        "is_audio": pending_is_audio,
                        "context": msg.text or ""
                    }

                    # Preserve Advanced Ask-AI response data
                    if getattr(msg, "isAdvance", False):
                        history_entry["is_advance"] = True
                        history_entry["advance_result"] = getattr(
                            msg, "advance_result", None
                        )

                    history_pairs.append(history_entry)

                    pending_query = None
                    pending_is_audio = False

        # If conversation ended with a user message but no assistant reply,
        # still persist it with empty assistant text so it's not lost.
        if pending_query:
            history_pairs.append({
                "query": pending_query,
                "assistant": ""
            })

        await save_session_to_postgres_service(
            session_id=session_id,
            user_name=user_name,
            history=history_pairs,
            group_name=request.group_name,
            is_space_booking=request.isSpaceBooking or False,
            is_advance=request.isAdvanceAskAI or False
        )

        # Mark this session as saved by frontend
        # So WebSocketDisconnect will NOT save it again
        frontend_saved_sessions.add(session_id)

        logger.info(
            f"🏷️ Marked session as frontend-saved | session={session_id}"
        )

        return {
            "user_name": user_name,
            "session_id": session_id,
            "type": "saved",
            "messages": len(history_pairs)
        }

    # ── Case 2: session_id is empty → return all sessions for user ──
    if not session_id:
        logger.info(f"📋 Fetching all sessions | user_name={user_name}")
        sessions = await get_sessions_for_user(user_name)
        return {
            "user_name": user_name,
            "type":      "sessions",
            "sessions":  sessions
        }

    # ── Case 3: session_id is provided → return chat history ──
    logger.info(f"💬 Fetching chat history | user_name={user_name} | session_id={session_id}")
    history = await get_chat_history_for_session(user_name, session_id)
    return {
        "user_name":     user_name,
        "session_id":    session_id,
        "type":          "history",
        "chat_history":  history
    }
#added by sudharshan for renmaing the session

@app_endpoints_router.post("/session/rename")
async def rename_session_endpoint(payload: dict):
    user_name = str(payload.get("userName", "")).strip()
    session_id = str(payload.get("sessionId", "")).strip()
    title = str(payload.get("title", "")).strip()

    if not user_name or not session_id or not title:
        raise HTTPException(status_code=400, detail="userName, sessionId and title are required")

    from app.services.postgres_service import update_session_title
    ok = await update_session_title(session_id, user_name, title)
    if not ok:
        raise HTTPException(status_code=500, detail="Failed to update session title")
    return {"status": "ok", "sessionId": session_id, "title": title}

#added by sudharshan for deleting the session
@app_endpoints_router.post("/session/delete")
async def delete_session_endpoint(payload: dict):
    user_name = str(payload.get("userName", "")).strip()
    session_id = str(payload.get("sessionId", "")).strip()

    if not user_name or not session_id:
        raise HTTPException(status_code=400, detail="userName and sessionId are required")

    from app.services.postgres_service import delete_session_from_postgres
    ok = await delete_session_from_postgres(session_id, user_name)
    if not ok:
        raise HTTPException(status_code=500, detail="Failed to delete session")
    return {"status": "ok", "sessionId": session_id}
    
@app_endpoints_router.post("/sessions/pin")
async def pin_session_endpoint(payload: dict):
    user_name = str(payload.get("userName", "")).strip()
    session_id = str(payload.get("sessionId", "")).strip()
    is_pinned = bool(payload.get("isPinned", False))

    if not user_name or not session_id:
        raise HTTPException(status_code=400, detail="userName and sessionId are required")

    from app.services.postgres_service import toggle_pin_session
    ok = await toggle_pin_session(session_id, user_name, is_pinned)
    if not ok:
        raise HTTPException(status_code=404, detail="Chat session not found for this user")
    return {"status": "ok", "sessionId": session_id, "isPinned": is_pinned}

@app_endpoints_router.post("/sessions/archive")
async def archive_session_endpoint(payload: dict):
    user_name = str(payload.get("userName", "")).strip()
    session_id = str(payload.get("sessionId", "")).strip()
    is_archived = bool(payload.get("isArchived", False))

    if not user_name or not session_id:
        raise HTTPException(status_code=400, detail="userName and sessionId are required")

    from app.services.postgres_service import toggle_archive_session
    ok = await toggle_archive_session(session_id, user_name, is_archived)
    if not ok:
        raise HTTPException(status_code=404, detail="Chat session not found for this user")
    return {"status": "ok", "sessionId": session_id, "isArchived": is_archived}

@app_endpoints_router.post("/sessions/share")
async def share_session_endpoint(payload: dict):
    user_name = str(payload.get("userName", "")).strip()
    session_id = str(payload.get("sessionId", "")).strip()
    is_public = bool(payload.get("isPublic", False))

    if not user_name or not session_id:
        raise HTTPException(status_code=400, detail="userName and sessionId are required")

    from app.services.postgres_service import toggle_session_public
    ok = await toggle_session_public(session_id, user_name, is_public)
    if not ok:
        raise HTTPException(status_code=404, detail="Chat session not found for this user")
    return {"status": "ok", "sessionId": session_id, "isPublic": is_public}

#  changes done by megnathan: Added share code generation and import endpoints */
@app_endpoints_router.post("/sessions/generate-share-code")
async def generate_share_code_endpoint(payload: dict):
    session_id = str(payload.get("sessionId", "")).strip()
    user_name = str(payload.get("userName", "")).strip()
    if not session_id or not user_name:
        raise HTTPException(status_code=400, detail="sessionId and userName are required")
    from app.services.session_service import generate_share_code
    code = await generate_share_code(session_id, user_name)
    if not code:
        raise HTTPException(status_code=500, detail="Failed to generate share code")
    return {"status": "ok", "shareCode": code}

@app_endpoints_router.post("/sessions/import-by-code")
async def import_by_code_endpoint(payload: dict):
    share_code = str(payload.get("shareCode", "")).strip()
    current_user = str(payload.get("userName", "")).strip()
    if not share_code or not current_user:
        raise HTTPException(status_code=400, detail="shareCode and userName are required")
    from app.services.session_service import import_session_by_code
    new_session_id = await import_session_by_code(share_code, current_user)
    if not new_session_id:
        raise HTTPException(status_code=404, detail="Invalid or Expired share code ")
    # The code opens the original shared session; retain the old response key for compatibility.
    return {"status": "ok", "sessionId": new_session_id, "newSessionId": new_session_id}


@app_endpoints_router.post("/folder/create")
async def create_folder_endpoint(payload: dict):
    user_name = str(payload.get("userName", "")).strip()
    folder_name = str(payload.get("folderName", "")).strip()

    if not user_name or not folder_name:
        raise HTTPException(status_code=400, detail="userName and folderName are required")

    from app.services.postgres_service import create_folder
    ok = await create_folder(user_name, folder_name)
    if not ok:
        raise HTTPException(status_code=500, detail="Failed to create folder")
    return {"status": "ok", "folderName": folder_name}


@app_endpoints_router.post("/folder/rename")
async def rename_folder_endpoint(payload: dict):
    user_name = str(payload.get("userName", "")).strip()
    old_folder_name = str(payload.get("oldFolderName", "")).strip()
    new_folder_name = str(payload.get("newFolderName", "")).strip()

    if not user_name or not old_folder_name or not new_folder_name:
        raise HTTPException(status_code=400, detail="userName, oldFolderName and newFolderName are required")

    from app.services.postgres_service import rename_folder
    ok = await rename_folder(user_name, old_folder_name, new_folder_name)
    if not ok:
        raise HTTPException(status_code=500, detail="Failed to rename folder")
    return {"status": "ok", "oldFolderName": old_folder_name, "newFolderName": new_folder_name}


@app_endpoints_router.post("/folder/delete")
async def delete_folder_endpoint(payload: dict):
    user_name = str(payload.get("userName", "")).strip()
    folder_name = str(payload.get("folderName", "")).strip()

    if not user_name or not folder_name:
        raise HTTPException(status_code=400, detail="userName and folderName are required")

    from app.services.postgres_service import delete_folder
    ok = await delete_folder(user_name, folder_name)
    if not ok:
        raise HTTPException(status_code=500, detail="Failed to delete folder")
    return {"status": "ok", "folderName": folder_name}


@app_endpoints_router.get("/folders/{user_name}")
async def get_folders_endpoint(user_name: str):
    if not user_name:
        raise HTTPException(status_code=400, detail="userName is required")

    from app.services.postgres_service import get_folders
    folders = await get_folders(user_name)
    return {"status": "ok", "folders": folders}


@app_endpoints_router.get("/share/history")
async def get_shared_history(sessionId: str, owner: str = None):
    from app.services.postgres_service import get_public_chat_history
    shared_session = await get_public_chat_history(sessionId, owner)
    if shared_session is None:
        raise HTTPException(status_code=404, detail="Shared session not found or private")
    return {"status": "ok", **shared_session}
    
# Concurrency lock & tracker for active migrations: (client_name, user_id) -> asyncio.Task
_active_migrations: dict[tuple[str, int], asyncio.Task] = {}
_active_migrations_lock = asyncio.Lock()

# Hermes agent preparation runs in the background; keep the tasks referenced until they finish.
_hermes_prepare_tasks: dict[int, asyncio.Task] = {}
_hermes_prepared_at: dict[int, float] = {}       # user -> when the agent was last confirmed ready
_HERMES_PREPARE_RECHECK_SECONDS = 300            # do not ask the gateway again within this time


def schedule_hermes_prepare(user_id: int, *, refresh_schema: bool = False) -> None:
    """Create or verify the user's Hermes agent in the background.

    Called at login (and again once data migration finishes) so the slow first-time setup is
    done before the user opens Advance ASK-AI. Never raises and never delays the caller: if Hermes
    is off or unreachable, the first Advance question simply sets the agent up as before.
    """
    if not settings.HERMES_ENABLED or not settings.HERMES_API_URL or not settings.HERMES_API_KEY:
        return
    hermes_user_id = settings.HERMES_USER_ID_MAP.get(user_id, user_id)
    running = _hermes_prepare_tasks.get(hermes_user_id)
    if running is not None and not running.done():
        return                                      # already being prepared
    last_ok = _hermes_prepared_at.get(hermes_user_id)
    if not refresh_schema and last_ok is not None and time.monotonic() - last_ok < _HERMES_PREPARE_RECHECK_SECONDS:
        return                                      # checked recently; page loads and polling call this often

    async def _run() -> None:
        try:
            result = await HermesClient().prepare_user(hermes_user_id, refresh_schema=refresh_schema)
            _hermes_prepared_at[hermes_user_id] = time.monotonic()
            logger.info(
                "🤖 Hermes agent ready | user_id=%s | profile=%s | created=%s | %ss",
                hermes_user_id, result.get("profile"), result.get("created"), result.get("seconds"),
            )
        except Exception as exc:
            logger.warning(
                "⚠️ Could not pre-create the Hermes agent for user_id=%s (it will be created on their "
                "first Advance question instead): %s", hermes_user_id, exc,
            )

    _hermes_prepare_tasks[hermes_user_id] = asyncio.create_task(_run())


def is_migration_in_progress(client_name: str, user_id: int | str) -> bool:
    """Check if an initial data migration is currently running for this client."""
    try:
        uid = int(user_id)
        return (client_name.strip(), uid) in _active_migrations
    except Exception:
        return False


@app_endpoints_router.post("/client_insertion")
async def client_insertion(request: ClientInsertionRequest, wait: bool = False):
    userId     = request.userId.strip()
    userName   = request.userName.strip()
    email      = request.email.strip() if request.email else None
    service    = request.service.strip()
    client_name = request.clientName.strip()
    token      = request.token.strip() 

    logger.info(f"Received client insertion request | client_name={client_name} | userId={userId} | userName={userName} | service={service} | email={email}")
    logger.info(f"Token received from client insertion endpoint (length={len(token)})")

    if not userId or not userName:
        logger.info("invalid client insertion payload")
        raise HTTPException(status_code=400, detail="userId and userName are required")

    try:
        user_id_int = int(userId)
    except ValueError:
        raise HTTPException(status_code=400, detail="userId must be an integer or integer string")

    migration_key = (client_name, user_id_int)

    def _lookup_client():
        with get_db_cursor() as cur:
            cur.execute(
                """
                SELECT client_name, base_url, user_id, user_name, jwt_token, last_synced_at
                FROM client_sync_config
                WHERE client_name = %s
                AND user_id = %s
                LIMIT 1
                """,
                (client_name, user_id_int),
            )
            return cur.fetchone()

    try:
        row = await asyncio.to_thread(_lookup_client)
        logger.info(f"Client sync config lookup result: {'found' if row else 'not found'} | client={client_name} | user_id={user_id_int}")

    except Exception as e:
        logger.error(
            f"❌ Failed to check client_sync_config | client_name = {client_name} | error={e}",
            exc_info=True,
        )
        raise HTTPException(status_code=500, detail="Database error while checking client configuration")

    try:
        profile = await asyncio.to_thread(
            get_or_create_user_profile,
            external_user_id=client_name,
            user_id=user_id_int,
            name=userName,
            email=email,
        )
    except Exception as e:
        logger.error(
            "❌ user profile creation failed | client=%s | error=%s",
            client_name,
            e,
            exc_info=True,
        )
        raise HTTPException(status_code=500, detail="User profile creation failed")

    # Create the user's Hermes agent now, in the background, so Advance ASK-AI is ready by the
    # time they send their first question. Runs for new and returning users (it is cheap when the
    # agent already exists) and never blocks or fails the login.
    schedule_hermes_prepare(user_id_int)

    # ── Old client — already exists ──
    if row:
        logger.info(f"Existing client record found | client={client_name} | user_id={row[2]}")
        client_name_val, base_url, db_user_id, db_user_name, db_jwt_token, last_synced_at = row
        return {
            "client_type": "old",
            "exists": True,
            "is_migrating": False,
            "status": "completed",
            "client": {
                "client_name": client_name_val,
                "base_url":    base_url,
                "user_id":     db_user_id,
                "user_name":   db_user_name,
                "token":       db_jwt_token,
            },
            "profile": profile,
        }

    # ── Concurrency check: If already migrating, do NOT start a new migration ──
    async with _active_migrations_lock:
        if migration_key in _active_migrations:
            logger.warning(
                f"⚠️ Migration ALREADY running for client={client_name} | user_id={userId}. Rejecting duplicate trigger."
            )
            existing_task = _active_migrations[migration_key]
            if wait:
                result = await existing_task
                return {
                    "client_type": "new",
                    "exists": False,
                    "is_migrating": False,
                    "status": "completed",
                    "client": {
                        "client_name": client_name,
                        "base_url":    service,
                        "user_id":     userId,
                        "user_name":   userName,
                        "service":     service,
                        "token":       token,
                    },
                    "profile": profile,
                    "migration": result,
                }
            return {
                "client_type": "new",
                "exists": False,
                "is_migrating": True,
                "status": "in_progress",
                "message": "Migration is already in progress for this client.",
                "client": {
                    "client_name": client_name,
                    "base_url":    service,
                    "user_id":     userId,
                    "user_name":   userName,
                    "service":     service,
                    "token":       token,
                },
                "profile": profile,
            }

        # ── New client — launch migration in background worker ──
        async def _run_migration_background():
            try:
                res = await asyncio.to_thread(
                    migrate_user,
                    client_name = client_name,
                    base_url    = service,
                    user_id     = user_id_int,
                    user_name   = userName,
                    jwt_token   = token,
                )
                logger.info(f"✅ migrate_user completed | client={client_name} | status={res.get('status')}")
                # The data is in now: have Hermes rebuild its map of this user's data, so it does not
                # describe the empty tables it may have seen while the migration was still running.
                schedule_hermes_prepare(user_id_int, refresh_schema=True)
                return res
            except Exception as ex:
                logger.error(f"❌ migrate_user failed | client={client_name}| user_id={userId}| error={ex}", exc_info=True)
                return {"status": "error", "error": str(ex)}
            finally:
                async with _active_migrations_lock:
                    _active_migrations.pop(migration_key, None)
                logger.info(f"🧹 Removed migration lock for client={client_name} | user_id={userId}")

        task = asyncio.create_task(_run_migration_background())
        _active_migrations[migration_key] = task

    logger.info(f"🚀 Started initial background migration for client={client_name} | user_id={userId}")

    if wait:
        result = await task
        return {
            "client_type": "new",
            "exists": False,
            "is_migrating": False,
            "status": "completed",
            "client": {
                "client_name": client_name,
                "base_url":    service,
                "user_id":     userId,
                "user_name":   userName,
                "service":     service,
                "token":       token,
            },
            "profile": profile,
            "migration": result,
        }

    return {
        "client_type": "new",
        "exists": False,
        "is_migrating": True,
        "status": "in_progress",
        "message": "Initial migration started in background.",
        "client": {
            "client_name": client_name,
            "base_url":    service,
            "user_id":     userId,
            "user_name":   userName,
            "service":     service,
            "token":       token,
        },
        "profile": profile,
    }


@app_endpoints_router.get("/migration_status/{client_name}/{user_id}")
async def get_migration_status(client_name: str, user_id: int):
    """Check if initial data migration is currently running, completed, or not started."""
    client_name = client_name.strip()
    key = (client_name, int(user_id))

    # The chat page calls this on every load, including when it is opened with
    # ?userName=...&clientName=...&userId=... (which never goes through client_insertion). Make
    # sure the user's Hermes agent exists; it is throttled, so repeated polls cost nothing.
    schedule_hermes_prepare(int(user_id))

    async with _active_migrations_lock:
        is_running = key in _active_migrations

    if is_running:
        return {
            "client_name": client_name,
            "user_id": user_id,
            "is_migrating": True,
            "status": "in_progress",
            "message": "Initial migration is currently in progress."
        }

    def _lookup_last_synced():
        with get_db_cursor() as cur:
            cur.execute(
                """
                SELECT last_synced_at
                FROM client_sync_config
                WHERE client_name = %s
                AND user_id = %s
                LIMIT 1
                """,
                (client_name, user_id),
            )
            return cur.fetchone()

    try:
        row = await asyncio.to_thread(_lookup_last_synced)
        if row:
            return {
                "client_name": client_name,
                "user_id": user_id,
                "is_migrating": False,
                "status": "completed",
                "last_synced_at": row[0].isoformat() if row[0] else None
            }
    except Exception as e:
        logger.error(f"Failed to check migration status: {e}", exc_info=True)

    return {
        "client_name": client_name,
        "user_id": user_id,
        "is_migrating": False,
        "status": "not_started"
    }



@app_endpoints_router.get("/usage/{external_user_id}/{user_id}", tags=["usage"])
async def get_usage_stats(external_user_id: str, user_id: int):

    if not external_user_id or user_id is None:
        raise HTTPException(status_code=400, detail="external_user_id and user_id are required")

    try:
        stats = await asyncio.to_thread(
            get_user_usage_stats,
            external_user_id.strip(),
            user_id
        )

        if not stats:
            raise HTTPException(
                status_code=404,
                detail=f"No usage data found for user: {user_id}"
            )

        return stats

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "❌ get_usage_stats failed | external_user_id=%s user_id=%s | error=%s",
            external_user_id, user_id, e
        )
        raise HTTPException(status_code=500, detail="Failed to fetch usage stats")
    
@app_endpoints_router.get(
    "/user/{organization}",
    tags=["user"],
    summary="Get user profile by organisation (external_user_id)",
)
async def get_user(
    organization: str,
):
    organization = organization.strip()

    if not organization:
        raise HTTPException(
            status_code=400,
            detail="organization is required",
        )

    try:
        user = await asyncio.to_thread(
            get_user_profile,
            organization,
        )

        if not user or len(user) == 0:
            raise HTTPException(
                status_code=404,
                detail=f"User not found: {organization}",
            )

        return {
            "status": "ok",
            "users": user,
        }

    except HTTPException:
        raise

    except Exception as e:
        logger.error(
            "❌ get_user failed | organization=%s | error=%s",
            organization,
            e,
            exc_info=True,
        )
        raise HTTPException(
            status_code=500,
            detail="Failed to fetch user data",
        )
        
@app_endpoints_router.patch(
    "/user/{organization}/{user_name}/limits",
    tags=["user"],
    summary="Update usage limits for a user within an organisation",
)
async def update_user_limits_endpoint(
    organization: str,
    user_name: str,
    request: UserLimitsUpdate,
):
    organization = organization.strip()
    user_name = user_name.strip()

    if not organization:
        raise HTTPException(
            status_code=400,
            detail="organization is required",
        )

    if not user_name:
        raise HTTPException(
            status_code=400,
            detail="user_name is required",
        )

    try:
        user = await asyncio.to_thread(
            update_user_limits,
            organization=organization,
            user_name=user_name,
            credits_limit=request.credits_limit,
            request_limit=request.request_limit,
            graph_limit=request.graph_limit,
            audio_limit=request.audio_limit,
        )

        if user is None:
            raise HTTPException(
                status_code=404,
                detail="User not found",
            )

        return {
            "status": "ok",
            "user": user,
        }

    except HTTPException:
        raise

    except ValueError as e:
        raise HTTPException(
            status_code=400,
            detail=str(e),
        )

    except Exception as e:
        logger.error(
            "❌ update_user_limits failed | organization=%s | name=%s | error=%s",
            organization,
            user_name,
            e,
            exc_info=True,
        )

        raise HTTPException(
            status_code=500,
            detail="Failed to update user limits",
        )
        
@app_endpoints_router.get("/health", tags=["Health"])
def api_health():
    return {"status": "ok", "service": "Facility Management AI Assistant"}

async def run_startup_migrations():
    """Idempotent schema migrations. Called once from main.py's lifespan, after
    the pool is initialized — NOT a router on_event (those are disabled once
    the app is given an explicit lifespan)."""
    logger.info("🚀 Running startup schema migrations")
    try:
        with get_db_cursor() as cur:
            # Check if column is_space_booking exists in chat_sessions
            cur.execute("""
                SELECT column_name 
                FROM information_schema.columns 
                WHERE table_name='chat_sessions' AND column_name='is_space_booking'
            """)
            if not cur.fetchone():
                logger.info("Adding column 'is_space_booking' to 'chat_sessions' table...")


                try:
                    cur.execute("ALTER TABLE chat_sessions ADD COLUMN IF NOT EXISTS is_space_booking BOOLEAN DEFAULT FALSE")
                    cur.connection.commit()
                except psycopg2.errors.UndefinedTable:
                    cur.connection.rollback() # Required to clear the error state in Postgres
                    print("⚠️ Skipping migration: 'chat_sessions' table does not exist yet.")
                except Exception as e:
                    cur.connection.rollback()
                    print(f"⚠️ Migration failed: {e}")
                logger.info("Column 'is_space_booking' added successfully.")
            else:
                logger.info("Column 'is_space_booking' already exists in 'chat_sessions'.")

            logger.info("🔍 BEFORE share_code_expires_at ALTER TABLE")

            cur.execute("ALTER TABLE chat_sessions ADD COLUMN IF NOT EXISTS share_code_expires_at TIMESTAMPTZ DEFAULT NULL")

            logger.info("✅ AFTER share_code_expires_at ALTER TABLE")

            cur.connection.commit()

            logger.info("✅ AFTER share_code_expires_at COMMIT")
    except Exception as e:
        logger.error(f"Failed to migrate database: {e}", exc_info=True)

@app_endpoints_router.get("/bookings/{spot_code}")
async def get_bookings_for_spot(spot_code: str):
    if not spot_code:
        raise HTTPException(status_code=400, detail="spot_code is required")

    def _do():
        with get_db_cursor() as cur:
            cur.execute(
                """
                SELECT start_time, end_time, booking_id
                FROM space_bookings
                WHERE spot_code = %s
                """,
                (spot_code,)
            )
            return cur.fetchall()

    try:
        rows = await asyncio.to_thread(_do)
        bookings = [
            {
                "start_time": str(row[0]),
                "end_time": str(row[1]),
                "booking_id": str(row[2]),
            }
            for row in rows
        ]
        return {"status": "ok", "bookings": bookings}
    except Exception as e:
        logger.error(f"Failed to fetch bookings for spot {spot_code}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Database query failed: {e}")
@app_endpoints_router.get("/health", tags=["Health"])
def health():
    return {"status": "ok", "service": "Facility Management AI Assistant"}
