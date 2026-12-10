"""
dynamic_chat_websocket_handler.py — Dedicated WebSocket endpoint for Dynamic Normal Iqqra.
Streams real-time conversational and tabular answers for simple user-uploaded data questions at ws://.../api/dynamic/chat.
"""
import json
import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.services.dynamic_normal_service import dynamic_normal_service

logger = logging.getLogger("dynamic_chat_websocket")
dynamic_chat_websocket_router = APIRouter()


@dynamic_chat_websocket_router.websocket("/dynamic/chat")
async def dynamic_chat_websocket_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint for Dynamic Normal Iqqra.
    Receives JSON messages: { query, sessionId, clientName, userName, userId }
    Returns real-time responses and data tables.
    """
    await websocket.accept()
    logger.info("✅ Dynamic Normal WebSocket connection accepted")

    try:
        while True:
            raw_text = await websocket.receive_text()
            if raw_text.strip() == "ping":
                await websocket.send_text("pong")
                continue

            try:
                data = json.loads(raw_text)
            except Exception:
                data = {"query": raw_text}

            query = str(data.get("query") or data.get("message") or "").strip()
            session_id = data.get("sessionId") or data.get("session_id") or "dynamic_default_session"
            client_name = (data.get("clientName") or data.get("client_name") or data.get("userName") or "").strip()
            user_name = data.get("userName") or data.get("user_name") or ""
            raw_uid = data.get("userId") or data.get("user_id")
            user_id = int(raw_uid) if raw_uid and str(raw_uid).isdigit() else None
            is_graph = bool(data.get("isGraph") or data.get("is_graph") or False)

            if not query:
                continue

            if not client_name or client_name.lower() in ("anonymous", "null", "undefined"):
                await websocket.send_text(json.dumps({
                    "session_id": session_id,
                    "type": "error",
                    "response": "Organization is required. Please log in to your account.",
                }))
                await websocket.send_text("[DONE]")
                continue

            logger.info("💬 [Dynamic WS] client='%s' session='%s' query='%s'", client_name, session_id, query)

            try:
                text_response, data_payload = await dynamic_normal_service.process_dynamic_query(
                    query=query,
                    session_id=session_id,
                    client_name=client_name,
                    user_name=user_name,
                    user_id=user_id,
                )

                records = (data_payload.get("records") if data_payload else []) or []
                total_count = (data_payload.get("total_count") if data_payload else len(records)) or len(records)
                resp_type = (data_payload.get("type") if data_payload else "text") or "text"
                if is_graph and records:
                    resp_type = "graph"

                graph_records = (data_payload.get("records") or data_payload.get("data") or records) if data_payload else records
                keys = list(graph_records[0].keys()) if graph_records and isinstance(graph_records[0], dict) else []
                label_key = (data_payload.get("label_key") if data_payload else None) or (keys[0] if len(keys) > 0 else "")
                value_key = (data_payload.get("value_key") if data_payload else None) or (keys[1] if len(keys) > 1 else "")

                if resp_type == "graph" and graph_records and label_key and value_key:
                    effective_type = "graph"
                    inner_response = json.dumps({
                        "type": "graph",
                        "chart_type": data_payload.get("chart_type") or "bar",
                        "context_summary": text_response,
                        "label_key": label_key,
                        "value_key": value_key,
                        "records": graph_records,
                    }, default=str)
                elif records:
                    effective_type = "large_dataset"
                    inner_response = json.dumps({
                        "type": "large_dataset",
                        "context_summary": text_response,
                        "records": records,
                        "total_count": total_count,
                        "search_context": {
                            "dataset_name": (data_payload.get("module") or "Data").title(),
                            "total_count": total_count,
                            "summary_line": text_response,
                        },
                    }, default=str)
                else:
                    effective_type = "text"
                    inner_response = text_response

                response_obj = {
                    "session_id": session_id,
                    "type": effective_type,
                    "context_summary": text_response,
                    "response": inner_response,
                    "records": records,
                    "tableData": records if records else None,
                    "total": total_count,
                    "count": len(records),
                    "data": data_payload,
                }
                await websocket.send_text(json.dumps(response_obj, default=str))
                await websocket.send_text("[DONE]")

            except Exception as e:
                logger.error("❌ Error in Dynamic Normal WebSocket: %s", e, exc_info=True)
                error_obj = {
                    "session_id": session_id,
                    "error": f"An error occurred while processing your request: {e}",
                }
                await websocket.send_text(json.dumps(error_obj))
                await websocket.send_text("[DONE]")

    except WebSocketDisconnect:
        logger.info("🔌 Dynamic Normal WebSocket disconnected")
    except Exception as e:
        logger.error("❌ Unexpected WebSocket error: %s", e)

