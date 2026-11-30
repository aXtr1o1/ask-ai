# Dynamic Advance service — same SSE streaming structure as static service, calls dynamic agents with client_name
import json as _json
import logging
import asyncio
import queue as _queue
import threading
from datetime import datetime

from app.api.advance_dynamic.Understanding_Agent.agent import classify_dynamic_query
from app.api.advance_dynamic.Understanding_Agent.conversation_memory import conversation_memory
from app.api.advance_dynamic.analysis.agent import analyze_dynamic_query
from app.api.advance_dynamic.retrieval.layer import run_dynamic_retrieval_layer
from app.api.advance_dynamic.preprocessing.layer import preprocess_dynamic_records
from app.api.advance_dynamic.execution_agent.agent.agent import run_execution
from app.api.advance_dynamic.execution_agent.output.context_builder import build_formatting_context
from app.api.advance_dynamic.Formatting_agent.agent import format_response

from app.services.user_profile_service import (
    calculate_credits,
    update_usage_if_exists,
    update_daily_history,
    get_profile_name_by_external_user_id,
)

logger = logging.getLogger("advance_dynamic.service")


def _collect_date_values(value):
    """Collect ISO date/timestamp values from arbitrary retrieved records."""
    if isinstance(value, dict):
        for item in value.values():
            yield from _collect_date_values(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _collect_date_values(item)
    elif isinstance(value, str) and len(value.strip()) >= 7:
        candidate = value.strip()
        for parse in (
            lambda: datetime.fromisoformat(candidate.replace("Z", "+00:00")),
            lambda: datetime.strptime(candidate, "%d-%m-%Y"),
            lambda: datetime.strptime(candidate, "%d/%m/%Y"),
            lambda: datetime.strptime(candidate, "%Y/%m/%d"),
        ):
            try:
                yield parse().date()
                break
            except (ValueError, TypeError):
                continue


# ── Helpers ────────────────────────────────────────────────────────────────────

def _store_conversation_turn(
    session_id: str,
    query: str,
    final_state: dict,
    intent: str,
) -> None:
    try:
        conversation_memory.add_turn(
            session_id=session_id,
            user_query=query,
            query_summary=final_state.get("query_summary") or query,
            intent=intent,
            modules=final_state.get("modules", []),
            filter_fields=final_state.get("filter_fields", {}),
            filter_values=final_state.get("filter_values", {}),
            general_response=final_state.get("general_response"),
        )
    except Exception as exc:
        logger.warning("[dynamic service] Memory store failed: %s", exc)


# ── Streaming pipeline (runs in a background thread) ─────────────────────────

def _run_streaming_pipeline(
    query:       str,
    session_id:  str,
    client_name: str,
    user_name:   str,
    user_id:     str,
    stream_queue: _queue.Queue,
) -> None:
    """
    Runs the dynamic pipeline in a thread, pushing SSE events into stream_queue.
    Token usage is collected from every LLM-backed agent: UA + AA + EA + FA = TT.
    """
    try:
        ua_total_tokens = aa_total_tokens = ea_total_tokens = fa_total_tokens = 0

        # ── Understanding Agent ───────────────────────────────────────────────
        stream_queue.put({"status": "running_start", "stage": "Understanding Agent"})

        understanding = classify_dynamic_query(
            query=query,
            session_id=session_id,
            client_name=client_name,
            thought_callback=lambda chunk: stream_queue.put({
                "status": "running_chunk", "word": chunk,
            }),
        )

        stream_queue.put({"status": "running_end", "stage": "Understanding Agent"})

        ua_total_tokens = int((understanding.get("token_usage") or {}).get("total_tokens", 0))
        intent        = understanding.get("intent", "general")
        query_summary = understanding.get("query_summary")
        modules       = understanding.get("modules", [])
        response_format = understanding.get("response_format", "PLAIN_TEXT")
        user_specified  = understanding.get("user_specified_format", False)

        # Resolve billing profile early
        user_id_int     = int(user_id) if user_id else None
        _profile_early  = get_profile_name_by_external_user_id(user_name, user_id_int)
        profile_user_id = _profile_early[1] if _profile_early else 0

        filter_fields: dict = {}
        filter_values: dict = {}
        limit = None
        retrieved_data: dict = {}

        # ── Analysis + Retrieval + Preprocessing + Execution (db_query only) ──
        if intent == "db_query":

            stream_queue.put({"status": "running_start", "stage": "Analysis Agent"})

            analysis = analyze_dynamic_query(
                query_summary    = query_summary or query,
                modules          = modules,
                client_name      = client_name,
                thought_callback = lambda chunk: stream_queue.put({
                    "status": "running_chunk", "word": chunk,
                }),
                last_db_turn=conversation_memory.get_last_db_turn(session_id),
            )

            stream_queue.put({"status": "running_end", "stage": "Analysis Agent"})

            aa_total_tokens = int((analysis.get("token_usage") or {}).get("total_tokens", 0))
            filter_fields   = analysis.get("filter_fields", {})
            filter_values   = analysis.get("filter_values", {})
            limit           = analysis.get("limit")

            # ── Retrieval Layer ───────────────────────────────────────────────
            stream_queue.put({"status": "running_start", "stage": "Retrieval Layer"})

            for mod in modules:
                stream_queue.put({"status": "running_chunk", "word": f"Fetching {mod} data..."})

            retrieved_data = run_dynamic_retrieval_layer(
                client_name   = client_name,
                user_id       = str(profile_user_id) if profile_user_id else None,
                modules       = modules,
                filter_values = filter_values,
                filter_fields = filter_fields,
                limit         = limit,
            )

            stream_queue.put({"status": "running_end", "stage": "Retrieval Layer"})

            # ── Preprocessing Layer ───────────────────────────────────────────
            stream_queue.put({"status": "running_start", "stage": "Preprocessing Layer"})

            preprocessed_data = preprocess_dynamic_records(retrieved_data, client_name)

            stream_queue.put({"status": "running_end", "stage": "Preprocessing Layer"})

            # ── Execution Agent ───────────────────────────────────────────────
            stream_queue.put({"status": "running_start", "stage": "Execution Agent"})

            execution_result = run_execution(
                question             = query_summary or query,
                filter_fields        = filter_fields,
                modules              = modules,
                filtered_records     = preprocessed_data,
                thought_callback     = lambda chunk: stream_queue.put({
                    "status": "running_chunk", "word": chunk,
                }),
                response_format      = response_format,
                user_specified       = user_specified,
                execution_mode       = understanding.get("execution_mode"),
                execution_operations = understanding.get("execution_operations", []),
                filter_values        = filter_values,
                limit                = limit,
                client_name          = client_name,
            )

            ea_total_tokens = int((execution_result.get("token_usage") or {}).get("total_tokens", 0))

            formatting_context = build_formatting_context(
                execution_result = execution_result,
                suggested_format = response_format,
                user_specified   = user_specified,
            )

            # Attach retrieval coverage context
            coverage = list(_collect_date_values(retrieved_data))
            formatting_context["search_context"] = {
                "modules":          modules,
                "filters":          {mod: filter_values.get(mod, {}) for mod in modules if filter_values.get(mod)},
                "selected_fields":  {mod: list(filter_fields.get(mod, {}).keys()) for mod in modules},
                "retrieved_record_counts": {
                    mod: len((retrieved_data.get(mod, {}) or {}).get("p_list") or [])
                    for mod in modules
                },
                "limit": limit,
                "available_data_date_coverage": {
                    "start": min(coverage).isoformat(),
                    "end":   max(coverage).isoformat(),
                } if coverage else None,
            }

            # Mark empty retrievals so Formatting Agent responds gracefully
            empty_modules = [
                mod for mod in modules
                if not (retrieved_data.get(mod, {}).get("p_list") or [])
            ]
            if modules and len(empty_modules) == len(modules):
                formatting_context["shape_descriptor"] = {
                    "shape": "empty_retrieval",
                    "reason": "The requested retrieval returned no matching records.",
                }
                formatting_context["response_format"] = "PLAIN_TEXT"
                formatting_context["final_answer"]    = None
                formatting_context["dashboard"]       = []

            stream_queue.put({"status": "running_end", "stage": "Execution Agent"})

        else:
            # general or web_search — skip Analysis/Retrieval/Execution
            execution_result = {}
            if intent == "web_search":
                web_summary = understanding.get("web_search_summary") or ""
                stream_queue.put({"status": "running_start", "stage": "Formatting Agent"})
                formatting_context = {
                    "response_format": "WEB_SEARCH",
                    "planned_steps": [{"step": "web_search", "description": "Live web search results"}],
                    "shape_descriptor": {"shape": "web_search_result", "reason": "External web search result"},
                    "final_answer": web_summary,
                    "dashboard": [],
                }
            else:
                # general
                formatting_context = {
                    "response_format": "PLAIN_TEXT",
                    "planned_steps": [],
                    "shape_descriptor": {"shape": "general_response", "reason": "General conversational request"},
                    "final_answer": understanding.get("general_response"),
                    "dashboard": [],
                }

        # ── Formatting Agent ──────────────────────────────────────────────────
        stream_queue.put({"status": "running_start", "stage": "Formatting Agent"})

        formatted_result = format_response(
            formatting_context = formatting_context,
            query_summary      = query_summary or query,
            thought_callback   = lambda chunk: stream_queue.put({
                "status": "running_chunk", "word": chunk,
            }),
        )

        fa_total_tokens = int((formatted_result.get("token_usage") or {}).get("total_tokens", 0))

        stream_queue.put({"status": "running_end", "stage": "Formatting Agent"})

        # ── Token accounting + billing ────────────────────────────────────────
        total_tokens  = ua_total_tokens + aa_total_tokens + ea_total_tokens + fa_total_tokens
        credits_delta = calculate_credits(total_tokens)

        logger.info("[dynamic service] 📊 TOKEN USAGE | UA=%s AA=%s EA=%s FA=%s TT=%s",
                    ua_total_tokens, aa_total_tokens, ea_total_tokens, fa_total_tokens, total_tokens)

        profile_name = _profile_early[0] if _profile_early else None
        if profile_name:
            try:
                update_usage_if_exists(
                    external_user_id=user_name, name=profile_name, user_id=profile_user_id,
                    tokens_used_delta=total_tokens, request_delta=1,
                    graph_delta=0, credits_delta=credits_delta, audio_seconds_delta=0,
                )
            except Exception as exc:
                logger.warning("[dynamic service] update_usage_if_exists failed: %s", str(exc)[:200])
            try:
                update_daily_history(
                    external_user_id=user_name, name=profile_name, user_id=profile_user_id,
                    credits_delta=credits_delta, audio_seconds_delta=0,
                    graph_delta=0, request_delta=1, tokens_delta=total_tokens,
                )
            except Exception as exc:
                logger.warning("[dynamic service] update_daily_history failed: %s", str(exc)[:200])
        else:
            logger.warning("[dynamic service] Billing profile not found | external_user_id=%s", user_name)

        # ── Conversation memory ───────────────────────────────────────────────
        _store_conversation_turn(
            session_id=session_id,
            query=query,
            final_state={
                "query_summary":   query_summary,
                "modules":         modules,
                "intent":          intent,
                "filter_fields":   filter_fields,
                "filter_values":   filter_values,
                "general_response": understanding.get("general_response"),
            },
            intent=intent,
        )

        # ── Final SSE payload ─────────────────────────────────────────────────
        if intent in ("db_query", "web_search"):
            result_payload = {"formatted_result": formatted_result}
        else:
            result_payload = {
                "general_response": (
                    formatted_result.get("explanation")
                    or understanding.get("general_response")
                ),
            }

        stream_queue.put({"status": "complete", "result": result_payload})

    except Exception as exc:
        logger.error("[dynamic service] Streaming pipeline error: %s", exc, exc_info=True)
        stream_queue.put({"status": "error", "message": str(exc)})

    finally:
        stream_queue.put(None)   # signals SSE generator to close


# ── SSE generator ──────────────────────────────────────────────────────────────

async def stream_dynamic_advance_pipeline(
    query:       str,
    session_id:  str,
    client_name: str,
    user_name:   str,
    user_id:     str,
):
    """
    Async generator that yields SSE-formatted strings.
    The heavy pipeline work runs in a daemon thread so the event loop stays free.
    """
    stream_queue: _queue.Queue = _queue.Queue()
    loop = asyncio.get_event_loop()

    thread = threading.Thread(
        target=_run_streaming_pipeline,
        args=(query, session_id, client_name, user_name, user_id, stream_queue),
        daemon=True,
    )
    thread.start()

    while True:
        try:
            item = await loop.run_in_executor(
                None,
                lambda: stream_queue.get(timeout=120),
            )
        except _queue.Empty:
            logger.warning("[dynamic service] Stream queue timed out")
            yield f"data: {_json.dumps({'status': 'error', 'message': 'Pipeline timeout — please try again.'})}\n\n"
            yield "data: [DONE]\n\n"
            break

        if item is None:
            yield "data: [DONE]\n\n"
            break

        yield f"data: {_json.dumps(item)}\n\n"

