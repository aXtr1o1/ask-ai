"""
FM Formatting Agent

Sits after execution_node and before the API/frontend response.

RESPONSIBILITIES:
  Write the explanation/context for the response.

DATA FLOW:
  TABLE / GRAPH   — LLM receives query + planned_steps only (no row values).
                    Frontend renders the data. LLM writes the analytical
                    context paragraph that appears above the rendered data.

  PLAIN_TEXT      — LLM receives query + planned_steps + final_answer.
                    LLM writes the complete polished response.

Public API:
  format_response(formatting_context, query_summary, thought_callback) → dict
"""
from __future__ import annotations

import json
import logging
import time

from google.genai import types

from app.api.advance.Formatting_agent.prompt   import build_formatting_prompt
from app.api.advance.Formatting_agent._helpers import _log_input, _log_output
from app.api.advance.Formatting_agent.dashboard_rules import DASHBOARD_FORMATTING_INSTRUCTIONS
from app.api.advance.gemini_stream             import stream_with_thoughts

logger = logging.getLogger("advance.formatting")

_DATA_HEAVY_FORMATS = {"TABLE", "GRAPH"}

_FORMAT_TO_RESPONSE_TYPE = {
    "TABLE":      "table-response",
    "GRAPH":      "graph-response",
    "PLAIN_TEXT": "plain-response",
    "WEB_SEARCH": "web-response",
}


# =============================================================================
# PUBLIC API
# =============================================================================

