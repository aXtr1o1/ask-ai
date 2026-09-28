"""
recovery/context.py — Build the minimal repair context for the recovery LLM.

Single function: build_repair_context(question, queue, classified_errors, filter_fields)

Contains only schema, structure, tool contracts, and error classifications.
Never includes actual data rows.
"""
from __future__ import annotations

from app.api.advance.execution_agent.prompt.tool_meta import (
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


# Safe tool substitutions: when a tool must be swapped, only these are allowed
SAFE_SUBSTITUTIONS: list[dict] = [
    {
        "from_tool": "group_by_and_count",
        "to_tool":   "group_by_and_aggregate",
        "add_args":  {"agg_field": "<numeric_field>", "operation": "COUNT"},
        "reason":    "group_by_and_aggregate with COUNT is equivalent to group_by_and_count",
    },
]


def _build_tool_contract(tool_name: str) -> dict:
    """Build the contract dict for a single tool."""
    list_keys   = LIST_OUTPUT_KEYS.get(tool_name, set())
    scalar_keys = SCALAR_OUTPUT_KEYS.get(tool_name, set())
    all_keys    = TOOL_OUTPUT_KEYS.get(tool_name, set())

    return {
        "required_args":     REQUIRED_ARGS.get(tool_name, []),
        "optional_args":     OPTIONAL_ARGS.get(tool_name, []),
        "valid_enum_values": VALID_ENUM_VALUES.get(tool_name, {}),
        "output_keys":       sorted(all_keys),
        "list_output_keys":  sorted(list_keys),
        "scalar_output_keys": sorted(scalar_keys - list_keys),
        "accepts_data":      "data" in OPTIONAL_ARGS.get(tool_name, [])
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
    Tool contracts are included ONLY for tools that appear in the failed queue.
    """
    tools_in_queue = {
        step["tool"]
        for step in queue
        if isinstance(step, dict) and "tool" in step
    }

    tool_contracts = {
        tool: _build_tool_contract(tool)
        for tool in tools_in_queue
        if tool in REQUIRED_ARGS
    }

    return {
        "user_question":     question,
        "original_queue":    queue,
        "errors":            classified_errors,
        "tool_contracts":    tool_contracts,
        "schema_fields":     filter_fields,
        "safe_substitutions": SAFE_SUBSTITUTIONS,
        "modules":           modules or [],
        "candidate_tools":   candidate_tools or [],
        "arg_type_rules": {
            "must_be_list":   sorted(LIST_TYPE_ARGS),
            "must_be_scalar": sorted(SCALAR_TYPE_ARGS),
            "must_be_string": sorted(STRING_TYPE_ARGS),
        },
    }
