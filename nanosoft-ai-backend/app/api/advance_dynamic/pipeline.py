# Dynamic LangGraph pipeline — same graph shape as static advance pipeline, all dynamic imports, client_name flows through state
import logging
from langgraph.graph import StateGraph, START, END

from app.api.advance_dynamic.schemas import DynamicAdvancePipelineState
from app.api.advance_dynamic.Understanding_Agent.agent import classify_dynamic_query
from app.api.advance_dynamic.Understanding_Agent.conversation_memory import conversation_memory
from app.api.advance_dynamic.analysis.agent import analyze_dynamic_query
from app.api.advance_dynamic.retrieval.layer import run_dynamic_retrieval_layer
from app.api.advance_dynamic.preprocessing.layer import preprocess_dynamic_records

from app.api.advance_dynamic.execution_agent.agent.agent import run_execution
from app.api.advance_dynamic.execution_agent.output.context_builder import build_formatting_context
from app.api.advance_dynamic.Formatting_agent.agent import format_response
from app.api.advance_dynamic.Understanding_Agent.schemas import VALID_EXECUTION_OPERATIONS

logger = logging.getLogger("advance_dynamic.pipeline")


# =============================================================================
# NODES
# =============================================================================

def understanding_node(state: DynamicAdvancePipelineState) -> dict:
    """Run the dynamic Understanding Agent to classify intent and select modules."""
    result = classify_dynamic_query(
        query=state["query"],
        session_id=state["session_id"],
        client_name=state["client_name"],
        thought_callback=None,
    )
    logger.info("[Dynamic Pipeline] ✔ understanding_node | intent=%s | modules=%s",
                result["intent"], result["modules"])
    return {
        "intent":               result["intent"],
        "query_summary":        result["query_summary"],
        "modules":              result["modules"],
        "response_format":      result.get("response_format", "PLAIN_TEXT"),
        "user_specified_format":result.get("user_specified_format", False),
        "execution_mode":       result.get("execution_mode"),
        "execution_operations": result.get("execution_operations", []),
        "general_response":     result.get("general_response"),
        "web_search_summary":   result.get("web_search_summary"),
        "ua_token_usage":       result.get("token_usage", {}),
    }


def analysis_node(state: DynamicAdvancePipelineState) -> dict:
    """Run the dynamic Analysis Agent to decide which fields and filters to use."""
    result = analyze_dynamic_query(
        query_summary    = state["query_summary"] or state["query"],
        modules          = state["modules"],
        client_name      = state["client_name"],
        thought_callback = None,
        last_db_turn     = conversation_memory.get_last_db_turn(state["session_id"]),
    )
    logger.info("[Dynamic Pipeline] ✔ analysis_node | modules=%s | filter_fields=%s",
                result["modules"], result["filter_fields"])
    return {
        "filter_fields":  result["filter_fields"],
        "filter_values":  result["filter_values"],
        "limit":          result.get("limit"),
        "aa_token_usage": result.get("token_usage", {}),
    }


def retrieval_node(state: DynamicAdvancePipelineState) -> dict:
    """Fetch data from schemabreakdown.sp_universal_query_v2 for each module."""
    result = run_dynamic_retrieval_layer(
        client_name   = state["client_name"],
        user_id       = state.get("user_id", ""),
        modules       = state["modules"],
        filter_values = state.get("filter_values", {}),
        filter_fields = state.get("filter_fields", {}),
        limit         = state.get("limit"),
    )
    logger.info("[Dynamic Pipeline] ✔ retrieval_node | modules=%s", list(result.keys()))
    return {"retrieved_data": result}


def preprocessing_node(state: DynamicAdvancePipelineState) -> dict:
    """Clean retrieved records using DB-driven type map before they reach the execution tools."""
    retrieved_data = state.get("retrieved_data", {})
    if retrieved_data:
        preprocessed_data = preprocess_dynamic_records(retrieved_data, state["client_name"])
        logger.info("[Dynamic Pipeline] ✔ preprocessing_node | cleaned data")
    else:
        preprocessed_data = {}
    return {"retrieved_data": preprocessed_data}


def _is_giveup_result(execution_result: dict) -> bool:
    """Detect when the planner gave up — returned only an error key instead of real data."""
    answer = execution_result.get("answer")
    return isinstance(answer, dict) and set(answer.keys()) == {"error"}


