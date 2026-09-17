"""
FM Analytics Execution Agent — Deterministic Tool Router

Pure deterministic Python router that maps two-dimensional execution intent:
  - execution_mode        (WHY / broad analytical class)
  - execution_operations  (WHAT must happen)
along with module list, schema, and data context to the minimal safe candidate tool set.

Zero LLM calls are made here.
The Execution Planner LLM remains solely responsible for constructing the final execution queue.
"""

from __future__ import annotations

import logging
from typing import Any, Iterable, Optional

from app.api.advance.analysis.metadata import MODULE_SCHEMAS

logger = logging.getLogger("advance.execution.tool_router")


# =============================================================================
# 1. TOOL CAPABILITY REGISTRY (Total 25 tools)
# Centralized mapping of concrete tools to the semantic capabilities they fulfill.
# =============================================================================
TOOL_CAPABILITIES: dict[str, set[str]] = {
    # Basic Tools
    "count_records": {"count", "filter"},
    "sum_values": {"aggregate", "calculate"},
    "get_average": {"aggregate", "calculate"},
    "group_by_and_count": {"group"},
    "group_by_and_aggregate": {"group", "aggregate"},
    "join_and_aggregate": {"join", "cross_module", "aggregate"},
    "get_record_fields": {"retrieve", "filter"},
    "filter_by_prior_results": {"filter", "join", "cross_module"},
    "intersect_record_sets": {"filter", "join", "cross_module"},
    "do_math": {"calculate", "percentage", "do_math"},
    "combine_grouped_values": {"calculate", "percentage", "compare"},
    "sort_and_limit": {"sort", "rank"},
    "final_answer_tool": {"final_answer"},

    # Intelligence Tools
    "calculate_age_from_now": {"aging", "calculate"},
    "group_by_time_period": {"time_series", "trend"},
    "calculate_mtbf": {"reliability"},
    "flag_by_threshold": {"threshold"},
    "calculate_rate_of_change": {"trend", "percentage"},
    "calculate_percentile": {"distribution", "percentile"},
    "forecast_linear": {"forecast"},
    "compare_date_fields": {"compare"},
    "merge_and_score": {"scoring", "rank"},
    "add_duration_to_date": {"aging", "calculate"},
    "join_and_filter_by_date_diff": {"join", "cross_module", "compare", "time_series"},
    "calculate_date_difference_stats": {"calculate", "aging", "compare"},
}

# Consumer tools that require producer tools to have generated data
CONSUMER_PRODUCERS: dict[str, set[str]] = {
    "sort_and_limit":           {"group_by_and_count", "group_by_and_aggregate", "group_by_time_period"},
    "flag_by_threshold":        {"group_by_and_count", "group_by_and_aggregate"},
    "forecast_linear":          {"group_by_time_period"},
    "combine_grouped_values":   {"group_by_and_count", "group_by_and_aggregate"},
    "merge_and_score":          {"group_by_and_count", "group_by_and_aggregate", "group_by_time_period"},
    "calculate_rate_of_change": {"group_by_time_period", "count_records", "sum_values"},
}

ALL_TOOLS: list[str] = list(TOOL_CAPABILITIES.keys())

# Tool groupings for hard constraints
CROSS_MODULE_TOOLS: set[str] = {
    "join_and_aggregate",
    "join_and_filter_by_date_diff",
    "filter_by_prior_results",
    "intersect_record_sets",
}

DATE_DEPENDENT_TOOLS: set[str] = {
    "calculate_age_from_now",
    "group_by_time_period",
    "calculate_mtbf",
    "forecast_linear",
    "compare_date_fields",
    "add_duration_to_date",
    "join_and_filter_by_date_diff",
    "calculate_date_difference_stats",
}

NUMERIC_DEPENDENT_TOOLS: set[str] = {
    "sum_values",
    "get_average",
    "calculate_percentile",
}

