# Dynamic Analysis Agent — identical streaming/validation logic as static, but metadata comes from DB per client
import json as _json
import logging
import time

from google.genai import types

from app.api.advance_dynamic.analysis.schemas import AnalysisOutput
from app.api.advance_dynamic.analysis.prompt import get_dynamic_system_prompt
from app.api.advance_dynamic.catalog import get_client_metadata, get_client_mandatory_fields
from app.api.advance.gemini_stream import stream_with_thoughts

logger = logging.getLogger("advance_dynamic.analysis")


# =============================================================================
# MAIN FUNCTION
# =============================================================================

def analyze_dynamic_query(
    query_summary:   str,
    modules:         list[str],
    client_name:     str,
    thought_callback = None,
    last_db_turn:    dict | None = None,
) -> dict:
    """
    Run the dynamic Analysis Agent on a cleaned query summary.

    Identical logic to the static analyze_query() but:
      - metadata and enums come from schemabreakdown DB tables (via catalog.py)
      - mandatory field injection uses is_identifier=True from the same DB
      - no MODULE_SCHEMAS static import

    Returns the same dict shape as the static agent:
      reasoning, limit, modules, filter_fields, filter_values, thought, latency, token_usage
    """
    start_total = time.perf_counter()

    # ── Metadata log ──────────────────────────────────────────────────────────
    loaded_meta  = get_client_metadata(client_name, modules)
    meta_summary = ", ".join(
        f"{mod}({len(fields)} fields)" for mod, fields in loaded_meta.items()
    )
    logger.info("[Dynamic AA] metadata loaded — %s", meta_summary)

    system_prompt = get_dynamic_system_prompt(client_name, modules)

    config = types.GenerateContentConfig(
        system_instruction = system_prompt,
        response_mime_type = "application/json",
        temperature        = 0.5,
        thinking_config    = types.ThinkingConfig(
            thinking_budget  = 512,
            include_thoughts = True,
        ),
    )

    # ── Build user message — inject previous context block if available ────────
    user_message = query_summary

    if last_db_turn and last_db_turn.get("modules"):
        prev_summary       = last_db_turn.get("query_summary", "")
        prev_modules       = ", ".join(last_db_turn.get("modules", []))
        prev_filter_fields = last_db_turn.get("filter_fields", {})
        prev_filter_values = last_db_turn.get("filter_values", {})

        fields_parts = []
        for mod, fields in prev_filter_fields.items():
            if isinstance(fields, dict) and fields:
                fields_parts.append(f"{mod}: [{', '.join(fields.keys())}]")
        fields_str = " | ".join(fields_parts) or "none"

        values_parts = []
        for mod, vals in prev_filter_values.items():
            if isinstance(vals, dict) and vals:
                pairs = ", ".join(f"{k}={v}" for k, v in vals.items())
                values_parts.append(f"{mod}: {{{pairs}}}")
        values_str = " | ".join(values_parts) or "none"

        context_block = (
            f"[PREVIOUS QUERY CONTEXT — use only if current query is a follow-up or refinement]\n"
            f"Query was about : {prev_summary}\n"
            f"Modules used    : {prev_modules}\n"
            f"Fields retrieved: {fields_str}\n"
            f"Filters applied : {values_str}\n"
            f"{'─' * 60}\n\n"
            f"Current query:\n{query_summary}"
        )
        user_message = context_block
        logger.info("[Dynamic AA] previous db_query context injected — modules=%s", prev_modules)
    else:
        logger.info("[Dynamic AA] no previous db_query context")

    # ── LLM call ──────────────────────────────────────────────────────────────
    start_llm = time.perf_counter()
    thought, json_text, usage = stream_with_thoughts(
        contents=[{"role": "user", "parts": [{"text": user_message}]}],
        config=config,
        model="gemini-2.5-flash",
        thought_cb=thought_callback,
    )
    llm_time = time.perf_counter() - start_llm

    # ── Parse structured output ───────────────────────────────────────────────
    try:
        import re
        clean = re.sub(r"^```(?:json)?\s*|\s*```$", "", json_text.strip(), flags=re.DOTALL)
        raw = _json.loads(clean)
        if isinstance(raw, list):
            raw = raw[0] if raw else {}
        response = AnalysisOutput.model_validate(raw)
    except Exception as exc:
        logger.error("[Dynamic AA] JSON parse failed: %s\nRaw: %.300s", exc, json_text)
        raise ValueError(f"Dynamic Analysis Agent returned unparseable JSON: {exc}") from exc

    logger.info("[Dynamic AA] tokens: input=%d output=%d thought=%d",
                usage.get("input_tokens", 0), usage.get("output_tokens", 0), usage.get("thought_tokens", 0))

    # ── Validate modules ──────────────────────────────────────────────────────
    raw_modules = getattr(response, "modules", None) or list((response.filter_fields or {}).keys())
    valid_modules = [m for m in raw_modules if m in modules] if raw_modules else modules
    if not valid_modules:
        valid_modules = modules  # fallback: keep all requested modules

    # ── Validate filter_fields: only keep fields that exist in DB metadata ────
    valid_filter_fields: dict[str, dict[str, str]] = {}
    for mod in valid_modules:
        mod_schema = loaded_meta.get(mod, {})
        llm_fields = (response.filter_fields or {}).get(mod, {})

        if not llm_fields:
            # LLM returned empty → fetch all fields (list-all intent)
            valid_filter_fields[mod] = {f: desc for f, desc in mod_schema.items()}
        else:
            # Whitelist: only keep fields that exist in DB
            valid_filter_fields[mod] = {
                f: llm_fields[f] for f in llm_fields if f in mod_schema
            }
        logger.info("[Dynamic AA] [%s] filter_fields (%d): %s",
                    mod, len(valid_filter_fields[mod]), list(valid_filter_fields[mod].keys()))

    # ── Validate filter_values: inject filter_fields for fields in filter_values ─
    valid_filter_values: dict[str, dict] = {}
    for mod in valid_modules:
        mod_schema  = loaded_meta.get(mod, {})
        mod_fv      = (response.filter_values or {}).get(mod, {})
        injected_fv = []
        cleaned_fv  = {}
        for fv_field, fv_val in mod_fv.items():
            if fv_field not in mod_schema:
                logger.warning("[Dynamic AA] [%s] filter_value field '%s' not in schema — dropped", mod, fv_field)
                continue
            cleaned_fv[fv_field] = fv_val
            if fv_field not in valid_filter_fields[mod]:
                valid_filter_fields[mod][fv_field] = mod_schema[fv_field]
                injected_fv.append(fv_field)
        valid_filter_values[mod] = cleaned_fv
        if injected_fv:
            logger.info("[Dynamic AA] [%s] injected filter_fields from filter_values: %s", mod, injected_fv)

    # ── Mandatory field injection (is_identifier=True fields) ─────────────────
    mandatory_map = get_client_mandatory_fields(client_name)
    logger.info("[Dynamic AA] — Mandatory field injection pass —")
    for mod in valid_modules:
        mandatory_list = mandatory_map.get(mod, [])
        mod_schema     = loaded_meta.get(mod, {})
        injected       = []
        for mand_field in mandatory_list:
            if mand_field in valid_filter_fields[mod]:
                continue  # already selected
            if mand_field in mod_schema:
                valid_filter_fields[mod][mand_field] = mod_schema[mand_field]
                injected.append(mand_field)
        if injected:
            logger.info("[Dynamic AA] [%s] mandatory fields injected: %s", mod, injected)

    total_time = time.perf_counter() - start_total
    logger.info("[Dynamic AA] latency: total=%.2fs", total_time)

    return {
        "reasoning":     response.reasoning,
        "limit":         response.limit,
        "modules":       valid_modules,
        "filter_fields": valid_filter_fields,
        "filter_values": valid_filter_values,
        "thought":       thought,
        "latency": {
            "llm_time":   round(llm_time,   2),
            "total_time": round(total_time, 2),
        },
        "token_usage": {
            "input_tokens":   usage.get("input_tokens", 0),
            "output_tokens":  usage.get("output_tokens", 0),
            "thought_tokens": usage.get("thought_tokens", 0),
            "total_tokens":   usage.get("total_tokens", 0),
        },
    }

