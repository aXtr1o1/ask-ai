"""
recovery/context.py — Build the minimal repair context for the recovery LLM.

Single function: build_repair_context(question, queue, classified_errors, filter_fields)

Contains only schema, structure, tool contracts, and error classifications.
Never includes actual data rows.

When every error in the batch is UNKNOWN_VALIDATION_ERROR (classifier.py matched
no known pattern), the context is reduced: schema_fields and step_output_schemas
are omitted, and tool_contracts is scoped to only the broken step's own tool,
not its upstream steps too. The guidance for this error type (prompt_helpers.py)
already tells the LLM to reason from details.raw_message alone, so the larger
context is dead weight for this case — and nothing here affects how a repair is
validated afterward, since attempt_recovery() re-runs the real _validate_queue()
on whatever the LLM produces regardless of what context it was given. Reducing
this only makes "I'm not sure, cannot_recover" (P6) more likely, never an
incorrect repair slipping through. A mixed batch (some errors classified,
some not) always gets the full context, since the classified errors still
need it.
"""
from __future__ import annotations

from app.api.advance_dynamic.execution_agent.prompt.tool_meta import (
    REQUIRED_ARGS,
    OPTIONAL_ARGS,
    VALID_ENUM_VALUES,
    TOOL_OUTPUT_KEYS,
    LIST_OUTPUT_KEYS,
    SCALAR_OUTPUT_KEYS,
    LIST_TYPE_ARGS,
    SCALAR_TYPE_ARGS,
    STRING_TYPE_ARGS,
)


def _build_tool_contract(tool_name: str) -> dict:
    """Build the contract dict for a single tool."""
    list_keys   = LIST_OUTPUT_KEYS.get(tool_name, set())
    scalar_keys = SCALAR_OUTPUT_KEYS.get(tool_name, set())
    all_keys    = TOOL_OUTPUT_KEYS.get(tool_name, set())

    return {
        "required_args":      REQUIRED_ARGS.get(tool_name, []),
        "optional_args":      OPTIONAL_ARGS.get(tool_name, []),
        "valid_enum_values":  VALID_ENUM_VALUES.get(tool_name, {}),
        "output_keys":        sorted(all_keys),
        "list_output_keys":   sorted(list_keys),
        "scalar_output_keys": sorted(scalar_keys - list_keys),
        "accepts_data":       "data" in OPTIONAL_ARGS.get(tool_name, [])
                              or "data" in REQUIRED_ARGS.get(tool_name, []),
    }


def build_repair_context(
    question: str,
    queue: list,
    classified_errors: list[dict],
    filter_fields: dict,
    modules: list[str] | None = None,
    candidate_tools: list[str] | None = None,
) -> dict:
    """
    Build the minimal context dict the recovery LLM needs to write a repair function.

    Never includes actual data rows. Only schema, structure, contracts, and errors.

    Tool contracts are scoped to:
      1. The steps that have errors (from classified_errors).
      2. Their direct upstream steps (steps they reference via $step_N) —
         skipped when every error is UNKNOWN_VALIDATION_ERROR (see module
         docstring); that case reasons from details.raw_message alone.
    This keeps the context small and focused — the LLM only sees what it needs.
    """
    reduced = bool(classified_errors) and all(
        err.get("error_type") == "UNKNOWN_VALIDATION_ERROR" for err in classified_errors
    )

    # Identify which step indices have errors
    error_step_indices: set[int] = {
        err["step"] for err in classified_errors if isinstance(err.get("step"), int)
    }

    # Build a map of step_idx → tool for all steps in the queue
    step_tool_map: dict[int, str] = {
        step["step"]: step["tool"]
        for step in queue
        if isinstance(step, dict) and "step" in step and "tool" in step
    }

    relevant_tools: set[str] = {
        tool for idx, tool in step_tool_map.items() if idx in error_step_indices
    }

    if not reduced:
        # Find upstream steps referenced by error steps
        upstream_step_indices: set[int] = set()
        for step in queue:
            if not isinstance(step, dict):
                continue
            if step.get("step") not in error_step_indices:
                continue
            # Scan all arg values for $step_N references
            import re
            for arg_val in step.get("args", {}).values():
                for ref in re.findall(r'\$step_(\d+)', str(arg_val)):
                    upstream_step_indices.add(int(ref))

        relevant_tools |= {
            tool for idx, tool in step_tool_map.items()
            if idx in upstream_step_indices
        }

    tool_contracts = {
        tool: _build_tool_contract(tool)
        for tool in relevant_tools
        if tool in REQUIRED_ARGS
    }

    context = {
        "user_question":   question,
        "original_queue":  queue,
        "errors":          classified_errors,
        "tool_contracts":  tool_contracts,
        "modules":         modules or [],
        "candidate_tools": candidate_tools or [],
    }

    if reduced:
        return context

    # step_output_schemas: for each prior step, what output keys does it expose?
    # Lets recovery reason about what references are valid without scanning contracts.
    step_output_schemas: dict[int, dict] = {
        idx: {
            "tool": tool,
            "output_keys":        sorted(TOOL_OUTPUT_KEYS.get(tool, set())),
            "list_output_keys":   sorted(LIST_OUTPUT_KEYS.get(tool, set())),
            "scalar_output_keys": sorted(
                SCALAR_OUTPUT_KEYS.get(tool, set()) - LIST_OUTPUT_KEYS.get(tool, set())
            ),
        }
        for idx, tool in step_tool_map.items()
    }

    context["step_output_schemas"] = step_output_schemas
    context["schema_fields"] = filter_fields
    context["arg_type_rules"] = {
        "must_be_list":   sorted(LIST_TYPE_ARGS),
        "must_be_scalar": sorted(SCALAR_TYPE_ARGS),
        "must_be_string": sorted(STRING_TYPE_ARGS),
    }
    return context