# Fallback capabilities derived from execution_mode when operations are missing
MODE_FALLBACK_CAPABILITIES: dict[str, set[str]] = {
    "retrieval": {"retrieve", "filter"},
    "aggregation": {"aggregate", "count", "group", "calculate"},
    "comparison": {"compare", "calculate"},
    "time_series": {"time_series", "trend", "count", "group"},
    "cross_module": {"join", "cross_module", "aggregate", "filter"},
    "reliability": {"reliability", "calculate"},
    "threshold": {"threshold", "filter"},
    "distribution": {"distribution", "percentile", "group"},
    "scoring": {"scoring", "rank"},
    "ranking": {"rank", "sort", "count"},
    "aging": {"aging", "calculate"},
    "mixed": {
        "retrieve", "count", "aggregate", "group",
        "compare", "calculate", "percentage", "trend",
    },
}

MODE_OPERATIONS_MAP = MODE_FALLBACK_CAPABILITIES


# =============================================================================
# 2. CAPABILITY DETECTION (Schema & Data Inspection)
# Follows strict precedence:
#   explicit schema metadata -> module schemas -> actual sampled data -> field heuristics
# Safety rule: Never remove a tool solely because heuristic failed; fail open
# if schema is missing or uninformative.
# =============================================================================

_DATE_PATTERNS = (
    "date", "time", "_at", "timestamp", "due", "schedule",
    "period", "year", "month", "day", "dob", "expiry", "expiration"
)

_NUMERIC_PATTERNS = (
    "cost", "price", "amount", "sum", "total", "count", "val", "rate",
    "pct", "percent", "score", "weight", "qty", "quantity", "reading",
    "temp", "temperature", "hours", "duration", "age", "days", "capacity",
    "budget", "balance", "diff", "target", "actual",
)


def _extract_all_fields_and_meta(
    modules: list[str],
    schema: Optional[dict[str, Any]],
) -> list[tuple[str, Any]]:
    """Extract (field_name, metadata) pairs from the provided schema and MODULE_SCHEMAS."""
    results: list[tuple[str, Any]] = []
    if schema and isinstance(schema, dict):
        for k, v in schema.items():
            if isinstance(v, dict):
                for sub_k, sub_v in v.items():
                    results.append((str(sub_k), sub_v))
            elif isinstance(v, list):
                for item in v:
                    results.append((str(item), ""))
            else:
                results.append((str(k), v))

    if modules:
        for mod in modules:
            mod_schema = MODULE_SCHEMAS.get(str(mod).lower().strip(), {})
            for f, desc in mod_schema.items():
                results.append((f, desc))

    return results


def _extract_records_rows(records: Optional[dict[str, Any]]) -> list[dict]:
    """Normalize records input to a sample list of row dictionaries."""
    if not records or not isinstance(records, dict):
        return []
    rows: list[dict] = []
    for mod, data in records.items():
        if isinstance(data, dict) and "p_list" in data and isinstance(data["p_list"], list):
            rows.extend([r for r in data["p_list"][:10] if isinstance(r, dict)])
        elif isinstance(data, list):
            rows.extend([r for r in data[:10] if isinstance(r, dict)])
    return rows


def has_date_capability(
    modules: Optional[list[str]] = None,
    schema: Optional[dict[str, Any]] = None,
    records: Optional[dict[str, Any]] = None,
) -> bool:
    """
    Check if date/datetime capabilities are present.
    Returns False ONLY when schema is non-empty and provably contains no date
    fields and no date records exist. Fails open (returns True) if schema/records
    are missing or ambiguous.
    """
    fields_meta = _extract_all_fields_and_meta(modules or [], schema)

    # 1. Schema metadata & explicit field types
    for name, meta in fields_meta:
        if isinstance(meta, dict):
            meta_type = str(meta.get("type", "") or meta.get("data_type", "")).lower()
            if any(t in meta_type for t in ("date", "time", "timestamp")):
                return True
        elif isinstance(meta, str):
            meta_lower = meta.lower()
            if any(t in meta_lower for t in (
                "datetime", "timestamp", "date format", "iso 8601",
                "calendar date", "due date", "expiry date", "created date",
                "completion date", "scheduled date", "installed date", "failure date",
            )):
                return True

    # 2. Actual sampled data
    sample_rows = _extract_records_rows(records)
    for row in sample_rows:
        for col, v in row.items():
            if v is None:
                continue
            if hasattr(v, "isoformat") or hasattr(v, "strftime"):
                return True
            if isinstance(v, str):
                s = v.strip()
                if len(s) >= 10 and len(s) <= 30 and s[4] == '-' and s[7] == '-':
                    return True
            col_lower = str(col).lower()
            if any(pat in col_lower for pat in _DATE_PATTERNS):
                return True

    # 3. Field-name heuristic fallback (only if schema fields were provided)
    if fields_meta:
        for name, _ in fields_meta:
            name_lower = name.lower()
            if any(pat in name_lower for pat in _DATE_PATTERNS):
                return True
        return False

    # 4. Fail open if no schema/records available to inspect
    return True


