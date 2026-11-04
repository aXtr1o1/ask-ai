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


def _error_detail(body: str) -> str:
    """The `detail` text of a gateway error response, or the raw text if it is not JSON."""
    try:
        detail = json.loads(body).get("detail")
        return str(detail) if detail else body
    except (ValueError, AttributeError):
        return body


class HermesClient:
    async def stream(
        self,
        *,
        user_id: int,
        message: str,
        conversation_id: str | None = None,
        session_id: str | None = None,
        model: str | None = None,
        reasoning_budget: Any = None,
        reasoning_level: Any = None,
        saved_defaults: dict | None = None,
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
        if session_id:
            payload["session_id"] = session_id
        # Per-request model and thinking choice, plus the user's saved defaults; the gateway
        # validates them and decides which value wins. Omitted when not given.
        for key, value in (
            ("model", model),
            ("reasoning_budget", reasoning_budget),
            ("reasoning_level", reasoning_level),
            ("saved_defaults", saved_defaults),
        ):
            if value not in (None, ""):
                payload[key] = value
        headers = {
            "Authorization": f"Bearer {settings.HERMES_API_KEY}",
            "Accept": "text/event-stream",
            "Content-Type": "application/json",
        }
        timeout = httpx.Timeout(settings.HERMES_TIMEOUT_SECONDS, connect=10.0)

        saved = saved_defaults or {}
        choice = (
            f"model={model or 'default'} budget={reasoning_budget} level={reasoning_level} "
            f"saved={saved.get('model')}/{saved.get('reasoning_budget') or saved.get('reasoning_level')}"
        )
        try:
            logger.info(
                "➡️ Hermes POST /stream | user_id=%s | conversation_id=%s | message_chars=%s | %s",
                user_id,
                conversation_id,
                len(message),
                choice,
            )
            print(
                f"[NanoSoft -> Hermes] POST /stream user_id={user_id} "
                f"conversation_id={conversation_id} message_chars={len(message)} {choice}",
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
                        if response.status_code == 400:
                            # A rejected model or thinking value: show the reason by itself.
                            raise HermesClientError(_error_detail(detail), 400)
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

    async def prepare_user(self, user_id: int, *, refresh_schema: bool = False) -> dict[str, Any]:
        """Ask the gateway to create or verify this user's Hermes agent ahead of their first question.

        The first-time setup (database role, views, profile) takes a minute or more, so it is done
        when the user logs in rather than when they send their first Advance question.
        """
        if user_id < 1:
            raise HermesClientError("A positive numeric user ID is required")
        if not settings.HERMES_ENABLED:
            raise HermesClientError("Hermes integration is disabled")
        if not settings.HERMES_API_URL or not settings.HERMES_API_KEY:
            raise HermesClientError("Hermes integration is not configured")
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(300.0, connect=10.0)) as client:
                response = await client.post(
                    f"{settings.HERMES_API_URL}/admin/prepare-user/{user_id}",
                    params={"refresh_schema": "true"} if refresh_schema else None,
                    headers={"Authorization": f"Bearer {settings.HERMES_API_KEY}"},
                )
        except httpx.HTTPError as exc:
            raise HermesClientError("Unable to connect to Hermes") from exc
        if response.status_code >= 400:
            raise HermesClientError(
                f"Hermes could not prepare the user's agent: {response.text[:300]}",
                response.status_code,
            )
        return response.json()

    async def _call(self, method: str, path: str, **kwargs) -> Any:
        if not settings.HERMES_ENABLED:
            raise HermesClientError("Hermes integration is disabled")
        if not settings.HERMES_API_URL or not settings.HERMES_API_KEY:
            raise HermesClientError("Hermes integration is not configured")
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0)) as client:
                response = await client.request(
                    method, f"{settings.HERMES_API_URL}{path}",
                    headers={"Authorization": f"Bearer {settings.HERMES_API_KEY}"}, **kwargs,
                )
        except httpx.HTTPError as exc:
            raise HermesClientError("Unable to connect to Hermes") from exc
        if response.status_code >= 400:
            raise HermesClientError(_error_detail(response.text[:500]), response.status_code)
        return response.json()

    async def models(self) -> dict[str, Any]:
        """The models a request may choose and the thinking setting each accepts."""
        return await self._call("GET", "/models")

    async def check_settings(
        self, model: str | None, reasoning_budget: Any = None, reasoning_level: Any = None
    ) -> dict[str, Any]:
        """Validate a model and thinking choice; returns it in its final form or raises (status 400)."""
        return await self._call("POST", "/settings/check", json={
            "model": model, "reasoning_budget": reasoning_budget, "reasoning_level": reasoning_level,
        })
