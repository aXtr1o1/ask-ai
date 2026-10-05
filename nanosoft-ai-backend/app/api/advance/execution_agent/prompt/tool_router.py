"""
FM Analytics Execution Agent — Tool Router

Translates Understanding Agent output into a candidate tool list for the Execution Planner.

Inputs  : execution_mode, execution_operations, modules
Output  : ordered list of candidate tool names

The Execution Planner decides which tools to use, in what order, with what arguments.
This router only limits the available choices — it does not plan the execution chain.
"""

from __future__ import annotations

import logging
from typing import Iterable, Optional

logger = logging.getLogger("advance.execution.tool_router")


# Each tool maps to one or more specific capabilities.
TOOL_CAPABILITIES: dict[str, set[str]] = {
    "count_records":                    {"count"},
    "get_record_fields":                {"retrieve"},
    "sum_values":                       {"sum"},
    "get_average":                      {"average"},
    "group_by_and_count":               {"group_count"},
    "group_by_and_aggregate":           {"group_aggregate"},
    "join_and_aggregate":               {"cross_module_join"},
    "filter_by_prior_results":          {"cross_module_filter"},
    "intersect_record_sets":            {"cross_module_intersect"},
    "join_and_filter_by_date_diff":     {"cross_module_date_join"},
    "do_math":                          {"arithmetic"},
    "combine_grouped_values":           {"group_math"},
    "sort_and_limit":                   {"sort", "rank"},
    "group_by_time_period":             {"time_series"},
    "forecast_linear":                  {"forecast"},
    "calculate_rate_of_change":         {"rate_of_change"},
    "calculate_age_from_now":           {"aging"},
    "add_duration_to_date":             {"duration"},
    "calculate_date_difference_stats":  {"date_diff_stats"},
    "compare_date_fields":              {"date_compare"},
    "calculate_mtbf":                   {"mtbf"},
    "flag_by_threshold":                {"threshold"},
    "calculate_percentile":             {"percentile"},
    "merge_and_score":                  {"scoring"},
    "final_answer_tool":                {"final_answer"},
}

ALL_TOOLS: list[str] = list(TOOL_CAPABILITIES.keys())

# Cross-module tools need at least two modules to function.
CROSS_MODULE_TOOLS: set[str] = {
    "join_and_aggregate",
    "join_and_filter_by_date_diff",
    "filter_by_prior_results",
    "intersect_record_sets",
}

# Maps Understanding Agent execution_operations to tool capabilities.
OPERATIONS_TO_CAPABILITIES: dict[str, set[str]] = {
    # Retrieval & Counting
    "count":            {"count"},
    "retrieve":         {"retrieve"},
    "filter":           {"retrieve"},

    # Aggregation & Grouping
    "sum":              {"sum"},
    "average":          {"average"},
    "aggregate":        {"sum", "group_aggregate", "group_math"},
    "group":            {"group_count", "group_aggregate", "group_math"},

    # Arithmetic
    "calculate":        {"arithmetic"},
    "percentage":       {"arithmetic", "group_math"},
    "do_math":          {"arithmetic"},

    # Sorting / Ranking
    "sort":             {"sort"},
    "rank":             {"rank"},

    # Cross-Module
    "join":             {"cross_module_join"},
    "cross_module":     {"cross_module_join", "cross_module_filter", "cross_module_intersect", "cross_module_date_join"},

    # Time & Trend
    "time_series":      {"time_series"},
    "trend":            {"time_series", "rate_of_change"},
    "forecast":         {"forecast"},
    "rate_of_change":   {"rate_of_change"},

    # Aging & Dates
    "aging":            {"aging"},
    "duration":         {"duration"},
    "date_diff":        {"date_compare", "date_diff_stats"},
    "compare":          {"date_compare", "threshold", "group_math"},

    # Specialised Intelligence
    "reliability":      {"mtbf"},
    "threshold":        {"threshold", "percentile", "average"},
    "percentile":       {"percentile"},
    "distribution":     {"percentile"},
    "scoring":          {"scoring"},
}

MODE_OPERATION_FALLBACK: dict[str, list[str]] = {
    "retrieval":    ["retrieve", "filter"],
    "aggregation":  ["aggregate", "group"],
    "comparison":   ["compare"],
    "time_series":  ["time_series", "group"],
    "cross_module": ["join", "cross_module"],
    "reliability":  ["reliability"],
    "threshold":    ["threshold"],
    "distribution": ["percentile"],
    "scoring":      ["scoring"],
    "ranking":      ["rank", "sort"],
    "aging":        ["aging"],
    "forecast":     ["forecast"],
}