def execution_node(state: DynamicAdvancePipelineState) -> dict:
    """Run the Execution Agent (planner LLM + deterministic queue runner). Retry once with mode=mixed if giveup."""
    preprocessed_data  = state.get("retrieved_data", {})
    modules            = state.get("modules", [])
    question           = state.get("query_summary") or state.get("query", "")
    filter_fields      = state.get("filter_fields", {})
    response_format    = state.get("response_format", "PLAIN_TEXT")
    user_specified     = state.get("user_specified_format", False)
    execution_mode     = state.get("execution_mode")
    execution_ops      = state.get("execution_operations", [])

    client_name        = state.get("client_name")

    logger.info("[Dynamic Pipeline] → execution_node | question=%s | modules=%s",
                question[:100], modules)

    execution_result = run_execution(
        question             = question,
        filter_fields        = filter_fields,
        modules              = modules,
        filtered_records     = preprocessed_data,
        response_format      = response_format,
        user_specified       = user_specified,
        execution_mode       = execution_mode,
        execution_operations = execution_ops,
        filter_values        = state.get("filter_values", {}),
        limit                = state.get("limit"),
        client_name          = client_name,
    )

    # ── Retry once with mode=mixed if planner gave up ─────────────────────────
    if _is_giveup_result(execution_result):
        logger.warning("[Dynamic Pipeline] execution_node: giveup detected — retrying with mode=mixed")
        retry_result = run_execution(
            question             = question,
            filter_fields        = filter_fields,
            modules              = modules,
            filtered_records     = preprocessed_data,
            response_format      = response_format,
            user_specified       = user_specified,
            execution_mode       = "mixed",
            execution_operations = sorted(VALID_EXECUTION_OPERATIONS),
            filter_values        = state.get("filter_values", {}),
            limit                = state.get("limit"),
            client_name          = client_name,
        )
        if not _is_giveup_result(retry_result):
            logger.info("[Dynamic Pipeline] ✔ execution_node: retry succeeded with mode=mixed")
            execution_result = retry_result
        else:
            logger.warning("[Dynamic Pipeline] ✘ execution_node: retry also gave up")

    formatting_context = build_formatting_context(
        execution_result = execution_result,
        suggested_format = response_format,
        user_specified   = user_specified,
    )
    logger.info("[Dynamic Pipeline] ✔ execution_node | status=%s | format=%s",
                execution_result.get("status"), formatting_context.get("response_format"))
    return {
        "execution_result":   execution_result,
        "formatting_context": formatting_context,
        "ea_token_usage":     execution_result.get("token_usage", {}),
    }


def formatting_node(state: DynamicAdvancePipelineState) -> dict:
    """Run the Formatting Agent to convert execution output into a user-readable response."""
    formatting_context = state.get("formatting_context") or {}
    query_summary      = state.get("query_summary") or state.get("query", "")

    logger.info("[Dynamic Pipeline] → formatting_node | format=%s",
                formatting_context.get("response_format", "?"))

    formatted_result = format_response(
        formatting_context=formatting_context,
        query_summary=query_summary,
    )

    ua_tokens = int((state.get("ua_token_usage") or {}).get("total_tokens", 0))
    aa_tokens = int((state.get("aa_token_usage") or {}).get("total_tokens", 0))
    ea_tokens = int((state.get("ea_token_usage") or {}).get("total_tokens", 0))
    fa_tokens = int((formatted_result.get("token_usage") or {}).get("total_tokens", 0))
    total_tokens = ua_tokens + aa_tokens + ea_tokens + fa_tokens

    logger.info("[Dynamic Pipeline] 📊 TOKEN USAGE | UA=%s AA=%s EA=%s FA=%s TT=%s",
                ua_tokens, aa_tokens, ea_tokens, fa_tokens, total_tokens)

    return {
        "formatted_result": formatted_result,
        "fa_token_usage":   formatted_result.get("token_usage", {}),
        "total_tokens":     total_tokens,
    }


# =============================================================================
# ROUTING
# =============================================================================

def route_after_understanding(state: DynamicAdvancePipelineState) -> str:
    """Route to analysis if db_query, otherwise end (for general/web_search)."""
    intent = state.get("intent", "general")
    logger.info("[Dynamic Pipeline] ↳ EDGE: intent=%s", intent)
    return "analysis_node" if intent == "db_query" else END


# =============================================================================
# GRAPH COMPILATION
# =============================================================================

def _build_pipeline() -> StateGraph:
    builder = StateGraph(DynamicAdvancePipelineState)
    builder.add_node("understanding_node", understanding_node)
    builder.add_node("analysis_node",      analysis_node)
    builder.add_node("retrieval_node",     retrieval_node)
    builder.add_node("preprocessing_node", preprocessing_node)
    builder.add_node("execution_node",     execution_node)
    builder.add_node("formatting_node",    formatting_node)
    builder.add_edge(START, "understanding_node")
    builder.add_conditional_edges(
        "understanding_node",
        route_after_understanding,
        {"analysis_node": "analysis_node", END: END},
    )
    builder.add_edge("analysis_node",      "retrieval_node")
    builder.add_edge("retrieval_node",     "preprocessing_node")
    builder.add_edge("preprocessing_node", "execution_node")
    builder.add_edge("execution_node",     "formatting_node")
    builder.add_edge("formatting_node",    END)
    return builder.compile()


dynamic_advance_pipeline = _build_pipeline()
logger.info("[Dynamic Pipeline] dynamic_advance_pipeline compiled and ready")

