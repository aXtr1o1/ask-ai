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
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.advance.Understanding_Agent.agent import classify_query
from app.config import settings
from app.services.audio_service import convert_audio_to_text, get_audio_duration_seconds
MAX_AUDIO_BYTES = 500 * 1024  # 500 KB
FALLBACK_MODEL = "google/gemini-2.5-flash"
FALLBACK_BUDGET = 512
PRIMARY_INACTIVITY_TIMEOUT_SECONDS = 120  # Fast fallback threshold if primary model is silent or stuck
BUSY_MODELS_FRIENDLY_MESSAGE = (
    "Our AI assistants are currently experiencing high demand. "
    "Please try again in a few moments."
)
from app.services.hermes_client import HermesClient, HermesClientError
from app.services.hermes_run_log import HermesRunLog
from app.services.response_formatter import format_hermes_result
from app.services.user_profile_service import (
    calculate_credits,
    consume_audio_seconds_if_available,
    resolve_billing_profile,
    update_usage_if_exists,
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


async def _record_advance_usage(
    billing_profile: tuple[str, str, int] | None,
    run_summary: dict | None,
    formatting_tokens: int,
    formatted_result: dict | None,
) -> None:
    if not billing_profile:
        return
    try:
        ext_id, name, uid = billing_profile
        hermes_tokens = (run_summary or {}).get("tokens") or {}
        hermes_in = int(hermes_tokens.get("input") or 0)
        hermes_out = int(hermes_tokens.get("output") or 0)
        total_tokens = hermes_in + hermes_out + int(formatting_tokens or 0)

        credits_delta = calculate_credits(total_tokens)

        dashboard = (formatted_result or {}).get("dashboard") or []
        has_graph = any(
            isinstance(c, dict) and c.get("type") in (
                "bar_chart", "donut_chart", "line_chart", "area_chart", "gauge_chart", "scatter_chart"
            )
            for c in dashboard
        )
        graph_delta = 1 if has_graph else 0

        logger.info(
            "💳 Hermes usage deduction | user=%s ext_id=%s uid=%s | tokens: Hermes=%s+%s formatting=%s total=%s | credits=%s | graph=%s",
            name, ext_id, uid, hermes_in, hermes_out, formatting_tokens, total_tokens, credits_delta, graph_delta,
        )

        await asyncio.to_thread(
            update_usage_if_exists,
            external_user_id=ext_id,
            name=name,
            user_id=uid,
            tokens_used_delta=total_tokens,
            request_delta=1,
            graph_delta=graph_delta,
            credits_delta=credits_delta,
        )

        await asyncio.to_thread(
            update_daily_history,
            external_user_id=ext_id,
            name=name,
            user_id=uid,
            credits_delta=credits_delta,
            audio_seconds_delta=0,
            graph_delta=graph_delta,
            request_delta=1,
            tokens_delta=total_tokens,
        )
    except Exception as exc:
        logger.warning(
            "⚠️ Failed to update Hermes token/credit usage: %s",
            str(exc)[:200],
            exc_info=True,
        )


async def _stream_hermes_response(
    query: str, session_id: str, user_name: str, user_id: str,
    model: str | None = None, reasoning_budget: Any = None, reasoning_level: Any = None,
    billing_profile: tuple[str, str, int] | None = None,
) -> AsyncIterator[str]:
    run_log: HermesRunLog | None = None
    try:
        source_id = int(user_id) if user_id.strip() else 1
        hermes_user_id = settings.HERMES_USER_ID_MAP.get(source_id, source_id)
        if billing_profile is None:
            billing_profile = await asyncio.to_thread(
                resolve_billing_profile, user_name, source_id
            )

        if billing_profile:
            ext_id, prof_name, prof_uid = billing_profile
            credits_remaining = await asyncio.to_thread(
                get_credits_remaining, ext_id, prof_name, prof_uid
            )
            bypass = getattr(settings, "HERMES_BYPASS_QUOTA", False)
            if not bypass and credits_remaining is not None and credits_remaining <= 0:
                logger.warning(
                    " Advance request rejected: credits exhausted | ext_id=%s user=%s uid=%s remaining=%s",
                    ext_id, prof_name, prof_uid, credits_remaining,
                )
                yield _event({
                    "status": "error",
                    "message": "Credits exhausted. Please recharge/upgrade your plan to continue.",
                    "status_code": 402,
                })
                return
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
        effective_model = model or (saved_defaults or {}).get("model") or FALLBACK_MODEL
        run_log.request(query)

        # Plan fallback attempt: if using a heavy/preview model, fallback to fast Flash model if it hangs or fails
        attempt_configs = [(model, reasoning_budget, reasoning_level, False)]
        if "pro" in str(effective_model).lower() or effective_model != FALLBACK_MODEL:
            attempt_configs.append((FALLBACK_MODEL, FALLBACK_BUDGET, None, True))

        for cur_model, cur_budget, cur_level, is_fallback in attempt_configs:
            chunks.clear()
            completed = ""
            run_summary = None
            if is_fallback:
                logger.warning(
                    "🔄 Primary model failed or timed out; falling back to %s for session=%s",
                    FALLBACK_MODEL, session_id,
                )
                yield _event({
                    "status": "activity",
                    "stage": "hermes",
                    "message": "Primary model is busy, optimizing response using backup model...",
                })

            try:
                hermes_events = client.stream(
                    user_id=hermes_user_id,
                    message=query,
                    conversation_id=conversation_id,
                    session_id=session_id,
                    model=cur_model,
                    reasoning_budget=cur_budget,
                    reasoning_level=cur_level,
                    saved_defaults=saved_defaults if not is_fallback else None,
                ).__aiter__()
                next_event = asyncio.ensure_future(hermes_events.__anext__())
                attempt_started_at = time.monotonic()
                active_progress_seen = False
                try:
                    while True:
                        # Check fast detection threshold: if primary model is silent or stuck without
                        # starting a database query or outputting progress within 25s, switch to Flash!
                        if not is_fallback and not active_progress_seen:
                            if time.monotonic() - attempt_started_at >= PRIMARY_INACTIVITY_TIMEOUT_SECONDS:
                                raise HermesClientError(
                                    f"Primary model {cur_model} silent after {PRIMARY_INACTIVITY_TIMEOUT_SECONDS}s"
                                )

                        wait_timeout = min(
                            KEEPALIVE_SECONDS,
                            max(1.0, PRIMARY_INACTIVITY_TIMEOUT_SECONDS - (time.monotonic() - attempt_started_at))
                            if not is_fallback and not active_progress_seen else KEEPALIVE_SECONDS
                        )
                        done, _ = await asyncio.wait({next_event}, timeout=wait_timeout)
                        if not done:
                            yield _event({"status": "keepalive", "stage": "hermes"})
                            continue
                        try:
                            event = next_event.result()
                        except StopAsyncIteration:
                            break
                        next_event = asyncio.ensure_future(hermes_events.__anext__())

                        event_type = event.get("type")
                        if event_type in ("tool.started", "tool.completed", "message.delta", "message.completed"):
                            active_progress_seen = True
                        run_log.hermes_event(event)
                        if event_type == "run.summary":
                            run_summary = event
                        elif event_type == "reasoning.delta":
                            # The model's thought summary: shown in the live terminal while it works.
                            thought = str(event.get("content") or "").replace("**", "").strip()
                            if thought and settings.HERMES_SHOW_THOUGHTS:
                                yield _event({
                                    "status": "running_chunk",
                                    "stage": "hermes",
                                    "word": thought + "\n",
                                })
                        elif event_type == "message.delta":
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
                                held = str(event.get("held_back_reply") or "").strip()
                                general_reply = await _general_reply_if_no_data_needed(
                                    query, session_id, held
                                )
                                reply_text = general_reply or held or NO_DATA_ANSWER_MESSAGE
                                run_log.done()
                                await _record_advance_usage(
                                    billing_profile=billing_profile,
                                    run_summary=run_summary,
                                    formatting_tokens=0,
                                    formatted_result=None,
                                )
                                yield _event({"status": "running_end", "stage": "hermes"})
                                yield _event({
                                    "status": "complete",
                                    "result": {"formatted_result": {
                                        "response_type": "plain-response",
                                        "layout": "PLAIN_TEXT",
                                        "explanation": reply_text,
                                        "final_answer": None,
                                        "dashboard": [],
                                    }},
                                })
                                return
                            raise HermesClientError(
                                str(event.get("message") or "Hermes run failed")
                            )
                finally:
                    next_event.cancel()

                # If we received completed output or chunks, break out of attempt loop
                if completed or chunks:
                    break

            except (HermesClientError, Exception) as attempt_exc:
                # Client parameter validation error (400) should reach caller with the specific reason
                if isinstance(attempt_exc, HermesClientError) and getattr(attempt_exc, "status_code", None) == 400:
                    if run_log is not None:
                        run_log.error(str(attempt_exc), 400)
                    yield _event({"status": "running_end", "stage": "hermes"})
                    yield _event({
                        "status": "error",
                        "message": str(attempt_exc),
                        "status_code": 400,
                    })
                    return

                if not is_fallback and len(attempt_configs) > 1:
                    logger.warning(
                        "Primary model failed (%s); switching to backup model %s",
                        attempt_exc, FALLBACK_MODEL,
                    )
                    continue
                else:
                    logger.exception("All model attempts failed: %s", attempt_exc)
                    if run_log is not None:
                        run_log.error(str(attempt_exc))
                    yield _event({"status": "running_end", "stage": "hermes"})
                    yield _event({
                        "status": "error",
                        "message": BUSY_MODELS_FRIENDLY_MESSAGE,
                    })
                    return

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
        formatting_tokens = int((usage or {}).get("total_tokens") or 0)
        formatted_result.pop("formatting_failed", None)
        run_log.formatting(usage)
        run_log.done()

        await _record_advance_usage(
            billing_profile=billing_profile,
            run_summary=run_summary,
            formatting_tokens=formatting_tokens,
            formatted_result=formatted_result,
        )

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
        logger.exception("Hermes compatibility request failed: %s", exc)
        if run_log is not None:
            run_log.error(str(exc), exc.status_code)
        yield _event({"status": "running_end", "stage": "hermes"})
        msg = str(exc) if exc.status_code == 400 else BUSY_MODELS_FRIENDLY_MESSAGE
        yield _event({
            "status": "error",
            "message": msg,
            "status_code": exc.status_code,
        })
    except Exception as exc:
        logger.exception("Hermes compatibility request failed unexpectedly: %s", exc)
        if run_log is not None:
            run_log.error(f"{type(exc).__name__}: {exc}")
        yield _event({"status": "running_end", "stage": "hermes"})
        yield _event({
            "status": "error",
            "message": BUSY_MODELS_FRIENDLY_MESSAGE,
        })


@router.post("/advance/ask-ai")
async def ask_ai(request: HermesAdvanceRequest) -> StreamingResponse:
    logger.info(
        "[advance/ask-ai] request received | session=%s | user_id=%s | query_chars=%s",
        request.session_id,
        request.user_id or "<default>",
        len(request.query),
    )
    source_id = int(request.user_id) if request.user_id.strip() else 1
    billing_profile = await asyncio.to_thread(
        resolve_billing_profile, request.user_name, source_id
    )
    if billing_profile:
        ext_id, prof_name, prof_uid = billing_profile
        credits_remaining = await asyncio.to_thread(
            get_credits_remaining, ext_id, prof_name, prof_uid
        )
        bypass = getattr(settings, "HERMES_BYPASS_QUOTA", False)
        if not bypass and credits_remaining is not None and credits_remaining <= 0:
            logger.warning(
                "⛔ Advance ask-ai rejected: credits exhausted | ext_id=%s user=%s uid=%s remaining=%s",
                ext_id, prof_name, prof_uid, credits_remaining,
            )
            raise HTTPException(
                status_code=402,
                detail="Credits exhausted. Please recharge/upgrade your plan to continue.",
            )

    return StreamingResponse(
        _stream_hermes_response(
            request.query.strip(), request.session_id, request.user_name, request.user_id,
            request.model, request.reasoning_budget, request.reasoning_level,
            billing_profile=billing_profile,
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
            resolve_billing_profile, user_name, user_id_int,
        )
        if not profile:
            raise HTTPException(
                status_code=403,
                detail="Unable to verify the billing profile for this audio request.",
            )
        profile_ext_id, profile_name, profile_user_id = profile

        credits_remaining = await asyncio.to_thread(
            get_credits_remaining, profile_ext_id, profile_name, profile_user_id,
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
            external_user_id=profile_ext_id,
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
        _stream_hermes_response(query, session_id, user_name, user_id, billing_profile=profile),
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
