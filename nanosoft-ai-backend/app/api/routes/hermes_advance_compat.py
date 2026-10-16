"""Compatibility endpoint for the existing Advance UI.

The old Advance pipeline is intentionally not used. This endpoint preserves
its SSE envelope while routing execution through Hermes and formatting through
the Formatting Agent.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.config import settings
from app.services.audio_service import convert_audio_to_text, get_audio_duration_seconds
from app.services.chat_websocket_handler import MAX_AUDIO_BYTES
from app.services.hermes_client import HermesClient, HermesClientError
from app.services.response_formatter import format_hermes_result
from app.services.user_profile_service import (
    consume_audio_seconds_if_available,
    get_credits_remaining,
    get_profile_name_by_external_user_id,
    update_daily_history,
)

logger = logging.getLogger("hermes.advance_compat")
router = APIRouter()
client = HermesClient()
KEEPALIVE_SECONDS = 15


class HermesAdvanceRequest(BaseModel):
    query: str = Field(min_length=1, max_length=12000)
    session_id: str = Field(min_length=1, max_length=128)
    user_name: str = ""
    user_id: str = ""


def _event(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


async def _stream_hermes_response(
    query: str, session_id: str, user_name: str, user_id: str
) -> AsyncIterator[str]:
    try:
        source_id = int(user_id) if user_id.strip() else 1
        hermes_user_id = settings.HERMES_USER_ID_MAP.get(source_id, source_id)
        # Advance requests are independent work items. Allocate a fresh
        # conversation so concurrent requests do not share the same lock or
        # history. Callers that need follow-up history should use /stream with
        # an explicit stable conversation_id.
        conversation_id = str(uuid.uuid4())

        logger.info(
            "➡️ Advance compatibility request -> Hermes | source_user_id=%s "
            "hermes_user_id=%s | session=%s",
            source_id,
            hermes_user_id,
            session_id,
        )
        yield _event({"status": "running_start", "stage": "hermes"})

        chunks: list[str] = []
        completed = ""
        hermes_events = client.stream(
            user_id=hermes_user_id,
            message=query,
            conversation_id=conversation_id,
        ).__aiter__()
        next_event = asyncio.ensure_future(hermes_events.__anext__())
        try:
            while True:
                # Hermes can be silent for a long time while the model works. If nothing
                # arrives, tell the browser the request is still alive so proxies and the
                # browser do not treat the stream as idle. The UI ignores "keepalive".
                done, _ = await asyncio.wait({next_event}, timeout=KEEPALIVE_SECONDS)
                if not done:
                    yield _event({"status": "keepalive", "stage": "hermes"})
                    continue
                try:
                    event = next_event.result()
                except StopAsyncIteration:
                    break
                next_event = asyncio.ensure_future(hermes_events.__anext__())

                event_type = event.get("type")
                if event_type == "message.delta":
                    chunks.append(str(event.get("content") or ""))
                    yield _event({
                        "status": "running_chunk",
                        "stage": "hermes",
                        "word": chunks[-1],
                    })
                elif event_type == "tool.started":
                    yield _event({
                        "status": "tool_started",
                        "stage": "hermes",
                        "tool": str(event.get("tool") or "database tool"),
                    })
                elif event_type == "tool.completed":
                    yield _event({
                        "status": "tool_completed",
                        "stage": "hermes",
                        "tool": str(event.get("tool") or "database tool"),
                        "success": event.get("success") is True,
                    })
                elif event_type == "activity.update":
                    if event.get("stage") == "working":
                        # Hermes liveness ping, not a progress step: forward it as a keepalive
                        # so the activity list in the UI does not fill with repeated rows.
                        yield _event({"status": "keepalive", "stage": "hermes"})
                    else:
                        yield _event({
                            "status": "activity",
                            "stage": str(event.get("stage") or "hermes"),
                            "message": str(event.get("content") or ""),
                        })
                elif event_type == "message.completed":
                    completed = str(event.get("content") or "")
                elif event_type == "run.error":
                    raise HermesClientError(
                        str(event.get("message") or "Hermes run failed")
                    )
        finally:
            next_event.cancel()

        raw_answer = completed or "".join(chunks)
        formatted_result = await asyncio.to_thread(
            format_hermes_result, raw_answer, query
        )
        logger.info(
            "✅ Hermes -> Formatting Agent -> Advance UI | chars=%s",
            len(formatted_result.get("explanation", "")),
        )
        yield _event({"status": "running_end", "stage": "hermes"})
        yield _event({
            "status": "complete",
            "result": {
                "formatted_result": formatted_result,
            },
        })
    except HermesClientError as exc:
        logger.exception("Hermes compatibility request failed")
        yield _event({
            "status": "error",
            "message": str(exc),
            "status_code": exc.status_code,
        })
    except Exception:
        logger.exception("Hermes compatibility request failed unexpectedly")
        yield _event({
            "status": "error",
            "message": "Hermes request failed",
        })


@router.post("/advance/ask-ai")
async def ask_ai(request: HermesAdvanceRequest) -> StreamingResponse:
    logger.info(
        "[advance/ask-ai] request received | session=%s | user_id=%s | query_chars=%s",
        request.session_id,
        request.user_id or "<default>",
        len(request.query),
    )
    return StreamingResponse(
        _stream_hermes_response(
            request.query.strip(), request.session_id, request.user_name, request.user_id
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/advance/ask-ai/audio")
async def ask_ai_audio(
    file: UploadFile = File(...),
    session_id: str = Form(...),
    user_name: str = Form(default=""),
    user_id: str = Form(default=""),
    audio_seconds: float | None = Form(default=None),
) -> StreamingResponse:
    session_id = session_id.strip()
    user_name = user_name.strip()
    user_id = user_id.strip()

    logger.info(
        "[advance/ask-ai/audio] ▶ SSE REQUEST | session=%s | filename=%s",
        session_id, file.filename,
    )

    try:
        audio_bytes = await file.read()
        if len(audio_bytes) > MAX_AUDIO_BYTES:
            raise HTTPException(
                status_code=400,
                detail="Voice query is too long. Please keep it brief and try again.",
            )

        # Advance token billing resolves profiles by external user ID. Use that
        # same profile row for the audio quota so one request cannot be billed
        # against two identities (or bypass audio enforcement entirely).
        user_id_int = int(user_id) if user_id else None
        profile = await asyncio.to_thread(
            get_profile_name_by_external_user_id, user_name, user_id_int,
        )
        if not profile:
            raise HTTPException(
                status_code=403,
                detail="Unable to verify the billing profile for this audio request.",
            )
        profile_name, profile_user_id = profile

        credits_remaining = await asyncio.to_thread(
            get_credits_remaining, user_name, profile_name, profile_user_id,
        )
        if credits_remaining is not None and credits_remaining <= 0:
            raise HTTPException(
                status_code=402,
                detail="Credits exhausted. Please recharge/upgrade your plan to continue.",
            )

        computed_audio_seconds = get_audio_duration_seconds(
            audio_bytes, mime_type=file.content_type,
        )
        audio_seconds_effective = (
            computed_audio_seconds
            if computed_audio_seconds is not None and computed_audio_seconds > 0
            else (math.ceil(audio_seconds) if audio_seconds else 0)
        )

        logger.info(
            "📊 advance audio_seconds_effective=%s (client=%s, computed=%s)",
            audio_seconds_effective, audio_seconds, computed_audio_seconds,
        )

        if audio_seconds_effective <= 0:
            raise HTTPException(
                status_code=400,
                detail="Unable to determine audio duration. Please record the message again.",
            )

        consumed = await asyncio.to_thread(
            consume_audio_seconds_if_available,
            external_user_id=user_name,
            name=profile_name,
            user_id=profile_user_id,
            audio_seconds_delta=audio_seconds_effective,
        )
        if consumed is False:
            raise HTTPException(
                status_code=402,
                detail="Audio credits exhausted. Please recharge/upgrade your plan to continue.",
            )
        if consumed is not True:
            raise HTTPException(
                status_code=503,
                detail="Audio usage could not be verified. Please try again shortly.",
            )

        # Audio seconds are written here exactly once. The Hermes pipeline
        # later records only its token-derived credits and token totals.
        try:
            await asyncio.to_thread(
                update_daily_history,
                external_user_id=user_name,
                name=profile_name,
                user_id=profile_user_id,
                credits_delta=0,
                audio_seconds_delta=int(audio_seconds_effective),
                graph_delta=0,
                request_delta=0,
            )
            logger.info(
                "✅ usage_history audio saved for advance mode | audio=%s",
                audio_seconds_effective,
            )
        except Exception as exc:
            logger.warning(
                "⚠️ update_daily_history audio failed for advance mode: %s", str(exc)[:200]
            )

        transcription_result = await convert_audio_to_text(
            audio_bytes, mime_type=file.content_type,
        )
        query = transcription_result.get("transcription", "").strip()
        if not query:
            raise HTTPException(
                status_code=400,
                detail="Could not understand audio. Please repeat clearly or type your message.",
            )

        logger.info("[advance/ask-ai/audio] Transcribed text: %s", query)

    except HTTPException:
        raise
    except Exception as exc:
        logger.error(
            "[advance/ask-ai/audio] Error during audio processing: %s", exc, exc_info=True
        )
        raise HTTPException(status_code=500, detail=str(exc))

    return StreamingResponse(
        _stream_hermes_response(query, session_id, user_name, user_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