STRUCTURAL_PRODUCERS: dict[str, str] = {
    "forecast_linear":          "group_by_time_period",
    "calculate_rate_of_change": "group_by_time_period",
}

# Declarative Companion Dependencies
# When a trigger tool is included, its required companion tools are automatically pulled.
TOOL_COMPANIONS: dict[str, set[str]] = {
    "group_by_and_count":       {"combine_grouped_values", "sort_and_limit"},
    "group_by_and_aggregate":   {"combine_grouped_values", "sort_and_limit"},
    "join_and_aggregate":       {"combine_grouped_values", "sort_and_limit"},
    "flag_by_threshold":        {"filter_by_prior_results", "sort_and_limit", "get_record_fields"},
    "calculate_percentile":     {"filter_by_prior_results", "sort_and_limit", "get_record_fields"},
    "calculate_age_from_now":   {"flag_by_threshold", "filter_by_prior_results", "sort_and_limit", "get_record_fields"},
    "filter_by_prior_results":  {"get_record_fields"},
}

# Declarative Intent Pattern Expansion Rules
# Maps operation signals and candidate tool combinations to required tools.
INTENT_RULES: list[dict] = [
    {
        "ops_any": {"threshold"},
        "add_tools": {"flag_by_threshold"},
    },
    {
        "ops_any": {"date_diff", "duration", "aging"},
        "add_tools": {"calculate_date_difference_stats"},
    },
    {
        "ops_any": {"calculate"},
        "candidate_any": {"group_by_and_aggregate", "group_by_and_count"},
        "add_tools": {"calculate_date_difference_stats"},
    },
    {
        "ops_any": {"compare", "threshold", "percentile", "distribution"},
        "candidate_any": {"group_by_and_aggregate", "group_by_and_count"},
        "add_tools": {"calculate_percentile", "flag_by_threshold"},
    },
    {
        "ops_any": {"date_diff"},
        "multi_module_only": True,
        "add_tools": {"join_and_filter_by_date_diff"},
    },
    {
        "ops_any": {"scoring"},
        "add_tools": {"merge_and_score", "group_by_and_aggregate", "sort_and_limit"},
    },
    {
        "ops_any": {"percentage"},
        "add_tools": {"combine_grouped_values", "group_by_and_aggregate", "sort_and_limit"},
    },
]

# Declarative Pruning Rules
# Removes redundant tools when higher-level tools are available.
PRUNING_RULES: list[dict] = [
    {
        "candidate_all": {"calculate_percentile"},
        "candidate_any": {"group_by_and_aggregate", "group_by_and_count"},
        "discard": "get_average",
    },
]

_CROSS_MODULE_CAPABILITIES: set[str] = {
    cap for tool in CROSS_MODULE_TOOLS for cap in TOOL_CAPABILITIES[tool]
}
_GENERAL_FALLBACK_CAPABILITIES: set[str] = (
    set().union(*OPERATIONS_TO_CAPABILITIES.values()) - _CROSS_MODULE_CAPABILITIES
)


def _resolve_capabilities(norm_mode: Optional[str], ops_set: set[str]) -> set[str]:
    """Translate execution_operations into tool capabilities. Falls back to mode if ops absent."""
    if ops_set:
        caps: set[str] = set()
        for op in ops_set:
            op_caps = OPERATIONS_TO_CAPABILITIES.get(op)
            if op_caps:
                caps.update(op_caps)
            else:
                logger.warning("[Tool Router] Unrecognised operation '%s' — no capability mapping.", op)
        return caps

    if norm_mode and norm_mode in MODE_OPERATION_FALLBACK:
        logger.info("[Tool Router] No execution_operations — falling back to mode '%s'.", norm_mode)
        caps: set[str] = set()
        for op in MODE_OPERATION_FALLBACK[norm_mode]:
            caps.update(OPERATIONS_TO_CAPABILITIES.get(op, set()))
        return caps

    logger.warning(
        "[Tool Router] Both execution_operations and execution_mode are absent or unrecognised "
        "(mode='%s'). Using general fallback candidate set.", norm_mode,
    )
    return set(_GENERAL_FALLBACK_CAPABILITIES)


def _match_tools(required_caps: set[str]) -> set[str]:
    """Select tools whose capabilities intersect the required capability set."""
    return {
        tool
        for tool, caps in TOOL_CAPABILITIES.items()
        if tool != "final_answer_tool" and caps & required_caps
    }