def has_numeric_capability(
    modules: Optional[list[str]] = None,
    schema: Optional[dict[str, Any]] = None,
    records: Optional[dict[str, Any]] = None,
) -> bool:
    """
    Check if numeric capabilities are present.
    Returns False ONLY when schema is non-empty and provably contains no numeric
    fields and no numeric records exist. Fails open (returns True) if schema/records
    are missing or ambiguous.
    """
    fields_meta = _extract_all_fields_and_meta(modules or [], schema)

    # 1. Schema metadata & explicit field types
    for name, meta in fields_meta:
        if isinstance(meta, dict):
            meta_type = str(meta.get("type", "") or meta.get("data_type", "")).lower()
            if any(t in meta_type for t in ("int", "float", "number", "numeric", "decimal", "double")):
                return True
        elif isinstance(meta, str):
            meta_lower = meta.lower()
            if any(t in meta_lower for t in (
                "integer", "float", "numeric", "decimal", "currency",
                "cost", "amount", "price", "count", "total sum", "quantity",
            )):
                return True

    # 2. Actual sampled data
    sample_rows = _extract_records_rows(records)
    for row in sample_rows:
        for col, v in row.items():
            if v is None:
                continue
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                return True
            if isinstance(v, str):
                s = v.strip().replace(",", "")
                try:
                    float(s)
                    return True
                except ValueError:
                    pass
            col_lower = str(col).lower()
            if any(pat in col_lower for pat in _NUMERIC_PATTERNS):
                return True

    # 3. Field-name heuristic fallback (only if schema fields were provided)
    if fields_meta:
        for name, _ in fields_meta:
            name_lower = name.lower()
            if any(pat in name_lower for pat in _NUMERIC_PATTERNS):
                return True
        return False

    # 4. Fail open if no schema/records available to inspect
    return True


# Backward compatibility aliases
has_date_fields = has_date_capability
has_numeric_fields = has_numeric_capability


# =============================================================================
# 3. ROUTING ALGORITHM
# =============================================================================

