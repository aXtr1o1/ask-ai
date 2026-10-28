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
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.advance.Understanding_Agent.agent import classify_query
from app.config import settings
from app.services.audio_service import convert_audio_to_text, get_audio_duration_seconds
from app.services.chat_websocket_handler import MAX_AUDIO_BYTES
from app.services.hermes_client import HermesClient, HermesClientError
from app.services.hermes_run_log import HermesRunLog
from app.services.response_formatter import format_hermes_result
from app.services.user_profile_service import (
    consume_audio_seconds_if_available,
    get_credits_remaining,
    get_model_settings,
    get_profile_name_by_external_user_id,
    save_model_settings,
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
    # Optional choices for THIS request only; they are never saved. The gateway validates them.
    model: str | None = None
    reasoning_budget: Any = None      # Gemini 2.5 models: a token budget
    reasoning_level: Any = None       # Gemini 3 models: a thinking level


def _event(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


NO_DATA_ANSWER_MESSAGE = (
    "I couldn't check that against your data, so I can't answer it reliably. "
    "Please rephrase the question or add more detail."
)


async def _general_reply_if_no_data_needed(query: str, session_id: str, hermes_reply: str) -> str | None:
    """The text to show when `query` needs no facility data (a greeting, thanks, who/what is this),
    otherwise None. The existing Understanding Agent decides; any failure means "needs data", so
    nothing is released that the gateway withheld. Hermes's own reply is used when it has one."""
    try:
        result = await asyncio.to_thread(classify_query, query, session_id)
    except Exception:
        logger.exception("General-message check failed; keeping the answer withheld")
        return None
    if result.get("intent") != "general":
        return None
    text = hermes_reply.strip() or str(result.get("general_response") or "").strip()
    return text or None


async def _stream_hermes_response(
    query: str, session_id: str, user_name: str, user_id: str,
    model: str | None = None, reasoning_budget: Any = None, reasoning_level: Any = None,
) -> AsyncIterator[str]:
    run_log: HermesRunLog | None = None
    try:
        source_id = int(user_id) if user_id.strip() else 1
        hermes_user_id = settings.HERMES_USER_ID_MAP.get(source_id, source_id)
        # Advance requests are independent work items. Allocate a fresh
        # conversation so concurrent requests do not share the same lock or
        # history. Callers that need follow-up history should use /stream with
        # an explicit stable conversation_id.
        conversation_id = str(uuid.uuid4())
        run_log = HermesRunLog(conversation_id, hermes_user_id, session_id)
        run_summary: dict | None = None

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
        # The user's saved defaults apply only where the request gives no value of its own.
        saved_defaults = await asyncio.to_thread(get_model_settings, source_id)
        run_log.request(query)
        hermes_events = client.stream(
            user_id=hermes_user_id,
            message=query,
            conversation_id=conversation_id,
            model=model,
            reasoning_budget=reasoning_budget,
            reasoning_level=reasoning_level,
            saved_defaults=saved_defaults,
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
                run_log.hermes_event(event)
                if event_type == "run.summary":
                    run_summary = event
                if event_type == "reasoning.delta":
                    # The model's thought summary: shown in the live terminal while it works. The
                    # UI types running_chunk text into that terminal, so it needs no change. It is
                    # never added to the answer.
                    thought = str(event.get("content") or "").replace("**", "").strip()
                    if thought and settings.HERMES_SHOW_THOUGHTS:
                        yield _event({
                            "status": "running_chunk",
                            "stage": "hermes",
                            "word": thought + "\n",
                        })
                elif event_type == "message.delta":
                    # The answer is collected here and shown as one piece in the final `complete`
                    # event. It is not typed into the live terminal, which is for thoughts only.
                    chunks.append(str(event.get("content") or ""))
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
                    if event.get("code") == "no_data_query":
                        # Hermes finished without running a database query, so the gateway held the
                        # reply back. That is right for a data question, but a greeting or "what can
                        # you do?" has no data behind it: check, and answer those normally.
                        general_reply = await _general_reply_if_no_data_needed(
                            query, session_id, str(event.get("held_back_reply") or "")
                        )
                        if general_reply:
                            run_log.done()
                            yield _event({"status": "running_end", "stage": "hermes"})
                            yield _event({
                                "status": "complete",
                                "result": {"formatted_result": {
                                    "response_type": "plain-response",
                                    "layout": "PLAIN_TEXT",
                                    "explanation": general_reply,
                                    "final_answer": None,
                                    "dashboard": [],
                                }},
                            })
                            return
                        raise HermesClientError(NO_DATA_ANSWER_MESSAGE)
                    raise HermesClientError(
                        str(event.get("message") or "Hermes run failed")
                    )
        finally:
            next_event.cancel()

        raw_answer = completed or "".join(chunks)
        # The answer is ready: stop the live stream now (the UI drops any thoughts still waiting
        # to be typed) instead of letting them run on while the answer is being formatted.
        yield _event({"status": "running_end", "stage": "hermes"})

        # The Formatting Agent now works on the answer and the data behind it. Its thoughts go to
        # the live terminal under their own stage, so the wait is visible like Hermes's was.
        yield _event({"status": "running_start", "stage": "Formatting Agent"})
        thoughts: asyncio.Queue[str] = asyncio.Queue()
        loop = asyncio.get_running_loop()
        formatting = asyncio.ensure_future(asyncio.to_thread(
            format_hermes_result, raw_answer, query,
            {"summary": run_summary, "results": (run_summary or {}).get("results") or []},
            lambda chunk: loop.call_soon_threadsafe(thoughts.put_nowait, chunk),
        ))
        while not (formatting.done() and thoughts.empty()):
            try:
                chunk = await asyncio.wait_for(thoughts.get(), timeout=0.25)
            except asyncio.TimeoutError:
                continue
            thought = str(chunk).replace("**", "")
            if thought and settings.HERMES_SHOW_THOUGHTS:
                yield _event({"status": "running_chunk", "stage": "Formatting Agent", "word": thought})
        formatted_result = await formatting
        yield _event({"status": "running_end", "stage": "Formatting Agent"})
        usage = formatted_result.pop("token_usage", None)
        formatted_result.pop("formatting_failed", None)
        run_log.formatting(usage)
        run_log.done()
        logger.info(
            "✅ Hermes -> Formatting Agent -> Advance UI | chars=%s",
            len(formatted_result.get("explanation", "")),
        )
        yield _event({
            "status": "complete",
            "result": {
                "formatted_result": formatted_result,
            },
        })
    except HermesClientError as exc:
        logger.exception("Hermes compatibility request failed")
        if run_log is not None:
            run_log.error(str(exc), exc.status_code)
        yield _event({
            "status": "error",
            "message": str(exc),
            "status_code": exc.status_code,
        })
    except Exception as exc:
        logger.exception("Hermes compatibility request failed unexpectedly")
        if run_log is not None:
            run_log.error(f"{type(exc).__name__}: {exc}")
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
            request.query.strip(), request.session_id, request.user_name, request.user_id,
            request.model, request.reasoning_budget, request.reasoning_level,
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


class AdvanceSettingsRequest(BaseModel):
    """A user's saved default model and thinking setting."""

    user_id: str = Field(min_length=1, max_length=20)
    model: str | None = None
    reasoning_budget: Any = None
    reasoning_level: Any = None


@router.get("/advance/settings")
async def get_advance_settings(user_id: str):
    """What the model controls need: the available models (with the thinking setting each takes)
    and this user's saved defaults (null if none)."""
    try:
        uid = int(user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="user_id must be a whole number")
    try:
        catalog = await client.models()
    except HermesClientError as exc:
        raise HTTPException(status_code=exc.status_code or 502, detail=str(exc))
    saved = await asyncio.to_thread(get_model_settings, uid)
    return {"catalog": catalog, "saved": saved}


@router.put("/advance/settings")
async def save_advance_settings(request: AdvanceSettingsRequest):
    """Save the user's defaults. This is the only call that changes them; a per-request choice never does."""
    try:
        uid = int(request.user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="user_id must be a whole number")
    try:
        # The gateway holds the rules (which models, which budgets or levels), so it validates.
        checked = await client.check_settings(request.model, request.reasoning_budget, request.reasoning_level)
    except HermesClientError as exc:
        raise HTTPException(status_code=exc.status_code or 502, detail=str(exc))
    try:
        found = await asyncio.to_thread(
            save_model_settings, uid, checked["model"], checked["reasoning_budget"], checked["reasoning_level"],
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    if not found:
        raise HTTPException(status_code=404, detail="No user profile found for this user")
    return {"saved": checked}
