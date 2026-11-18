# Dynamic Advance router — SSE endpoint at /dynamic/advance/ask-ai, requires client_name in request body
import logging
import asyncio

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.api.advance_dynamic.schemas import DynamicAdvanceAskRequest
from app.api.advance_dynamic.service.service import stream_dynamic_advance_pipeline
from app.services.user_profile_service import get_credits_remaining, get_profile_name_by_external_user_id

logger = logging.getLogger("advance_dynamic.router")

dynamic_advance_router = APIRouter()


@dynamic_advance_router.post(
    "/dynamic/advance/ask-ai",
    summary     = "Dynamic Advance Ask-AI Pipeline (SSE)",
    description = (
        "Streams the dynamic pipeline as Server-Sent Events (SSE).\n\n"
        "Schema is loaded live from the schemabreakdown DB for the given client_name.\n"
        "Stages: **Understanding Agent** always runs. "
        "**Analysis → Retrieval → Preprocessing → Execution → Formatting** run when intent is `db_query`."
    ),
    tags=["dynamic-advance"],
)
async def dynamic_advance_ask_ai(request: DynamicAdvanceAskRequest) -> StreamingResponse:
    query       = request.query.strip()
    session_id  = request.session_id.strip()
    client_name = request.client_name.strip()

    if not client_name:
        raise HTTPException(status_code=400, detail="client_name is required for the dynamic pipeline.")

    logger.info(
        "[dynamic/advance/ask-ai] ▶ SSE REQUEST | client=%s | session=%s | query=%s",
        client_name, session_id, query,
    )

    # ── Credit check ─────────────────────────────────────────────────────────
    user_id_int = int(request.user_id) if request.user_id else None
    profile = await asyncio.to_thread(
        get_profile_name_by_external_user_id,
        request.user_name,
        user_id_int,
    )
    if profile:
        profile_name, profile_user_id = profile
        credits_remaining = await asyncio.to_thread(
            get_credits_remaining,
            request.user_name,
            profile_name,
            profile_user_id,
        )
        if credits_remaining is not None and credits_remaining <= 0:
            raise HTTPException(
                status_code=402,
                detail="Credits exhausted. Please recharge/upgrade your plan to continue.",
            )

    return StreamingResponse(
        stream_dynamic_advance_pipeline(
            query       = query,
            session_id  = session_id,
            client_name = client_name,
            user_name   = request.user_name,
            user_id     = request.user_id,
        ),
        media_type = "text/event-stream",
        headers    = {
            "Cache-Control":    "no-cache",
            "X-Accel-Buffering": "no",
        },
    )

