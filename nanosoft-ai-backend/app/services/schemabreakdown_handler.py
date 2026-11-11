"""
SchemaBreakdown Handler Router

Exposes dedicated endpoints for Dynamic (GraphQL JSONB) and Advance (Normal static FM) pipelines
using the unified Understanding Agent.
"""
import asyncio
import json
import logging
from typing import Any, Dict, Optional
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from app.api.advance.Understanding_Agent.agent import classify_query

logger = logging.getLogger("schemabreakdown_handler")
schemabreakdown_handler_router = APIRouter(prefix="/schemabreakdown", tags=["schemabreakdown_handler"])


class ChatQueryRequest(BaseModel):
    message: str = Field(..., description="User query / natural language prompt")
    session_id: Optional[str] = Field(default="default_session", description="Session ID for conversational memory")


@schemabreakdown_handler_router.websocket("/dynamic")
async def schemabreakdown_ws_dynamic_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint for real-time Dynamic GraphQL retrieval.
    Accepts incoming queries from frontend ws:// connection and streams GraphQL-backed answers.
    """
    await websocket.accept()
    logger.info("✅ SchemaBreakdown Dynamic WebSocket connection accepted")

    try:
        while True:
            raw = await websocket.receive_text()
            if raw.strip() == "ping":
                await websocket.send_text("pong")
                continue

            try:
                data = json.loads(raw)
            except Exception:
                data = {"query": raw}

            user_query = str(data.get("query") or data.get("message") or "").strip()
            session_id = data.get("sessionId") or data.get("session_id") or "default_session"

            if not user_query:
                continue

            try:
                result = await asyncio.to_thread(
                    classify_query,
                    query=user_query,
                    session_id=session_id,
                    trigger="dynamic",
                )
                answer_text = result.get("general_response") or result.get("query_summary") or ""
                records = result.get("records", [])
                response_payload = {
                    "session_id": session_id,
                    "type": "large_dataset" if records else "text",
                    "context_summary": answer_text,
                    "response": answer_text,
                    "records": records,
                    "tableData": records if records else None,
                    "total": result.get("total", 0),
                    "count": result.get("count", 0),
                    "graphql_query": result.get("graphql_query", ""),
                    "module_breakdown": result.get("module_breakdown", {}),
                }
                await websocket.send_text(json.dumps(response_payload))
                await websocket.send_text("[DONE]")
            except Exception as e:
                logger.error("[schemabreakdown_handler WS] Error: %s", e, exc_info=True)
                await websocket.send_text(json.dumps({"session_id": session_id, "type": "error", "response": f"Error: {e}"}))
                await websocket.send_text("[DONE]")
    except WebSocketDisconnect:
        logger.info("SchemaBreakdown Dynamic WebSocket disconnected")
