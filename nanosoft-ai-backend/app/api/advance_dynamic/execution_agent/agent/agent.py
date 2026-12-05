"""
FM Analytics Execution Agent — Queue-Driven, Tool-Only Architecture

Flow:
  Phase 1 — Planning (LLM called ONCE):
    question + schema  →  LLM  →  JSON queue of tool steps

  Phase 2 — Execution (no LLM, no loop):
    queue  →  run step by step  →  tools only  →  Execution Context
    filtered_records sit in Execution Context — tools read from there

  Final output:
    Raw tool results. LLM is never involved after Phase 1.
    Status: COMPLETE | PARTIAL | FAILED

Pre-execution guardrails (8 checks) in _validate_queue():
  1. WRONG DATA SHAPE   — scalar arg receiving a list-valued ref
  2. INVALID ARG VALUE  — enum arg with invalid value
  3. MISSING REQUIRED   — required arg absent
  4. WRONG REFERENCE    — $step_N.key with bad output key
  5. WRONG FIELD        — lineage violation (via validate_field_lineage)
  6. WRONG ARG TYPE     — list/scalar/string type mismatch
  7. WRONG DEPENDENCY   — forward reference
  8. TOOL-DATA INCOMPAT — scalar key passed as data= or wrong upstream tool

Public API:
  run_execution(
      question,
      filter_fields,
      modules,
      filtered_records,
  ) → ExecutionResult
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

from google.genai import types

from app.config import settings
from app.api.advance_dynamic.execution_agent.tools.tool_helpers import _strip_markdown
from app.api.advance_dynamic.execution_agent.prompt.tool_meta import (
    TOOL_OUTPUT_KEYS,
    REQUIRED_ARGS,
    OPTIONAL_ARGS,
    LIST_OUTPUT_KEYS,
    SCALAR_OUTPUT_KEYS,
    VALID_ENUM_VALUES,
    LIST_TYPE_ARGS,
    SCALAR_TYPE_ARGS,
    STRING_TYPE_ARGS,
)
from app.api.advance_dynamic.execution_agent.queue.lineage import validate_field_lineage
from app.api.advance_dynamic.execution_agent.prompt.prompts import (
    PLANNER_SYSTEM_PROMPT,
    build_planner_prompt,
    build_date_context,
)
from app.api.advance_dynamic.execution_agent.prompt.tool_router import (
    ALL_TOOLS,
    route_tools,
)
from app.api.advance_dynamic.execution_agent.queue.queue_runner import run_queue
from app.api.advance_dynamic.execution_agent.agent.agent_logger import (
    log_question,
    log_queue,
    log_completion,
)
from app.api.advance_dynamic.catalog import get_client_enum_block
from app.api.advance.gemini_stream import stream_with_thoughts


logger = logging.getLogger("advance.execution.agent")


# =============================================================================
# HELPERS
# =============================================================================

def _extract_refs(val) -> list[str]:
    """Recursively extract all $step_N.key strings from any nested structure."""
    if isinstance(val, str):
        return [val] if val.startswith("$step_") else []
    if isinstance(val, list):
        out = []
        for item in val:
            out.extend(_extract_refs(item))
        return out
    if isinstance(val, dict):
        out = []
        for v in val.values():
            out.extend(_extract_refs(v))
        return out
    return []


def _parse_ref(ref: str) -> tuple[int | None, str | None]:
    """Parse '$step_N.key' into (step_index, key). Returns (None, None) on failure."""
    inner = ref[1:]
    parts = inner.split(".", 1)
    idx_str = parts[0][len("step_"):]
    try:
        idx = int(idx_str)
    except ValueError:
        return None, None
    key = parts[1].split(".")[0].split("[")[0] if len(parts) == 2 else None
    return idx, key


def _fmt_error(step_idx: int, tool_name: str, arg: str, problem: str, got: Any, expected: Any) -> str:
    """Standard error message format for all guardrail violations."""
    return (
        f"Step {step_idx} ({tool_name}): argument '{arg}' — {problem}. "
        f"Got: {got!r}. Expected: {expected}."
    )


# =============================================================================
# GUARDRAILS (called inside _validate_queue)
# =============================================================================

def _check_required_args(step_idx: int, tool_name: str, args: dict) -> list[str]:
    """Guardrail 3: all required arguments must be present and non-None."""
    errors = []
    required = list(REQUIRED_ARGS.get(tool_name, []))

    # Fix 2: for tools that accept data= as an alternative to module,
    # skip the module requirement when data= is present in this step.
    _DATA_OPTIONAL_MODULE_TOOLS = {
        "group_by_and_aggregate",
        "flag_by_threshold",
        "calculate_percentile",
    }
    if tool_name in _DATA_OPTIONAL_MODULE_TOOLS and "data" in args:
        required = [r for r in required if r != "module"]

    for req in required:
        if req not in args or args[req] is None:
            errors.append(
                f"Step {step_idx} ({tool_name}): argument '{req}' — missing required argument. "
                f"Got: (absent). Expected: a valid value. Provided args: {list(args.keys())}."
            )
    return errors


def _check_unknown_args(step_idx: int, tool_name: str, args: dict) -> list[str]:
    """Guardrail 3b: reject arguments this tool does not define at all."""
    if tool_name not in REQUIRED_ARGS and tool_name not in OPTIONAL_ARGS:
        return []
    allowed = set(REQUIRED_ARGS.get(tool_name, [])) | set(OPTIONAL_ARGS.get(tool_name, []))
    unknown = [a for a in args if a not in allowed]
    if not unknown:
        return []
    return [
        f"Step {step_idx} ({tool_name}): argument(s) {unknown!r} — not defined for this tool. "
        f"Got: {unknown}. Expected: one of {sorted(allowed)}."
    ]


def _check_enum_values(step_idx: int, tool_name: str, args: dict) -> list[str]:
    """Guardrail 2: enum arguments must use one of the valid values (literal only)."""
    errors = []
    tool_enums = VALID_ENUM_VALUES.get(tool_name, {})
    for arg_name, valid_vals in tool_enums.items():
        val = args.get(arg_name)
        if val is None:
            continue
        if isinstance(val, str) and val.startswith("$step_"):
            continue  # dynamic ref — cannot validate statically
        if isinstance(val, str) and val not in valid_vals:
            errors.append(_fmt_error(
                step_idx, tool_name, arg_name,
                "invalid enum value",
                val,
                f"one of {valid_vals}",
            ))
    return errors


def _check_arg_types(step_idx: int, tool_name: str, args: dict) -> list[str]:
    """Guardrail 6: validate literal argument types (list vs scalar vs string)."""
    errors = []
    for arg_name, val in args.items():
        if isinstance(val, str) and val.startswith("$step_"):
            continue  # ref — cannot validate type statically
        if arg_name in LIST_TYPE_ARGS:
            if val is not None and not isinstance(val, list):
                errors.append(_fmt_error(
                    step_idx, tool_name, arg_name,
                    "must be a list",
                    type(val).__name__,
                    "list",
                ))
        elif arg_name in SCALAR_TYPE_ARGS:
            if isinstance(val, list):
                errors.append(_fmt_error(
                    step_idx, tool_name, arg_name,
                    "must be a scalar, not a list",
                    "list",
                    "scalar (number or string)",
                ))
        elif arg_name in STRING_TYPE_ARGS:
            if isinstance(val, (list, dict)):
                errors.append(_fmt_error(
                    step_idx, tool_name, arg_name,
                    "must be a string, not a list or dict",
                    type(val).__name__,
                    "string",
                ))
    return errors


# =============================================================================
# Filter Operator Validation (Guardrail 9)
# =============================================================================

_VALID_FILTER_OPERATORS = frozenset({
    "gte", "lte", "gt", "lt", "eq",
    "is not null", "is null",
})


def _check_filter_operators(step_idx: int, tool_name: str, args: dict) -> list[str]:
    """Guardrail 9: validate operator values inside filters/conditions/filters_a/filters_b."""
    errors = []
    filter_arg_names = ["filters", "conditions", "filters_a", "filters_b"]
    for arg_name in filter_arg_names:
        filters = args.get(arg_name)
        if not isinstance(filters, list):
            continue
        for i, filt in enumerate(filters):
            if not isinstance(filt, dict):
                continue
            op = filt.get("operator")
            if op is None:
                continue  # no operator = eq — that is valid
            if isinstance(op, str) and op.strip().lower() not in _VALID_FILTER_OPERATORS:
                errors.append(
                    f"Step {step_idx} ({tool_name}): filter[{i}] has invalid "
                    f"operator '{op}'. "
                    f"Valid operators: {sorted(_VALID_FILTER_OPERATORS)}."
                )
    return errors


def _check_ref_validity(
    step_idx: int,
    tool_name: str,
    arg_name: str,
    ref: str,
    step_tool_map: dict[int, str],
    current_idx: int,
) -> list[str]:
    """Guardrails 4 and 7: validate $step_N.key references."""
    errors = []
    ref_step_idx, ref_key = _parse_ref(ref)

    if ref_step_idx is None:
        errors.append(
            f"Step {step_idx} ({tool_name}): argument '{arg_name}' — "
            f"cannot parse step reference '{ref}'. Expected format: $step_N.key."
        )
        return errors

    # Guardrail 7: forward reference
    if ref_step_idx >= current_idx or ref_step_idx not in step_tool_map:
        errors.append(
            f"Step {step_idx} ({tool_name}): argument '{arg_name}' — "
            f"references step {ref_step_idx} which does not exist before step {current_idx}. "
            f"Got: $step_{ref_step_idx}. "
            f"Expected: a step index from {sorted(step_tool_map.keys())}."
        )
        return errors

    # Guardrail 4: key must be in that tool's declared output keys
    if ref_key is not None:
        ref_tool = step_tool_map[ref_step_idx]
        allowed_keys = TOOL_OUTPUT_KEYS.get(ref_tool, set())
        if allowed_keys and ref_key not in allowed_keys:
            errors.append(
                f"Step {step_idx} ({tool_name}): argument '{arg_name}' — "
                f"key '{ref_key}' is not a valid output of step {ref_step_idx} ({ref_tool}). "
                f"Got: '{ref_key}'. Expected: one of {sorted(allowed_keys)}."
            )
    return errors


def _check_data_shape(
    step_idx: int,
    tool_name: str,
    arg_name: str,
    ref: str,
    step_tool_map: dict[int, str],
) -> list[str]:
    """
    Guardrail 1: scalar args must not receive list-valued output keys.
    Guardrail 8: data= arg must receive a list-valued output key, and
                 forecast_linear.data must come from group_by_time_period.
    """
    errors = []
    ref_step_idx, ref_key = _parse_ref(ref)
    if ref_step_idx is None or ref_key is None:
        return errors
    if ref_step_idx not in step_tool_map:
        return errors

    ref_tool = step_tool_map[ref_step_idx]
    list_keys = LIST_OUTPUT_KEYS.get(ref_tool, set())
    scalar_keys = SCALAR_OUTPUT_KEYS.get(ref_tool, set())

    # Guardrail 1: per-tool shape check for `a` and `b`.
    # combine_grouped_values expects a and b as list-valued (group lists).
    # do_math and calculate_rate_of_change expect a and b as scalars.
    # threshold is always scalar regardless of tool.
    _SCALAR_A_B_TOOLS = {"do_math", "calculate_rate_of_change"}
    _LIST_A_B_TOOLS   = {"combine_grouped_values"}

    # An indexed subkey reference like $step_1.groups[0].value indexes a list element to yield a scalar.
    is_indexed_scalar = bool(re.search(r"\[.*?\]\.\w+$", ref))

    if arg_name in {"a", "b"}:
        if tool_name in _SCALAR_A_B_TOOLS and ref_key in list_keys and not is_indexed_scalar:
            errors.append(
                f"Step {step_idx} ({tool_name}): argument '{arg_name}' — "
                f"expects a scalar but references a list-valued output key '{ref_key}' "
                f"from step {ref_step_idx} ({ref_tool}). "
                f"Got: list key. Expected: a scalar key such as {sorted(scalar_keys)}."
            )
        elif tool_name in _LIST_A_B_TOOLS and ref_key in scalar_keys and ref_key not in list_keys:
            errors.append(
                f"Step {step_idx} ({tool_name}): argument '{arg_name}' — "
                f"expects a list but references a scalar output key '{ref_key}' "
                f"from step {ref_step_idx} ({ref_tool}). "
                f"Got: scalar key. Expected: a list-valued key such as {sorted(list_keys)}."
            )
        # If tool is not in either set, no shape constraint is enforced for a/b.

    if arg_name == "threshold" and ref_key in list_keys and not is_indexed_scalar:
        errors.append(
            f"Step {step_idx} ({tool_name}): argument 'threshold' — "
            f"expects a scalar but references a list-valued output key '{ref_key}' "
            f"from step {ref_step_idx} ({ref_tool}). "
            f"Got: list key. Expected: a scalar key such as {sorted(scalar_keys)}."
        )

        # Guardrail 8: data= must receive a list-valued output
    if arg_name == "data":
        if ref_key in scalar_keys and ref_key not in list_keys:
            errors.append(
                f"Step {step_idx} ({tool_name}): argument 'data' — "
                f"references scalar output key '{ref_key}' from step {ref_step_idx} ({ref_tool}). "
                f"Got: scalar key '{ref_key}'. "
                f"Expected: a list-valued key such as {sorted(list_keys) or '(tool has no list outputs)'}."
            )
        # forecast_linear.data must come from group_by_time_period AND use the "periods" key
        if tool_name == "forecast_linear":
            if ref_tool != "group_by_time_period":
                errors.append(
                    f"Step {step_idx} (forecast_linear): argument 'data' — "
                    f"must reference output from group_by_time_period. "
                    f"Got: step {ref_step_idx} ({ref_tool}). "
                    f"Expected: a group_by_time_period step."
                )
            elif ref_key != "periods":
                errors.append(
                    f"Step {step_idx} (forecast_linear): argument 'data' — "
                    f"key '{ref_key}' is not a valid output for forecast_linear.data "
                    f"from step {ref_step_idx} ({ref_tool}). "
                    f"Got: '{ref_key}'. Expected: one of ['periods']."
                )

    # Guardrail 5 (shape): match_values must be a list-valued output key
    if arg_name == "match_values":
        if ref_key in scalar_keys and ref_key not in list_keys:
            errors.append(
                f"Step {step_idx} ({tool_name}): argument 'match_values' — "
                f"references scalar output key '{ref_key}' from step {ref_step_idx} ({ref_tool}). "
                f"match_values must reference a list-valued key. "
                f"Got: scalar key '{ref_key}'. "
                f"Expected: a list-valued key such as {sorted(list_keys) or '(tool has no list outputs)'}."
            )
    return errors


# =============================================================================
# MAIN VALIDATION ENTRY POINT
# =============================================================================

def _validate_queue(
    queue: list,
    candidate_tools: set[str] | list[str] | None = None,
) -> None:
    """
    Pre-execution structural and semantic validation of the planned queue.

    Collects ALL errors before raising (does not stop at first error).
    Attaches the collected errors list to the raised ValueError as .errors.

    Guardrails:
      1. WRONG DATA SHAPE       — scalar arg receiving a list-valued ref
      2. INVALID ARG VALUE      — enum value not in valid set
      3. MISSING REQUIRED ARG   — required arg absent
      4. WRONG REFERENCE        — $step_N.key with invalid output key
      5. WRONG FIELD (lineage)  — field not present in upstream list schema
      6. WRONG ARG TYPE         — list/scalar/string type mismatch
      7. WRONG DEPENDENCY       — forward or non-existent step reference
      8. TOOL-DATA INCOMPAT     — scalar key as data= or wrong upstream tool
    """
    collected_errors: list[str] = []

    if not isinstance(queue, list) or len(queue) == 0:
        err = ValueError("Agent returned an empty or non-list queue.")
        err.errors = ["Agent returned an empty or non-list queue."]
        raise err

    # Duplicate step index check
    seen_steps: set = set()
    for i, step in enumerate(queue):
        if isinstance(step, dict):
            idx = step.get("step")
            if idx in seen_steps:
                collected_errors.append(
                    f"Duplicate step index {idx} at position {i}. Step indices must be unique."
                )
            elif idx is not None:
                seen_steps.add(idx)

    step_tool_map: dict[int, str] = {}

    for i, step in enumerate(queue):
        if not isinstance(step, dict):
            collected_errors.append(f"Queue step {i} is not a dict: {step!r}")
            continue

        if "step" not in step or "tool" not in step:
            collected_errors.append(
                f"Queue step {i} missing 'step' or 'tool' key: {step!r}"
            )
            continue

        current_idx = step["step"]
        current_tool = step["tool"]
        args = step.get("args", {})

        # Candidate tool check
        if candidate_tools is not None and current_tool not in candidate_tools:
            collected_errors.append(
                f"Step {current_idx} ({current_tool}): tool not in candidate_tools. "
                f"Got: '{current_tool}'. Expected: one of {sorted(candidate_tools)}."
            )

        # Guardrail 3: missing required args + unknown args
        collected_errors.extend(_check_required_args(current_idx, current_tool, args))
        collected_errors.extend(_check_unknown_args(current_idx, current_tool, args))

        # Guardrail 2: enum value validation
        collected_errors.extend(_check_enum_values(current_idx, current_tool, args))

        # Guardrail 6: argument type validation
        collected_errors.extend(_check_arg_types(current_idx, current_tool, args))

        # Guardrail 9: filter operator validation
        collected_errors.extend(_check_filter_operators(current_idx, current_tool, args))

        # Guardrails 1, 4, 7, 8: reference validation
        for arg_name, arg_val in args.items():
            for ref in _extract_refs(arg_val):
                # Guardrails 4 and 7
                ref_errors = _check_ref_validity(
                    current_idx, current_tool, arg_name, ref,
                    step_tool_map, current_idx,
                )
                collected_errors.extend(ref_errors)

                # Guardrails 1 and 8 (only when the ref itself is valid)
                if not ref_errors:
                    collected_errors.extend(
                        _check_data_shape(
                            current_idx, current_tool, arg_name, ref, step_tool_map
                        )
                    )

        # Fix 5: validate refs inside datasets list (intersect_record_sets, merge_and_score)
        if current_tool in ("intersect_record_sets", "merge_and_score"):
            datasets_val = args.get("datasets")
            if isinstance(datasets_val, list):
                for ds_item in datasets_val:
                    if isinstance(ds_item, str) and ds_item.startswith("$step_"):
                        ref_errors = _check_ref_validity(
                            current_idx, current_tool, "datasets[item]", ds_item,
                            step_tool_map, current_idx,
                        )
                        collected_errors.extend(ref_errors)
                        if not ref_errors:
                            collected_errors.extend(
                                _check_data_shape(
                                    current_idx, current_tool, "match_values",
                                    ds_item, step_tool_map,
                                )
                            )

        step_tool_map[current_idx] = current_tool

    # Last step must be final_answer_tool
    last_tool = queue[-1].get("tool") if isinstance(queue[-1], dict) else None
    if last_tool != "final_answer_tool":
        collected_errors.append(
            f"Last step must be 'final_answer_tool', got '{last_tool}'."
        )

    # Guardrail 5: field lineage validation
    try:
        validate_field_lineage(queue)
    except ValueError as exc:
        collected_errors.append(str(exc))

    if collected_errors:
        summary = f"Queue failed pre-execution validation ({len(collected_errors)} error(s)):\n"
        summary += "\n".join(f"  [{i+1}] {e}" for i, e in enumerate(collected_errors))
        err = ValueError(summary)
        err.errors = collected_errors  # type: ignore[attr-defined]
        raise err


# =============================================================================
# PUBLIC API
# =============================================================================

def run_execution(
    question: str,
    filter_fields: dict,
    modules: list[str],
    filtered_records: dict,
    thought_callback: callable = None,
    progress_callback: callable = None,
    response_format: str = "PLAIN_TEXT",
    user_specified: bool = False,
    execution_mode: str | None = None,
    execution_operations: list[str] | None = None,
    filter_values: dict | None = None,
    limit: int | None = None,
    candidate_tools: list[str] | None = None,
    enum_values: dict | None = None,
    **kwargs: Any,
) -> dict:
    """
    Main entry point for the execution layer.

    Phase 1 — Planning (LLM called once):
      Receives: question + schema (field names only — NO actual data rows).
      Returns: a complete queue of tool steps as JSON.

    Phase 2 — Execution (no LLM):
      Executes each step using tools directly.
      Tools read filtered_records from the Execution Context.
      No data goes back to the LLM.

    Returns:
        {
            "queue":        list of planned steps,
            "step_results": { "step_0": {tool output}, ... },
            "queue_total":  int,
            "tools_called": int,
            "error_count":  int,
            "status":       "COMPLETE" | "PARTIAL" | "FAILED",
            "latency": {
                "llm_time": float,
                "execution_time": float,
                "total_time": float,
            },
            "token_usage": {
                "input_tokens": int,
                "output_tokens": int,
                "thought_tokens": int,
                "total_tokens": int,
            },
        }
    """
    start_total = time.perf_counter()

    ea_input_tokens = 0
    ea_output_tokens = 0
    ea_thought_tokens = 0
    ea_total_tokens = 0

    # ── Phase 1: Plan the queue (LLM called once, streaming) ───────────────
    log_question(question, modules)

    candidate_tools_before = len(ALL_TOOLS)
    if candidate_tools is None:
        try:
            candidate_tools = route_tools(
                execution_mode=execution_mode,
                execution_operations=execution_operations,
                modules=modules,
            )
        except ValueError as exc:
            logger.error("[Execution Agent] Tool routing failed: %s", exc)
            latency = {
                "llm_time": 0.0,
                "execution_time": 0.0,
                "total_time": round(time.perf_counter() - start_total, 2),
            }
            log_completion(
                status="FAILED",
                tools_called=0,
                queue_total=1,
                error_count=1,
                final_value=None,
                latency=latency,
            )
            return {
                "queue": [{"step": 0, "tool": "final_answer_tool", "args": {}}],
                "step_results": {"step_0": {"_result_type": "error", "error": str(exc)}},
                "queue_total": 1,
                "tools_called": 0,
                "error_count": 1,
                "status": "FAILED",
                "latency": latency,
                "token_usage": {
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "thought_tokens": 0,
                    "total_tokens": 0,
                },
                "metrics": {
                    "candidate_tools_before": candidate_tools_before,
                    "candidate_tools_after": 0,
                    "prompt_tool_count": 0,
                    "execution_mode": execution_mode or "unknown",
                    "candidate_tools": [],
                    "selected_tools": [],
                    "selected_tools_count": 0,
                    "used_tools": [],
                    "used_tools_count": 0,
                },
            }
    candidate_tools_after = len(candidate_tools)

    logger.info(
        "[Execution Agent] routing   : mode=%s | ops=%s",
        execution_mode or "(none)",
        sorted(execution_operations or []) or "(none)",
    )
    logger.info(
        "[Execution Agent] tools     : %d/%d candidate tools selected → %s",
        candidate_tools_after,
        candidate_tools_before,
        candidate_tools,
    )

    schema_text = (
        json.dumps(filter_fields, indent=2)
        if filter_fields
        else "No column definitions provided."
    )

    client_name = kwargs.get("client_name") or ""
    enum_text = (
        get_client_enum_block(client_name, modules)
        if client_name
        else "No enum values specified."
    )

    human_message = (
        f"{build_date_context()}\n\n"
        f"Question: {question}\n\n"
        f"Available modules: {modules}\n\n"
        f"Candidate tools: {candidate_tools}\n\n"
        f"Column definitions per module:\n{schema_text}\n\n"
        f"Allowed enum values (use these EXACTLY as filter_value — "
        f"no paraphrasing):\n{enum_text}\n\n"
        f"Intended presentation format: {response_format}\n\n"
        f"Produce the execution queue as a JSON array using ONLY the candidate tools provided."
    )

    planner_prompt = build_planner_prompt(
        candidate_tools=candidate_tools,
        modules=modules,
        client_name=client_name,
    )

    include_thoughts = bool(thought_callback is not None)

    config = types.GenerateContentConfig(
        system_instruction=planner_prompt,
        response_mime_type="application/json",
        temperature=0,
        thinking_config=types.ThinkingConfig(
            thinking_budget=1024,
            include_thoughts=include_thoughts,
        ),
    )

    start_llm = time.perf_counter()

    thought, raw_json, usage = stream_with_thoughts(
        contents=[
            {
                "role": "user",
                "parts": [{"text": human_message}],
            }
        ],
        config=config,
        thought_cb=thought_callback,
    )

    llm_time = time.perf_counter() - start_llm

    ea_input_tokens += int(usage.get("input_tokens", 0) or 0)
    ea_output_tokens += int(usage.get("output_tokens", 0) or 0)
    ea_thought_tokens += int(usage.get("thought_tokens", 0) or 0)
    ea_total_tokens += int(usage.get("total_tokens", 0) or 0)

    logger.info(
        "[Execution Agent] tokens  : input=%d output=%d thought=%d total=%d",
        ea_input_tokens, ea_output_tokens, ea_thought_tokens, ea_total_tokens,
    )
    logger.info("[Execution Agent] latency : llm=%.2fs", llm_time)

    # ── Parse JSON — single retry on decode failure ────────────────────────
    _contents = [{"role": "user", "parts": [{"text": human_message}]}]
    _parse_error: json.JSONDecodeError | None = None

    for _attempt in range(1, 3):
        try:
            parsed = json.loads(_strip_markdown(raw_json))
            if _attempt > 1:
                logger.info(
                    "[Execution Agent] JSON parse succeeded on retry (attempt %d).", _attempt
                )
            break
        except json.JSONDecodeError as exc:
            _parse_error = exc
            logger.warning(
                "[Execution Agent] JSON decode failed (attempt %d/2): %s  Raw snippet: %.200s",
                _attempt, exc, raw_json,
            )
            if _attempt < 2:
                logger.info("[Execution Agent] Retrying LLM call with same prompt...")
                _, raw_json, retry_usage = stream_with_thoughts(
                    contents=_contents,
                    config=config,
                    thought_cb=None,
                )
                ea_input_tokens += int(retry_usage.get("input_tokens", 0) or 0)
                ea_output_tokens += int(retry_usage.get("output_tokens", 0) or 0)
                ea_thought_tokens += int(retry_usage.get("thought_tokens", 0) or 0)
                ea_total_tokens += int(retry_usage.get("total_tokens", 0) or 0)
    else:
        logger.error(
            "[Execution Agent] JSON decode failed after 2 attempts. Last raw: %.400s", raw_json
        )
        raise ValueError(
            "Execution Agent returned invalid JSON after 2 attempts. "
            f"Last error: {_parse_error}"
        ) from _parse_error

    # ── Coerce: model sometimes wraps the array in a dict ────────────────
    if isinstance(parsed, dict):
        for wrap_key in ("queue", "steps", "plan", "execution_plan", "tool_calls", "tools"):
            if wrap_key in parsed and isinstance(parsed[wrap_key], list):
                logger.info("[Execution Agent] unwrapped queue from key '%s'", wrap_key)
                parsed = parsed[wrap_key]
                break
        else:
            for v in parsed.values():
                if isinstance(v, list):
                    parsed = v
                    break

    if not isinstance(parsed, list):
        raise ValueError(
            f"Execution Agent queue is not a list. Got: {type(parsed).__name__}"
        )

    # ── Coerce step args ───────────────────────────────────────────────────
    _CONDITIONS_TOOLS = {"count_records"}

    for step in parsed:
        if isinstance(step, dict):
            args = step.get("args") or {}
            tool_name = step.get("tool", "")

            if "conditions" in args and "filters" not in args and tool_name not in _CONDITIONS_TOOLS:
                args["filters"] = args.pop("conditions")
            elif "filters" in args and "conditions" not in args and tool_name in _CONDITIONS_TOOLS:
                args["conditions"] = list(args["filters"])

            for k, v in list(args.items()):
                if v is None:
                    if k == "group_fields":
                        pass  # leave as None — required check catches it if it's required
                    elif k in ("filters", "conditions", "percentiles", "fields", "datasets"):
                        args[k] = []  # list-type args default to empty list
                    # else: leave as None — _check_required_args checks `args[req] is None`
                    # and will correctly flag it as missing. Do NOT coerce to "" because
                    # "" passes the presence check but crashes the tool at runtime.
                elif isinstance(v, (dict, list)):
                    pass
                elif not isinstance(v, str):
                    args[k] = str(v)  # coerce numeric/bool literals to string

            step["args"] = args

    queue = parsed

    # ── Auto-repair: final_answer_tool flat-args ──────────────────────────
    for step in queue:
        if isinstance(step, dict) and step.get("tool") == "final_answer_tool":
            args = step.get("args", {})
            if "result_ref" not in args and args:
                step["args"] = {"result_ref": dict(args)}
                logger.info(
                    "[Execution Agent] Auto-repaired final_answer_tool: "
                    "wrapped flat args %s into result_ref dict.",
                    list(dict(args).keys()),
                )

    logger.info(
        "[Execution Agent] RAW QUEUE (full JSON, pre-validation):\n%s",
        json.dumps(queue, indent=2, default=str),
    )

    start_exec = time.perf_counter()

    # ── Validate and optionally recover ───────────────────────────────────
    try:
        _validate_queue(queue, candidate_tools=candidate_tools)
        log_queue(queue)
        result = run_queue(queue, filtered_records, progress_callback)

    except ValueError as validation_exc:
        logger.error(
            "[Execution Agent] Plan failed pre-execution validation: %s", validation_exc
        )

        # _validate_queue raises a plain ValueError — no .errors attribute.
        # Multiple violations are joined by "\n\n---\n\n" (lineage validator) or
        # bundled as "[1] ... [2] ... [N]" (queue-level validator).
        # Split them back into individual strings so the classifier handles each separately.
        import re as _re
        raw_error_str = str(validation_exc)

        if "\n\n---\n\n" in raw_error_str:
            # lineage validator separator
            validation_errors = [e.strip() for e in raw_error_str.split("\n\n---\n\n") if e.strip()]
        elif _re.search(r'\[\d+\]', raw_error_str):
            # _validate_queue bundles errors as [1] ... [2] ... [N]
            # Split on the [N] markers to get individual error strings
            parts = _re.split(r'\n\s*\[(\d+)\]\s*', raw_error_str)
            # parts[0] is the header "Queue failed pre-execution validation..."
            # then parts alternate: index_str, error_text, index_str, error_text, ...
            individual: list[str] = []
            i = 1
            while i < len(parts) - 1:
                error_text = parts[i + 1].strip()
                if error_text:
                    individual.append(error_text)
                i += 2
            validation_errors = individual if individual else [raw_error_str]
        else:
            validation_errors = [raw_error_str]


        repaired_queue = _attempt_recovery(
            question=question,
            queue=queue,
            validation_errors=validation_errors,
            filter_fields=filter_fields,
            modules=modules,
            candidate_tools=candidate_tools,
        )

        if repaired_queue is not None:
            logger.info("[Execution Agent] Recovery succeeded — running repaired queue.")
            log_queue(repaired_queue)
            result = run_queue(repaired_queue, filtered_records, progress_callback)
            queue = repaired_queue
        else:
            logger.info("[Execution Agent] Recovery failed or not possible — returning FAILED result.")
            if queue and isinstance(queue, list) and isinstance(queue[-1], dict) and "step" in queue[-1]:
                safe_queue = queue
            else:
                safe_queue = [{"step": 0, "tool": "final_answer_tool", "args": {}}]
            step_key = f"step_{safe_queue[-1]['step']}"
            result = {
                "queue":        safe_queue,
                "step_results": {step_key: {"_result_type": "error", "error": str(validation_exc)}},
                "queue_total":  len(safe_queue),
                "tools_called": 0,
                "error_count":  1,
                "status":       "FAILED",
            }
            queue = safe_queue

    execution_time = time.perf_counter() - start_exec
    total_time = time.perf_counter() - start_total

    result["latency"] = {
        "llm_time":       round(llm_time, 2),
        "execution_time": round(execution_time, 2),
        "total_time":     round(total_time, 2),
    }

    step_results = result.get("step_results", {})
    last_key = f"step_{queue[-1]['step']}"
    last_output = step_results.get(last_key, {})
    final_value = last_output.get("final_value", last_output)

    log_completion(
        status=result["status"],
        tools_called=result["tools_called"],
        queue_total=result["queue_total"],
        error_count=result.get("error_count", 0),
        final_value=final_value,
        latency=result["latency"],
    )

    result["token_usage"] = {
        "input_tokens":  ea_input_tokens,
        "output_tokens": ea_output_tokens,
        "thought_tokens": ea_thought_tokens,
        "total_tokens":  ea_total_tokens,
    }

    used_tools = list(dict.fromkeys(
        [step["tool"] for step in queue if isinstance(step, dict) and "tool" in step]
    ))
    result["metrics"] = {
        "candidate_tools_before": candidate_tools_before,
        "candidate_tools_after":  candidate_tools_after,
        "prompt_tool_count":      len(candidate_tools),
        "execution_mode":         execution_mode or "unknown",
        "candidate_tools":        candidate_tools,
        "selected_tools":         candidate_tools,
        "selected_tools_count":   len(candidate_tools),
        "used_tools":             used_tools,
        "used_tools_count":       len(used_tools),
    }

    return result


def _attempt_recovery(
    question: str,
    queue: list,
    validation_errors: list[str],
    filter_fields: dict,
    modules: list[str],
    candidate_tools: list[str],
) -> list | None:
    """
    Delegate to the recovery system.

    Returns the repaired queue on success, or None if recovery is not possible
    or failed at any step.
    """
    try:
        from app.api.advance_dynamic.execution_agent.recovery.agent import attempt_recovery
        return attempt_recovery(
            question=question,
            queue=queue,
            validation_errors=validation_errors,
            filter_fields=filter_fields,
            modules=modules,
            candidate_tools=candidate_tools,
        )
    except ImportError:
        logger.debug("[Execution Agent] Recovery module not available — skipping recovery.")
        return None
    except Exception as exc:
        logger.warning("[Execution Agent] Recovery raised unexpected error: %s", exc)
        return None