def _add_structural_producers(candidate_tools: set[str]) -> set[str]:
    """Add producer tools that consumer tools structurally depend on."""
    additions: set[str] = set()
    for consumer, producer in STRUCTURAL_PRODUCERS.items():
        if consumer in candidate_tools:
            additions.add(producer)
    return candidate_tools | additions


def _apply_constraints(candidate_tools: set[str], norm_modules: list[str]) -> set[str]:
    """Remove cross-module tools when the query targets only one module."""
    result = set(candidate_tools)
    if len(norm_modules) <= 1:
        result -= CROSS_MODULE_TOOLS
    return result


def _expand_intent_and_companions(
    candidate_tools: set[str],
    ops_set: set[str],
    norm_modules: list[str],
) -> set[str]:
    """Apply declarative intent expansion rules and companion dependencies."""
    tools = set(candidate_tools)
    is_multi_module = len(norm_modules) > 1

    # 1. Intent Rules
    for rule in INTENT_RULES:
        ops_match = not rule.get("ops_any") or bool(rule["ops_any"] & ops_set)
        cand_match = not rule.get("candidate_any") or bool(rule["candidate_any"] & tools)
        module_match = not rule.get("multi_module_only") or is_multi_module

        if ops_match and cand_match and module_match:
            tools.update(rule["add_tools"])

    # 2. Companion Rules (repeat until fixpoint)
    changed = True
    while changed:
        prev_len = len(tools)
        for trigger, companions in TOOL_COMPANIONS.items():
            if trigger in tools:
                tools.update(companions)
        changed = len(tools) > prev_len

    return tools


def _apply_pruning(candidate_tools: set[str]) -> set[str]:
    """Apply declarative pruning rules to remove redundant candidate tools."""
    tools = set(candidate_tools)
    for rule in PRUNING_RULES:
        all_ok = not rule.get("candidate_all") or rule["candidate_all"].issubset(tools)
        any_ok = not rule.get("candidate_any") or bool(rule["candidate_any"] & tools)
        if all_ok and any_ok:
            tools.discard(rule["discard"])
    return tools


def route_tools(
    execution_mode: Optional[str] = None,
    execution_operations: Optional[Iterable[str]] = None,
    modules: Optional[list[str]] = None,
) -> list[str]:
    """
    Return candidate tools for the Execution Planner.

    The planner decides which of these to use, in what order, with what arguments.
    Candidate tools != selected tools != used/executed tools.
    """
    norm_modules = [m.lower().strip() for m in (modules or []) if m]
    norm_mode = execution_mode.lower().strip() if execution_mode else None
    ops_set = {op.lower().strip() for op in (execution_operations or []) if op}

    required_caps = _resolve_capabilities(norm_mode, ops_set)
    candidate_tools = _match_tools(required_caps)
    candidate_tools = _add_structural_producers(candidate_tools)
    candidate_tools = _expand_intent_and_companions(candidate_tools, ops_set, norm_modules)
    candidate_tools = _apply_constraints(candidate_tools, norm_modules)
    candidate_tools = _apply_pruning(candidate_tools)

    if not candidate_tools:
        logger.warning(
            "[Tool Router] Capability resolution returned no matching tools for mode='%s' ops=%s. "
            "Using general fallback. Review Understanding Agent output.",
            norm_mode, sorted(ops_set),
        )
        candidate_tools = _match_tools(_GENERAL_FALLBACK_CAPABILITIES)
        candidate_tools = _apply_constraints(candidate_tools, norm_modules)

    candidate_tools.add("final_answer_tool")

    ordered_tools = [t for t in ALL_TOOLS if t in candidate_tools]
    logger.info(
        "[Tool Router] mode='%s' ops=%s modules=%s → %d tools selected",
        norm_mode, sorted(ops_set), norm_modules, len(ordered_tools),
    )
    logger.info(
        "[Tool Router] candidate tools: %s",
        ordered_tools,
    )
    return ordered_tools


def get_candidate_capabilities(
    execution_mode: Optional[str] = None,
    execution_operations: Optional[Iterable[str]] = None,
) -> set[str]:
    """Return the resolved capability set for a given mode and operations. Useful for testing."""
    norm_mode = execution_mode.lower().strip() if execution_mode else None
    ops_set = {op.lower().strip() for op in (execution_operations or []) if op}
    return _resolve_capabilities(norm_mode, ops_set)
