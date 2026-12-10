"""
SchemaBreakdown Handler Router

Exposes dedicated WebSocket and HTTP endpoints for Dynamic Iqqra queries
connecting directly to the Dynamic Normal Service and Schemabreakdown PostgreSQL data.
"""
import asyncio
import json
import logging
from typing import Any, Dict, Optional
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from app.services.dynamic_normal_service import dynamic_normal_service

logger = logging.getLogger("schemabreakdown_handler")
schemabreakdown_handler_router = APIRouter(prefix="/schemabreakdown", tags=["schemabreakdown_handler"])


class ChatQueryRequest(BaseModel):
    message: str = Field(..., description="User query / natural language prompt")
    session_id: Optional[str] = Field(default="default_session", description="Session ID for conversational memory")
    client_name: str = Field(..., description="Organization / Client Name")
    user_id: Optional[int] = Field(default=None, description="User ID for record filtering")


@schemabreakdown_handler_router.websocket("/dynamic")
async def schemabreakdown_ws_dynamic_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint for real-time Dynamic Iqqra retrieval.
    Accepts incoming queries from frontend ws:// connection and streams PostgreSQL-backed answers.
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
            client_name = (data.get("clientName") or data.get("userName") or "").strip()
            user_name = data.get("subUserName") or data.get("userName") or ""
            raw_uid = data.get("userId") or data.get("user_id")
            user_id = int(raw_uid) if raw_uid and str(raw_uid).isdigit() else None

            if not user_query:
                continue

            if not client_name or client_name.lower() in ("anonymous", "null", "undefined"):
                await websocket.send_text(json.dumps({
                    "session_id": session_id,
                    "type": "error",
                    "response": "Organization is required. Please log in to your account.",
                    "context_summary": "Missing organization authentication.",
                }))
                await websocket.send_text("[DONE]")
                continue

            logger.info("📩 [SchemaBreakdown WS] query='%s' | client='%s' | user_id=%s | session='%s'",
                        user_query[:60], client_name, user_id, session_id)

            try:
                summary_text, data_payload = await dynamic_normal_service.process_dynamic_query(
                    query=user_query,
                    session_id=session_id,
                    client_name=client_name,
                    user_name=user_name,
                    user_id=user_id,
                )

                records = (data_payload.get("records") or data_payload.get("data") if data_payload else []) or []
                total_count = (data_payload.get("total_count") if data_payload else len(records)) or len(records)
                is_graph = bool(data.get("isGraph") or data.get("is_graph") or False)
                resp_type = (data_payload.get("type") if data_payload else "text") or "text"
                if is_graph and records:
                    resp_type = "graph"

                # Format inner response matching frontend extraction expectations
                keys = list(records[0].keys()) if records and isinstance(records[0], dict) else []
                label_key = (data_payload.get("label_key") if data_payload else None) or (keys[0] if len(keys) > 0 else "")
                value_key = (data_payload.get("value_key") if data_payload else None) or (keys[1] if len(keys) > 1 else "")
                if resp_type == "graph" and records and label_key and value_key:
                    inner_response = json.dumps({
                        "type": "graph",
                        "chart_type": data_payload.get("chart_type") or "bar",
                        "context_summary": summary_text,
                        "label_key": label_key,
                        "value_key": value_key,
                        "records": records,
                    }, default=str)
                elif records:
                    inner_response = json.dumps({
                        "type": "large_dataset",
                        "context_summary": summary_text,
                        "records": records,
                        "total_count": total_count,
                        "search_context": {
                            "dataset_name": (data_payload.get("module") or "Data").title(),
                            "total_count": total_count,
                            "summary_line": summary_text,
                        },
                    }, default=str)
                else:
                    inner_response = summary_text

                response_payload = {
                    "session_id": session_id,
                    "type": "graph" if resp_type == "graph" else ("large_dataset" if records else "text"),
                    "context_summary": summary_text,
                    "response": inner_response,
                    "records": records,
                    "tableData": records if records else None,
                    "total": total_count,
                    "count": len(records),
                }

                await websocket.send_text(json.dumps(response_payload, default=str))
                await websocket.send_text("[DONE]")
            except Exception as e:
                logger.error("[schemabreakdown_handler WS] Error: %s", e, exc_info=True)
                await websocket.send_text(json.dumps({
                    "session_id": session_id,
                    "type": "error",
                    "response": f"Error: {e}",
                    "context_summary": f"Error: {e}",
                }))
                await websocket.send_text("[DONE]")
    except WebSocketDisconnect:
        logger.info("SchemaBreakdown Dynamic WebSocket disconnected")
