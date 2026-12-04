# Dynamic Understanding Agent — same Gemini streaming logic as static, but prompt is built from live DB schema per client
import logging
import time
import re
from typing import Any, Dict, List, Optional

from google import genai
from google.genai import types
import json as _json

from app.config import settings
from app.api.advance_dynamic.Understanding_Agent.conversation_memory import conversation_memory
from app.api.advance_dynamic.Understanding_Agent.schemas import UnderstandingOutput
from app.api.advance_dynamic.Understanding_Agent.prompt import build_dynamic_system_prompt
from app.api.advance.gemini_stream import stream_with_thoughts, history_to_contents

logger = logging.getLogger("advance_dynamic.understanding")

# Neutral enterprise-assistant framing avoids Gemini's PROHIBITED_CONTENT false positive queries.
_USER_TURN_PREFIX = (
    "Classify this enterprise assistant query (general, database dataset query, or web search)"
)


# =============================================================================
# MAIN FUNCTION
# =============================================================================

def classify_dynamic_query(
    query:           str,
    session_id:      str,
    client_name:     str,
    thought_callback = None,
) -> dict:
    """
    Classify a user query using Gemini streaming for a specific client's dynamic schema.

    Identical streaming logic to the static classify_query(), but:
      - builds the system prompt from live DB data for this client_name
      - no GraphQL, no static MODULE_FIELDS

    Returns the same dict shape as the static agent:
      intent, query_summary, modules, response_format, user_specified_format,
      execution_mode, execution_operations, web_search_summary, general_response,
      thought, latency, token_usage
    """
    logger.info("[Dynamic UA] query=%s | client=%s", query, client_name)
    start_total = time.perf_counter()

    # Build system prompt fresh from DB every request (small catalog, fast query)
    system_prompt = build_dynamic_system_prompt(client_name)

    # Retrieve conversation history for this session
    history = conversation_memory.get_history(session_id)
    contents = history_to_contents(history, user_turn_prefix=_USER_TURN_PREFIX)
    contents.append({"role": "user", "parts": [{"text": f"{_USER_TURN_PREFIX}: {_json.dumps(query)}"}]})

    config = types.GenerateContentConfig(
        system_instruction=system_prompt,
        response_mime_type="application/json",
        temperature=0.3,
        thinking_config=types.ThinkingConfig(
            thinking_budget=1024,
            include_thoughts=True,
        ),
    )

    # ── LLM call with thought streaming ─────────────────────────────────────
    start_llm = time.perf_counter()
    thought, json_text, usage = stream_with_thoughts(
        contents=contents,
        config=config,
        model="gemini-2.5-flash",
        thought_cb=thought_callback,
    )
    llm_time = time.perf_counter() - start_llm

    # ── Parse structured output ──────────────────────────────────────────────
    try:
        # Strip markdown code fences if present
        clean = re.sub(r"^```(?:json)?\s*|\s*```$", "", json_text.strip(), flags=re.DOTALL)
        raw = _json.loads(clean)
        if isinstance(raw, list):
            raw = raw[0] if raw else {}
        response = UnderstandingOutput.model_validate(raw)
    except Exception as exc:
        logger.error("[Dynamic UA] JSON parse failed: %s\nRaw: %.300s", exc, json_text)
        raise ValueError(f"Dynamic Understanding Agent returned unparseable JSON: {exc}") from exc

    # ── Log ──────────────────────────────────────────────────────────────────
    logger.info("[Dynamic UA] intent=%s | modules=%s | mode=%s | ops=%s | summary=%s",
                response.intent, response.modules, response.execution_mode,
                response.execution_operations, response.query_summary)

    # ── Web search grounding (unchanged from static) ─────────────────────────
    web_search_summary = None
    web_search_time    = 0.0
    if response.intent == "web_search":
        start_ws = time.perf_counter()
        try:
            client = genai.Client(api_key=settings.GOOGLE_API_KEY)
            search_response = client.models.generate_content(
                model   = "gemini-2.5-flash",
                contents= (
                    f"Search for information relevant to this query: {query}\n"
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
            logger.error("[Dynamic UA] web_search failed: %s", e)
            web_search_summary = f"Web search failed: {e}"
        finally:
            web_search_time = time.perf_counter() - start_ws

    total_time = time.perf_counter() - start_total
    logger.info("[Dynamic UA] latency: llm=%.2fs total=%.2fs", llm_time, total_time)

    return {
        "intent":                response.intent,
        "query_summary":         response.query_summary or query,
        "modules":               response.modules,
        "response_format":       response.response_format or "PLAIN_TEXT",
        "user_specified_format": bool(response.user_specified_format),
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

