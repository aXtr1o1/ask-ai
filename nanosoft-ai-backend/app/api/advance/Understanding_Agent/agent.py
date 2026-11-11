"""
Understanding Agent

First stage of the FM pipeline. Reads the raw user query and produces:
  - intent          : general | db_query | web_search
  - query_summary   : clean, complete restatement of the query
  - modules         : which FM modules are relevant (db_query only)
  - general_response: direct answer for general queries
  - web_search_summary: live web results for web_search queries

Thought tokens are streamed in real-time via thought_callback.
"""
import logging
import time

import re
from typing import Any, Dict, List, Optional
from google import genai
from google.genai import types
import json as _json
from graphql import graphql_sync

from app.config import settings
from app.api.database.postgres_client import get_db_cursor
from app.api.routes.graphql_route import schema, QueryResolver
from app.api.advance.Understanding_Agent.conversation_memory import conversation_memory
from app.api.advance.Understanding_Agent.schemas import UnderstandingOutput
from app.api.advance.Understanding_Agent.prompt import build_system_prompt 
from app.api.advance.Understanding_Agent.Dynamic.prompt import (
    build_graphql_translation_prompt,
    build_answer_synthesis_prompt,
)
from app.api.advance.gemini_stream import stream_with_thoughts, history_to_contents

logger = logging.getLogger("advance.understanding")

# Build system prompt once at startup (MODULE_FIELDS is static)
_SYSTEM_PROMPT =build_system_prompt()


def get_dynamic_catalog() -> List[Dict[str, Any]]:
    """Retrieves available modules and field keys from schemabreakdown metadata."""
    try:
        with get_db_cursor() as cur:
            cur.execute(
                """
                SELECT m.id, m.name, m.description,
                       COALESCE(
                         jsonb_agg(
                           jsonb_build_object(
                             'canonicalName', f.canonical_name,
                             'sourceName', f.source_name
                           )
                         ) FILTER (WHERE f.canonical_name IS NOT NULL OR f.source_name IS NOT NULL),
                         '[]'::jsonb
                       ) AS fields,
                       COALESCE(jsonb_array_length(d.data), 0) AS record_count
                FROM schemabreakdown.module_metadata m
                LEFT JOIN schemabreakdown.field_metadata f ON f.module_id = m.id
                LEFT JOIN schemabreakdown.data_records d ON d.module_id = m.id
                GROUP BY m.id, m.name, m.description, d.data
                ORDER BY m.id ASC;
                """
            )
            return [
                {
                    "id": r[0],
                    "name": r[1],
                    "description": r[2],
                    "fields": r[3] if isinstance(r[3], list) else _json.loads(r[3]),
                    "record_count": r[4] or 0,
                }
                for r in cur.fetchall()
            ]
    except Exception as e:
        logger.error("[Understanding Agent] Failed to fetch dynamic catalog: %s", e)
        return []


