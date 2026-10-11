"""Compatibility endpoint for the existing Advance UI.

The old Advance pipeline is intentionally not used. This endpoint preserves
its SSE envelope while routing execution through Hermes and formatting through
the Formatting Agent.
"""
from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.config import settings
from app.services.hermes_client import HermesClient, HermesClientError
from app.services.response_formatter import format_hermes_result

logger = logging.getLogger("hermes.advance_compat")
router = APIRouter()
client = HermesClient()


class HermesAdvanceRequest(BaseModel):
    query: str = Field(min_length=1, max_length=12000)
    session_id: str = Field(min_length=1, max_length=128)
    user_name: str = ""
    user_id: str = ""


def _event(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.post("/advance/ask-ai")
async def ask_ai(request: HermesAdvanceRequest) -> StreamingResponse:
    async def stream() -> AsyncIterator[str]:
        query = request.query.strip()
        try:
            source_id = int(request.user_id) if request.user_id.strip() else 1
            user_id = settings.HERMES_USER_ID_MAP.get(source_id, source_id)
            # Keep one stable Hermes conversation per NanoSoft session. UUID5
            # also handles legacy non-UUID frontend session IDs deterministically.
            conversation_id = str(uuid.uuid5(
                uuid.NAMESPACE_URL,
                f"nanosoft-advance:{user_id}:{request.session_id.strip()}",
            ))

            logger.info(
                "➡️ Advance compatibility request -> Hermes | source_user_id=%s "
                "hermes_user_id=%s | session=%s",
                source_id,
                user_id,
                request.session_id,
            )
            yield _event({"status": "running_start", "stage": "hermes"})

            chunks: list[str] = []
            completed = ""
            async for event in client.stream(
                user_id=user_id,
                message=query,
                conversation_id=conversation_id,
            ):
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
        except Exception as exc:
            logger.exception("Hermes compatibility request failed unexpectedly")
            yield _event({
                "status": "error",
                "message": "Hermes request failed",
            })

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