def format_response(
    formatting_context: dict,
    query_summary:      str | None = None,
    thought_callback               = None,
) -> dict:
    """
    Call the Formatting Agent LLM to write the explanation for the response.

    Args:
        formatting_context: Output of build_formatting_context() — contains
                            planned_steps, response_format, shape_descriptor,
                            format_overridden, and (for PLAIN_TEXT) final_answer.
        query_summary:      The user's query summary for context.
        thought_callback:   Optional callable — receives thought token chunks
                            in real time for SSE streaming to the frontend.

    Returns:
        {
            "response_type":  str,   # "table-response" | "graph-response" | "plain-response"
            "layout":         str,   # "TABLE" | "GRAPH" | "PLAIN_TEXT"
            "explanation":    str,   # LLM-written analytical context or full answer
            "final_answer":   Any,   # raw computed value (None for data-heavy formats)
        }
    """
    # ── Extract from formatting_context ───────────────────────────────────────
    planned_steps     = formatting_context.get("planned_steps",     [])
    response_format   = formatting_context.get("response_format",   "PLAIN_TEXT").upper()
    final_answer      = formatting_context.get("final_answer",      None)
    shape_descriptor  = formatting_context.get("shape_descriptor",  {})
    search_context    = formatting_context.get("search_context")
    # Dashboard component list produced by DashboardComposer (deterministic, no LLM).
    # May be an empty list if composition was skipped or failed gracefully.
    dashboard         = formatting_context.get("dashboard",          [])
    dashboard_rules   = formatting_context.get(
        "formatting_instructions",
        DASHBOARD_FORMATTING_INSTRUCTIONS,
    )

    # Extract component titles + types for the prompt — structure only, no values.
    # The LLM uses this to reference the exact visuals the user is seeing. subtitle
    # is included when present — for a KPI whose title is a raw category value
    # (e.g. "True"), it names the field that value belongs to, which the title
    # alone can't convey.
    dashboard_summary = [
        {
            "type": item.get("type", ""),
            "title": item.get("title", ""),
            **({"subtitle": item["subtitle"]} if item.get("subtitle") else {}),
        }
        for item in dashboard
        if isinstance(item, dict) and item.get("type") and item.get("title")
    ]

    is_data_heavy = response_format in _DATA_HEAVY_FORMATS
    search_context_block = (
        "Search context:\n"
        + json.dumps(search_context, indent=2, ensure_ascii=False, default=str)
        + "\n\n"
        if search_context is not None
        else ""
    )

    _log_input(response_format, query_summary or "", planned_steps, final_answer)

    # ── Build human message ────────────────────────────────────────────────────
    if is_data_heavy:
        comp_list = ""
        if dashboard_summary:
            comp_list = "\n\nRendered dashboard components:\n" + "\n".join(
                f"  • {c.get('type', '')} — {c.get('title', '')}"
                for c in dashboard_summary
            )
        human_content = (
            f"Format: {response_format}\n\n"
            f"User question:\n{query_summary or '(not provided)'}\n\n"
            f"Computation steps:\n{json.dumps(planned_steps, indent=2)}"
            f"{comp_list}\n\n"
            f"{search_context_block}"
        )

    else:
        human_content = (
            f"Format: {response_format}\n\n"
            f"User question:\n{query_summary or '(not provided)'}\n\n"
            f"Computation steps:\n{json.dumps(planned_steps, indent=2)}\n\n"
            f"{search_context_block}"
            f"Computed result:\n{json.dumps(final_answer, indent=2, default=str)}\n"
        )

    system_prompt = build_formatting_prompt(
        response_format,
        shape_descriptor  = shape_descriptor,
        dashboard_summary = dashboard_summary,
    ) + "\n\n" + dashboard_rules

    # Matches prompt.py's own condition for switching to the JSON
    # {explanation, kpi_descriptions} shape — see build_formatting_prompt.
    kpi_titles = [c.get("title", "") for c in dashboard_summary if c.get("type") == "kpi"]
    wants_kpi_descriptions = False  # Disabled: keep KPI cards clean and concise

    # ── Stream LLM ────────────────────────────────────────────────────────────
    config = types.GenerateContentConfig(
        system_instruction = system_prompt,
        temperature        = 1.0,
        thinking_config    = types.ThinkingConfig(
            thinking_budget  = 256,
            include_thoughts = True,
        ),
        response_mime_type = "application/json" if wants_kpi_descriptions else None,
    )

    explanation   = ""
    input_tokens  = 0
    output_tokens = 0
    thought_tokens  = 0
    total_tokens    = 0
    latency_ms    = 0.0

    try:
        t_start = time.perf_counter()
        _, raw_text, usage = stream_with_thoughts(
            contents   = [{"role": "user", "parts": [{"text": human_content}]}],
            config     = config,
            thought_cb = thought_callback,
        )
        latency_ms    = (time.perf_counter() - t_start) * 1000
        explanation   = raw_text.strip()
        input_tokens  = usage.get("input_tokens",  0)
        output_tokens = usage.get("output_tokens", 0)
        thought_tokens = usage.get("thought_tokens", 0)
        total_tokens = usage.get("total_tokens", 0)

        # Each KPI card needs its own standalone title/definition/calculation/
        # interpretation, not just the one paragraph above the dashboard — the
        # model returns both together so this costs no extra LLM call. Merge
        # onto each KPI component by its CURRENT title (the same title the
        # model was given under DASHBOARD COMPONENTS). Only "kpi" components
        # carry these fields on the frontend — charts/tables are left alone
        # even if the model includes stray entries for them.
        if wants_kpi_descriptions:
            try:
                parsed = json.loads(explanation)
                explanation = str(parsed.get("explanation", "")).strip()
                kpi_descriptions = parsed.get("kpi_descriptions") or {}
                for component in dashboard:
                    if not (isinstance(component, dict) and component.get("type") == "kpi"):
                        continue
                    entry = kpi_descriptions.get(component.get("title"))
                    if not isinstance(entry, dict):
                        continue
                    if entry.get("title"):
                        component["title"] = entry["title"]
                    if entry.get("definition"):
                        component["definition"] = entry["definition"]
                    if entry.get("calculation"):
                        component["calculation"] = entry["calculation"]
                    if entry.get("interpretation"):
                        component["interpretation"] = entry["interpretation"]
            except (json.JSONDecodeError, AttributeError) as exc:
                logger.warning("[Formatting Agent] Could not parse kpi_descriptions JSON: %s", exc)

        _log_output(
            response_format = response_format,
            explanation     = explanation,
            latency_ms      = latency_ms,
            input_tokens    = input_tokens,
            output_tokens   = output_tokens,
            thought_tokens  = thought_tokens,
            total_tokens    = total_tokens,
        )

    except Exception as exc:
        logger.error("[Formatting Agent] LLM failed: %s", exc)
        explanation = ""

    # For an error / insufficient_data result, DashboardComposer's single "text"
    # component exists only as a fallback for when this explanation itself
    # couldn't be written — it carries the same reason this explanation was
    # just built from. Once a real explanation exists, keep that component out
    # of the response: the user gets one clear statement of what happened
    # instead of the same thing said twice in two different ways. If the LLM
    # call above failed and explanation is empty, leave the fallback in place
    # so the user still gets a meaningful answer instead of a blank response.
    shape = (shape_descriptor or {}).get("shape", "")
    if explanation and shape in ("error", "insufficient_data"):
        dashboard = [c for c in dashboard if not (isinstance(c, dict) and c.get("type") == "text")]

    return {
        "response_type": _FORMAT_TO_RESPONSE_TYPE.get(
            response_format,
            "plain-response",
        ),
        "layout": response_format,
        "explanation": explanation,
        "final_answer": final_answer,
        "dashboard": dashboard,

        # Token usage for this agent.
        "token_usage": {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "thought_tokens": thought_tokens,
            "total_tokens": total_tokens,
        },
    }