def select_system_prompt(
    trigger: str = "advance",
    user_query: str = "",
    catalog: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Trigger method: strictly isolates Advance vs Dynamic prompt using if-else."""
    if trigger.lower() == "dynamic":
        active_catalog = catalog or get_dynamic_catalog()
        fields_summary = [
            f"Module: '{m['name']}' (Total Database Records: {m.get('record_count', 0)}, Field JSON Keys: {', '.join([f.get('canonicalName') or f.get('sourceName') for f in m.get('fields', [])])})"
            for m in active_catalog
        ]
        return build_graphql_translation_prompt(
            '\n'.join(fields_summary),
            active_catalog[0]['name'] if active_catalog else 'Assets',
            user_query,
        )
    else:
        return _SYSTEM_PROMPT


# =============================================================================
# MAIN FUNCTION
# =============================================================================
def classify_query(
    query:          str,
    session_id:     str,
    thought_callback = None,
    trigger:        str = "advance",
) -> dict:
    """
    Classify a user query using Gemini streaming.

    thought_callback(text_chunk: str): called with each thought token as it
    arrives from the API. Pass None for batch / test-pipeline mode.

    Returns a dict with:
      intent, query_summary, modules, response_format, user_specified_format,
      web_search_summary, general_response, thought, latency
    """
    logger.info("[Understanding Agent] query: %s | trigger: %s", query, trigger)
    start_total = time.perf_counter()

    if trigger.lower() == "dynamic":
        # ── 100% DYNAMIC PIPELINE (NEVER touches Advance prompt) ──
        catalog = get_dynamic_catalog()
        prompt = select_system_prompt("dynamic", query, catalog)
        thought, raw_out, usage = stream_with_thoughts(
            contents=[{"role": "user", "parts": [{"text": prompt}]}],
            config=types.GenerateContentConfig(
                temperature=0.0,
                thinking_config=types.ThinkingConfig(thinking_budget=256, include_thoughts=True),
            ),
            thought_cb=thought_callback,
        )
        match = re.search(r"```(?:graphql)?\s*([\s\S]*?)\s*```", raw_out.strip())
        candidate = match.group(1).strip() if match else raw_out.strip()
        candidate = re.sub(r'^(?:```)?graphql\s*', '', candidate, flags=re.IGNORECASE).strip()
        candidate = re.sub(r'```$', '', candidate).strip()
        candidate = re.sub(r'records\s*\{[^}]*\}', 'total\n    count\n    records', candidate)
        if "records" in candidate and "count" not in candidate:
            candidate = re.sub(r'\brecords\b', 'total\n    count\n    records', candidate, count=1)

        if candidate.startswith("{") or candidate.startswith("query"):
            res = graphql_sync(schema=schema, source=candidate, root_value=QueryResolver())
            data = res.data or {}
            all_recs = []
            total_c = 0
            total_m = 0
            breakdown = {}
            for mod, p in data.items():
                if isinstance(p, dict):
                    c = p.get("count", 0)
                    t = p.get("total", 0)
                    total_c += c
                    total_m += t
                    all_recs.extend(p.get("records", []))
                    breakdown[mod] = {"count": c, "total": t}

            if len(breakdown) > 1:
                b_str = ' and '.join([f"{v['count']} {k.capitalize()}" for k, v in breakdown.items()]) + f" (Total: {total_c})"
            elif len(breakdown) == 1:
                k = next(iter(breakdown))
                b_str = f"{breakdown[k]['count']} {k.capitalize()}"
            else:
                b_str = f"{total_c} records"

            synth_prompt = build_answer_synthesis_prompt(query, total_c, total_m, _json.dumps(all_recs[:5], default=str), b_str)
            _, synth_answer, synth_usage = stream_with_thoughts(
                contents=[{"role": "user", "parts": [{"text": synth_prompt}]}],
                config=types.GenerateContentConfig(temperature=0.2),
            )
            return {
                "intent": "db_query",
                "query_summary": query,
                "modules": list(breakdown.keys()) or [catalog[0]["name"] if catalog else "Assets"],
                "response_format": "PLAIN_TEXT",
                "user_specified_format": False,
                "execution_mode": "retrieval",
                "execution_operations": ["retrieve"],
                "web_search_summary": None,
                "general_response": synth_answer.strip(),
                "graphql_query": candidate,
                "records": all_recs,
                "count": total_c,
                "total": total_m,
                "module_breakdown": breakdown,
                "thought": thought,
                "latency": {"llm_time": 0.0, "total_time": round(time.perf_counter() - start_total, 2)},
                "token_usage": {
                    "input_tokens": usage.get("input_tokens", 0) + synth_usage.get("input_tokens", 0),
                    "output_tokens": usage.get("output_tokens", 0) + synth_usage.get("output_tokens", 0),
                    "total_tokens": usage.get("total_tokens", 0) + synth_usage.get("total_tokens", 0),
                },
            }
        else:
            return {
                "intent": "general",
                "query_summary": None,
                "modules": [],
                "response_format": "PLAIN_TEXT",
                "user_specified_format": False,
                "execution_mode": None,
                "execution_operations": [],
                "web_search_summary": None,
                "general_response": candidate,
                "graphql_query": None,
                "records": [],
                "count": 0,
                "total": 0,
                "thought": thought,
                "latency": {"llm_time": 0.0, "total_time": round(time.perf_counter() - start_total, 2)},
                "token_usage": usage,
            }

    else:
        # ── 100% ADVANCE PIPELINE (NEVER touches Dynamic prompt) ──
        config = types.GenerateContentConfig(
            system_instruction = _SYSTEM_PROMPT,
            response_mime_type = "application/json",
            temperature        = 0.3,
            thinking_config    = types.ThinkingConfig(
                thinking_budget  = 256,
                include_thoughts = True,
            ),
        )

    # Retrieve previous conversation and convert to google.genai format
    history  = conversation_memory.get_history(session_id)
    contents = history_to_contents(history)
    contents.append({"role": "user", "parts": [{"text": f'Query: "{query}"'}]})

    # ── Stream ────────────────────────────────────────────────────────────────
    start_llm = time.perf_counter()
    thought, json_text, usage = stream_with_thoughts(
        contents   = contents,
        config     = config,
        thought_cb = thought_callback,
    )
    llm_time = time.perf_counter() - start_llm

    # ── Parse structured output ───────────────────────────────────────────────
    try:
        raw = _json.loads(json_text)
        if isinstance(raw, list):
            raw = raw[0] if raw else {}
        response = UnderstandingOutput.model_validate(raw)
    except Exception as exc:
        logger.error("[Understanding Agent] JSON parse failed: %s\nRaw: %.300s", exc, json_text)
        raise ValueError(f"Understanding Agent returned unparseable JSON: {exc}") from exc

    # ── Log ───────────────────────────────────────────────────────────────────
    logger.info("[Understanding Agent] tokens   : input=%d output=%d thought=%d total=%d",
                usage.get("input_tokens", 0), usage.get("output_tokens", 0), usage.get("thought_tokens", 0), usage.get("total_tokens", 0))
    logger.info("[Understanding Agent] latency  : llm=%.2fs", llm_time)
    logger.info("[Understanding Agent] intent   : %s", response.intent)
    logger.info("[Understanding Agent] summary  : %s", response.query_summary)
    logger.info("[Understanding Agent] modules  : %s", response.modules)
    logger.info("[Understanding Agent] format   : %s | user_specified: %s",
                response.response_format, response.user_specified_format)
    logger.info("[Understanding Agent] exec_mode: %s | operations: %s",
                response.execution_mode, response.execution_operations)

    # ── Web search grounding ──────────────────────────────────────────────────
    web_search_summary = None
    web_search_time    = 0.0
    if response.intent == "web_search":
        start_ws = time.perf_counter()
        try:
            client = genai.Client(api_key=settings.GOOGLE_API_KEY)
            search_response = client.models.generate_content(
                model   = "gemini-2.5-flash",
                contents = (
                    f"Search for information relevant to this facility management query: {query}\n"
                    f"Provide a concise, factual summary of the most relevant findings."
                ),
                config  = types.GenerateContentConfig(
                    tools=[types.Tool(google_search=types.GoogleSearch())],
                ),
            )
            summary = ""
            if search_response.candidates:
                for part in (search_response.candidates[0].content.parts or []):
                    if hasattr(part, "text") and part.text:
                        summary += part.text
            web_search_summary = summary.strip() or "Web search returned no relevant results."
        except Exception as e:
            logger.error("[Understanding Agent] web_search failed: %s", e)
            web_search_summary = f"Web search failed: {e}"
        finally:
            web_search_time = time.perf_counter() - start_ws
        logger.info("[Understanding Agent] latency  : web_search=%.2fs", web_search_time)

    total_time = time.perf_counter() - start_total
    logger.info("[Understanding Agent] latency  : total=%.2fs", total_time)

    return {
        "intent":                response.intent,
        "query_summary":         response.query_summary or query,      # fallback to raw query if None
        "modules":               response.modules,
        "response_format":       response.response_format or "PLAIN_TEXT",
        "user_specified_format": bool(response.user_specified_format),  # None → False
        "execution_mode":        response.execution_mode,
        "execution_operations":  list(response.execution_operations or []),
        "web_search_summary":    web_search_summary,
        "general_response":      response.general_response,
        "thought":               thought,
        "latency": {
            "llm_time":        round(llm_time,        2),
            "web_search_time": round(web_search_time, 2),
            "total_time":      round(total_time,       2),
        },
        "token_usage": {
            "input_tokens":   usage.get("input_tokens", 0),
            "output_tokens":  usage.get("output_tokens", 0),
            "thought_tokens": usage.get("thought_tokens", 0),
            "total_tokens":   usage.get("total_tokens", 0),
        },
    }