def route_tools(
    execution_mode: Optional[str] = None,
    execution_operations: Optional[Iterable[str]] = None,
    modules: Optional[list[str]] = None,
    schema: Optional[dict[str, Any]] = None,
    filter_values: Optional[dict[str, Any]] = None,
    limit: Optional[int] = None,
    records: Optional[dict[str, Any]] = None,
    # Keyword aliases for compatibility
    filter_fields: Optional[dict[str, Any]] = None,
    filtered_records: Optional[dict[str, Any]] = None,
) -> list[str]:
    """
    Deterministically select candidate tools for the Execution Planner.

    Parameters:
      execution_mode       : Analytical class (retrieval, aggregation, comparison, ...)
      execution_operations : Specific required operations (count, group, filter, ...)
      modules              : Target database modules
      schema               : Field dictionary or module schema mapping (or filter_fields)
      filter_values        : Analysis filters
      limit                : Row limit / top-N parameter
      records              : Sampled / retrieved records (or filtered_records)

    Returns:
      A minimal safe list of candidate tool names including final_answer_tool.
    """
    eff_schema = schema if schema is not None else filter_fields
    eff_records = records if records is not None else filtered_records

    norm_modules: list[str] = [m.lower().strip() for m in (modules or []) if m]
    norm_mode: Optional[str] = execution_mode.lower().strip() if execution_mode else None
    norm_ops: list[str] = [op.lower().strip() for op in (execution_operations or []) if op]
    ops_set: set[str] = set(norm_ops)

    # ── Ambiguous / Missing Intent Handling ────────────────────────────────────
    # For ambiguous or missing semantic intent, return a bounded safe candidate set.
    # Do NOT expose the entire global tool catalog.
    is_ambiguous = (norm_mode is None) and (len(ops_set) == 0)
    if is_ambiguous:
        logger.info("[Tool Router] Ambiguous/missing intent: returning bounded safe candidate set.")
        candidate_tools: set[str] = {
            "get_record_fields",
            "count_records",
            "group_by_and_count",
            "sort_and_limit",
        }
        if has_numeric_capability(norm_modules, eff_schema, eff_records):
            candidate_tools.update({"sum_values", "get_average", "do_math"})

        if has_date_capability(norm_modules, eff_schema, eff_records):
            candidate_tools.add("group_by_time_period")

        if len(norm_modules) > 1:
            candidate_tools.update({"join_and_aggregate", "filter_by_prior_results"})

        candidate_tools.add("final_answer_tool")
        return [t for t in ALL_TOOLS if t in candidate_tools]

    # ── Determine Required Capabilities ───────────────────────────────────────
    if ops_set:
        required_capabilities = set(ops_set)
        if norm_mode == "mixed":
            required_capabilities.update(MODE_FALLBACK_CAPABILITIES["mixed"])
    else:
        required_capabilities = set(MODE_FALLBACK_CAPABILITIES.get(norm_mode or "retrieval", set()))

    if "cross_module" in required_capabilities:
        required_capabilities.add("join")
    if "join" in required_capabilities:
        required_capabilities.add("cross_module")

    # ── Preserve Necessary Supporting Tools ───────────────────────────────────
    supporting_tools: set[str] = set()

    # Percentage: requires arithmetic (do_math / combine_grouped_values) and counts
    if "percentage" in required_capabilities or norm_mode == "percentage":
        supporting_tools.update({"do_math", "combine_grouped_values", "count_records"})
        if "group" in required_capabilities:
            supporting_tools.add("group_by_and_count")

    # Forecast: requires time-series input
    if "forecast" in required_capabilities:
        required_capabilities.add("time_series")

    # Trend: requires time-series capability and count
    if "trend" in required_capabilities or "time_series" in required_capabilities or norm_mode == "time_series":
        required_capabilities.add("time_series")
        supporting_tools.add("count_records")

    # Scoring: requires rank / sort capabilities
    if "scoring" in required_capabilities or norm_mode == "scoring":
        required_capabilities.add("rank")
        supporting_tools.add("sort_and_limit")

    # Ranking / Sorting / Explicit limit
    if (
        limit is not None
        or "rank" in required_capabilities
        or "sort" in required_capabilities
        or norm_mode == "ranking"
    ):
        supporting_tools.add("sort_and_limit")

    candidate_tools = set(supporting_tools)

    # ── Match Tools to Capabilities ───────────────────────────────────────────
    for tool, caps in TOOL_CAPABILITIES.items():
        if tool == "final_answer_tool":
            continue

        inter = caps & required_capabilities
        if not inter:
            continue

        # Prevent filter-only matches from blindly exposing unrelated tools
        if inter == {"filter"}:
            if tool == "count_records":
                if (
                    "count" in required_capabilities
                    or norm_mode == "aggregation"
                    or "percentage" in required_capabilities
                ):
                    candidate_tools.add(tool)
            elif tool == "get_record_fields":
                if "retrieve" in required_capabilities or norm_mode in ("retrieval", "mixed"):
                    candidate_tools.add(tool)
            elif tool in ("filter_by_prior_results", "intersect_record_sets"):
                if (
                    "join" in required_capabilities
                    or "cross_module" in required_capabilities
                    or norm_mode == "cross_module"
                ) and len(norm_modules) > 1:
                    candidate_tools.add(tool)
        else:
            candidate_tools.add(tool)

    # ── Lean Retrieval Optimization ───────────────────────────────────────────
    # If pure retrieval with no metrics/computations, keep the candidate set lean
    is_pure_retrieval = (
        norm_mode == "retrieval"
        and not (required_capabilities & {
            "aggregate", "calculate", "group", "time_series",
            "distribution", "reliability", "scoring", "trend", "forecast"
        })
    )
    if is_pure_retrieval:
        candidate_tools = {"get_record_fields", "sort_and_limit", "final_answer_tool"}
        if "count" in required_capabilities:
            candidate_tools.add("count_records")

    # ── Hard Capability Constraints ───────────────────────────────────────────
    # 1. Single module: Cross-module tools must never be exposed for a single-module query.
    if len(norm_modules) <= 1:
        candidate_tools -= CROSS_MODULE_TOOLS

    # 2. No Date Capability: Remove tools that fundamentally require dates.
    has_dates = has_date_capability(norm_modules, eff_schema, eff_records)
    if not has_dates:
        candidate_tools -= DATE_DEPENDENT_TOOLS

    # 3. No Numeric Capability: Remove tools that fundamentally require numeric data.
    has_nums = has_numeric_capability(norm_modules, eff_schema, eff_records)
    if not has_nums:
        candidate_tools -= NUMERIC_DEPENDENT_TOOLS

    # 4. Forecast intent constraint
    if "forecast" not in required_capabilities and norm_mode != "forecast":
        candidate_tools.discard("forecast_linear")

    # 5. Reliability intent constraint
    if "reliability" not in required_capabilities and norm_mode != "reliability":
        candidate_tools.discard("calculate_mtbf")

    # 6. Threshold intent constraint
    if "threshold" not in required_capabilities and norm_mode != "threshold":
        candidate_tools.discard("flag_by_threshold")

    # 7. Scoring intent constraint
    if "scoring" not in required_capabilities and norm_mode != "scoring":
        candidate_tools.discard("merge_and_score")

    # 8. Aging intent constraint
    if "aging" not in required_capabilities and norm_mode != "aging":
        candidate_tools.discard("calculate_age_from_now")
        candidate_tools.discard("add_duration_to_date")

    # 9. Date difference / compare stats constraint
    if (
        "aging" not in required_capabilities
        and "compare" not in required_capabilities
        and norm_mode not in ("aging", "comparison")
    ):
        candidate_tools.discard("calculate_date_difference_stats")

    # ── Fallback Safety Check (Fail Open safely) ──────────────────────────────
    useful_tools = candidate_tools - {"final_answer_tool"}
    if not useful_tools:
        if norm_mode == "retrieval":
            candidate_tools.add("get_record_fields")
        else:
            candidate_tools.add("count_records")

    # Final answer tool must ALWAYS be included
    candidate_tools.add("final_answer_tool")

    # Return in deterministic order matching ALL_TOOLS
    ordered_tools = [t for t in ALL_TOOLS if t in candidate_tools]
    logger.debug(
        "[Tool Router] Mode='%s', Ops=%s, Modules=%s, Dates=%s, Numerics=%s -> Selected (%d): %s",
        norm_mode, norm_ops, norm_modules, has_dates, has_nums, len(ordered_tools), ordered_tools
    )
    return ordered_tools


def get_candidate_capabilities(
    execution_mode: Optional[str] = None,
    execution_operations: Optional[Iterable[str]] = None,
) -> set[str]:
    """Resolve the set of required operations from execution_mode and execution_operations."""
    ops = set(execution_operations or [])
    if "cross_module" in ops:
        ops.add("join")
    if "join" in ops:
        ops.add("cross_module")

    if not ops:
        if execution_mode and execution_mode in MODE_FALLBACK_CAPABILITIES:
            ops = set(MODE_FALLBACK_CAPABILITIES[execution_mode])
    elif execution_mode == "mixed":
        ops |= MODE_FALLBACK_CAPABILITIES["mixed"]
    return ops
