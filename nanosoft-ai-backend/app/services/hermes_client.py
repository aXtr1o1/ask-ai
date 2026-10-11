"""Authenticated client for the internal Hermes SSE gateway."""
from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger("hermes_client")


class HermesClientError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def _decode(event_type: str | None, data: str) -> dict[str, Any] | None:
    if not data or data == "[DONE]":
        return None
    try:
        payload = json.loads(data)
    except json.JSONDecodeError as exc:
        raise HermesClientError("Hermes returned invalid SSE JSON") from exc
    if not isinstance(payload, dict):
        raise HermesClientError("Hermes SSE payload must be an object")
    if event_type and "type" not in payload:
        payload["type"] = event_type
    return payload


class HermesClient:
    async def stream(
        self,
        *,
        user_id: int,
        message: str,
        conversation_id: str | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        if user_id < 1:
            raise HermesClientError("A positive numeric user ID is required")
        if not message.strip():
            raise HermesClientError("Message must not be empty")
        if not settings.HERMES_ENABLED:
            raise HermesClientError("Hermes integration is disabled")
        if not settings.HERMES_API_URL or not settings.HERMES_API_KEY:
            raise HermesClientError("Hermes integration is not configured")

        payload: dict[str, Any] = {"user_id": user_id, "message": message}
        if conversation_id:
            payload["conversation_id"] = conversation_id
        headers = {
            "Authorization": f"Bearer {settings.HERMES_API_KEY}",
            "Accept": "text/event-stream",
            "Content-Type": "application/json",
        }
        timeout = httpx.Timeout(settings.HERMES_TIMEOUT_SECONDS, connect=10.0)

        try:
            logger.info(
                "➡️ Hermes POST /stream | user_id=%s | conversation_id=%s | message_chars=%s",
                user_id,
                conversation_id,
                len(message),
            )
            print(
                f"[NanoSoft -> Hermes] POST /stream user_id={user_id} "
                f"conversation_id={conversation_id} message_chars={len(message)}",
                flush=True,
            )
            async with httpx.AsyncClient(timeout=timeout) as client:
                async with client.stream(
                    "POST", f"{settings.HERMES_API_URL}/stream",
                    json=payload, headers=headers,
                ) as response:
                    if response.status_code >= 400:
                        detail = (await response.aread()).decode(
                            "utf-8", errors="replace"
                        )[:500]
                        raise HermesClientError(
                            f"Hermes rejected the request: {detail}",
                            response.status_code,
                        )
                    logger.info(
                        "⬅️ Hermes stream connected | status=%s | user_id=%s",
                        response.status_code,
                        user_id,
                    )
                    print(
                        f"[Hermes -> NanoSoft] stream connected status={response.status_code} "
                        f"user_id={user_id}",
                        flush=True,
                    )
                    event_type: str | None = None
                    data_lines: list[str] = []
                    async for line in response.aiter_lines():
                        if line.startswith(":"):
                            continue
                        if line.startswith("event:"):
                            event_type = line[6:].strip()
                        elif line.startswith("data:"):
                            data_lines.append(line[5:].lstrip())
                        elif not line.strip() and data_lines:
                            event = _decode(event_type, "\n".join(data_lines))
                            if event is not None:
                                logger.info(
                                    "⬅️ Hermes SSE event | type=%s | run_id=%s",
                                    event.get("type"),
                                    event.get("run_id"),
                                )
                                print(
                                    f"[Hermes -> NanoSoft] event={event.get('type')} "
                                    f"run_id={event.get('run_id')}",
                                    flush=True,
                                )
                                yield event
                            event_type, data_lines = None, []
                    if data_lines:
                        event = _decode(event_type, "\n".join(data_lines))
                        if event is not None:
                            logger.info(
                                "⬅️ Hermes SSE event | type=%s | run_id=%s",
                                event.get("type"),
                                event.get("run_id"),
                            )
                            print(
                                f"[Hermes -> NanoSoft] event={event.get('type')} "
                                f"run_id={event.get('run_id')}",
                                flush=True,
                            )
                            yield event
        except httpx.HTTPError as exc:
            raise HermesClientError("Unable to connect to Hermes") from exc
