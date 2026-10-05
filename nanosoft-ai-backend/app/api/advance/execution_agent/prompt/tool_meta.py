"""
Execution Agent — Tool Metadata

Exports:

  TOOL_OUTPUT_KEYS      — guaranteed return keys of each tool on success
  REQUIRED_ARGS         — minimum arguments each tool must receive
  OPTIONAL_ARGS         — additional optional arguments each tool accepts
  LIST_OUTPUT_KEYS      — which output keys are list-valued (guardrails 1, 8)
  SCALAR_OUTPUT_KEYS    — which output keys are scalar-valued (guardrail 8)
  VALID_ENUM_VALUES     — per-arg enum constraints for guardrail 2
  LIST_TYPE_ARGS        — argument names that must be lists (guardrail 6)
  SCALAR_TYPE_ARGS      — argument names that must be scalars (guardrail 6)
  STRING_TYPE_ARGS      — argument names that must be strings (guardrail 6)
  TOOL_LIST_OUTPUT_SCHEMA — field-level schema of list outputs (lineage validation)
  EXECUTION_REASONING_CONTEXT — reasoning block for the Planner prompt

All registries feed build_tool_api_block() and _validate_queue().
Keep in sync with tool implementations in tools_basic.py and tools_advanced.py.
"""


# =============================================================================
# TOOL OUTPUT KEYS
# Keys each tool is guaranteed to return on a successful call.
# =============================================================================
TOOL_OUTPUT_KEYS: dict[str, set[str]] = {
    # ── Basic Tools ─────────────────────────────────────────────────────────────
    "count_records":          {"count", "module", "condition_field", "condition_value",
                               "conditions", "filters"},
    "sum_values":             {"total_sum", "records_used", "module", "field", "filters"},
    "get_average":            {"average", "records_used", "module", "field", "filters"},
    "group_by_and_count":     {"groups", "total_records", "unique_groups",
                               "module", "group_fields", "filters",
                               "count", "total"},
    "group_by_and_aggregate": {"groups", "total_records", "unique_groups",
                               "module", "group_fields", "agg_field", "operation", "filters",
                               "count", "total", "value"},
    "join_and_aggregate":     {"groups", "matched_count", "unique_groups", "total_records",
                               "module_a", "module_b", "join_field",
                               "group_fields", "agg_field", "operation"},
    "get_record_fields":      {"module", "total", "fields_returned", "records", "filters"},
    "filter_by_prior_results": {"module", "match_field", "total", "matched",
                                "fields_returned", "records"},
    "intersect_record_sets":  {"match_field", "matched_values", "count"},
    "do_math":                {"result", "operation", "a", "b"},
    "combine_grouped_values": {"groups", "unique_groups", "operation", "group_key", "value_key"},
    "sort_and_limit":         {"sorted_data", "total_in", "total_out",
                               "sort_by", "order", "limit"},
    "final_answer_tool":      {"status", "final_value"},
    # ── Intelligence Tools ───────────────────────────────────────────────────
    "calculate_age_from_now": {"avg_age_days", "max_age_days", "min_age_days",
                               "total_records", "calculated", "groups",
                               "module", "date_field", "group_fields", "filters"},
    "group_by_time_period":   {"periods", "total_records", "period_count",
                               "value_key", "module", "date_field", "period",
                               "operation", "agg_field", "filters"},
    "calculate_mtbf":         {"mtbf_by_asset", "overall_avg_mtbf_days",
                               "assets_analyzed", "total_records",
                               "module", "asset_field", "failure_date_field", "filters"},
    "flag_by_threshold":      {"flagged_count", "total_records", "flag_ratio",
                               "flagged_records", "groups",
                               "module", "field", "threshold", "operator",
                               "group_fields", "filters"},
    "calculate_rate_of_change": {"pct_change", "direction", "a", "b"},
    "calculate_percentile":   {"percentile_values", "mean", "std_dev", "minimum", "maximum",
                               "records_used", "module", "field", "filters"},
    "forecast_linear":        {"forecast", "model_slope", "model_intercept",
                               "r_squared", "periods_ahead", "data_points",
                               "value_key", "last_known_label"},
    "compare_date_fields":    {"flagged_count", "total_records", "flag_ratio",
                               "valid_pairs", "flagged_records", "groups",
                               "module", "field_a", "field_b", "operator",
                               "group_fields", "filters"},
    "merge_and_score":        {"ranked", "group_key", "datasets_used", "total_groups"},
    "add_duration_to_date":   {"records", "total", "expired_count",
                               "module", "date_field", "duration_field",
                               "duration_unit", "filters"},
    "join_and_filter_by_date_diff": {"matched_records", "matched_count", "total_joined",
                                     "module_a", "module_b", "join_field",
                                     "date_field_a", "date_field_b",
                                     "operator", "threshold_days",
                                     "filters_a", "filters_b"},
    "calculate_date_difference_stats": {"module", "start_date_field", "end_date_field", "filters",
                                        "total_records", "calculated", "avg_diff_days",
                                        "max_diff_days", "min_diff_days", "groups"},
}



# =============================================================================
# LIST OUTPUT KEYS
# Which output keys of each tool are list-valued (vs scalar).
# Used by _validate_queue() guardrails 1 and 8.
# =============================================================================
LIST_OUTPUT_KEYS: dict[str, set[str]] = {
    "count_records":                   {"conditions", "filters"},
    "sum_values":                      {"filters"},
    "get_average":                     {"filters"},
    "group_by_and_count":              {"groups", "filters"},
    "group_by_and_aggregate":          {"groups", "filters"},
    "join_and_aggregate":              {"groups"},
    "get_record_fields":               {"records", "fields_returned", "filters"},
    "filter_by_prior_results":         {"records", "fields_returned"},
    "intersect_record_sets":           {"matched_values"},
    "do_math":                         set(),
    "combine_grouped_values":          {"groups"},
    "sort_and_limit":                  {"sorted_data"},
    "final_answer_tool":               set(),
    "calculate_age_from_now":          {"groups", "filters"},
    "group_by_time_period":            {"periods", "filters"},
    "calculate_mtbf":                  {"mtbf_by_asset", "filters"},
    "flag_by_threshold":               {"flagged_records", "groups", "filters"},
    "calculate_rate_of_change":        set(),
    "calculate_percentile":            {"filters"},
    "forecast_linear":                 {"forecast"},
    "compare_date_fields":             {"flagged_records", "groups", "filters"},
    "merge_and_score":                 {"ranked"},
    "add_duration_to_date":            {"records", "filters"},
    "join_and_filter_by_date_diff":    {"matched_records", "filters_a", "filters_b", "fields"},
    "calculate_date_difference_stats": {"groups", "filters"},
}

# =============================================================================
# SCALAR OUTPUT KEYS
# Which output keys of each tool are scalar (non-list) values.
# Used by guardrail 8 (tool-data incompatibility).
# =============================================================================
SCALAR_OUTPUT_KEYS: dict[str, set[str]] = {
    "count_records":                   {"count", "module", "condition_field", "condition_value"},
    "sum_values":                      {"total_sum", "records_used", "module", "field"},
    "get_average":                     {"average", "records_used", "module", "field"},
    "group_by_and_count":              {"total_records", "unique_groups", "module", "count", "total"},
    "group_by_and_aggregate":          {"total_records", "unique_groups", "module", "count", "total", "value"},
    "join_and_aggregate":              {"matched_count", "unique_groups", "total_records", "module_a", "module_b", "join_field"},
    "get_record_fields":               {"module", "total"},
    "filter_by_prior_results":         {"module", "match_field", "total", "matched"},
    "intersect_record_sets":           {"match_field", "count"},
    "do_math":                         {"result", "operation", "a", "b"},
    "combine_grouped_values":          {"unique_groups", "operation", "group_key", "value_key"},
    "sort_and_limit":                  {"total_in", "total_out", "sort_by", "order", "limit"},
    "final_answer_tool":               {"status", "final_value"},
    "calculate_age_from_now":          {"avg_age_days", "max_age_days", "min_age_days", "total_records", "calculated", "module", "date_field"},
    "group_by_time_period":            {"total_records", "period_count", "value_key", "module", "date_field", "period", "operation", "agg_field"},
    "calculate_mtbf":                  {"overall_avg_mtbf_days", "assets_analyzed", "total_records", "module", "asset_field", "failure_date_field"},
    "flag_by_threshold":               {"flagged_count", "total_records", "flag_ratio", "module", "field", "threshold", "operator"},
    "calculate_rate_of_change":        {"pct_change", "direction", "a", "b"},
    "calculate_percentile":            {"mean", "std_dev", "minimum", "maximum", "records_used", "module", "field"},
    "forecast_linear":                 {"model_slope", "model_intercept", "r_squared", "periods_ahead", "data_points", "value_key", "last_known_label"},
    "compare_date_fields":             {"flagged_count", "total_records", "flag_ratio", "valid_pairs", "module", "field_a", "field_b", "operator"},
    "merge_and_score":                 {"group_key", "datasets_used", "total_groups"},
    "add_duration_to_date":            {"total", "expired_count", "module", "date_field", "duration_field", "duration_unit"},
    "join_and_filter_by_date_diff":    {"matched_count", "total_joined", "module_a", "module_b", "join_field", "date_field_a", "date_field_b", "operator", "threshold_days"},
    "calculate_date_difference_stats": {"module", "start_date_field", "end_date_field", "total_records", "calculated", "avg_diff_days", "max_diff_days", "min_diff_days"},
}

# =============================================================================
# VALID ENUM VALUES
# For guardrail 2: argument-level enum validation at plan time.
# Only arguments with a fixed set of valid string values are listed here.
# =============================================================================
VALID_ENUM_VALUES: dict[str, dict[str, list[str]]] = {
    "flag_by_threshold": {
        "operator": ["gt", "lt", "gte", "lte", "eq"],
    },
    "compare_date_fields": {
        "operator": ["gt", "lt", "gte", "lte", "eq", "any"],
    },
    "join_and_filter_by_date_diff": {
        "operator": ["within_days", "after_days", "before_days", "gt", "lt", "gte", "lte"],
    },
    "group_by_and_aggregate": {
        "operation": ["SUM", "AVG", "MIN", "MAX", "COUNT", "COUNT_DISTINCT"],
    },
    "group_by_time_period": {
        "operation": ["COUNT", "SUM", "AVG", "MIN", "MAX"],
        "period":    ["month", "week", "quarter", "year"],
    },
    "do_math": {
        "operation": ["ADD", "SUB", "MUL", "DIV", "MOD", "POWER", "SQRT", "ABS"],
    },
    "combine_grouped_values": {
        "operation": ["ADD", "SUB", "MUL", "DIV"],
    },
    "sort_and_limit": {
        "order": ["ASC", "DESC"],
    },
}

# =============================================================================
# KNOWN LIST-ACCEPTING ARGUMENTS
# For guardrail 6: arguments that must be a list when provided as a literal.
# =============================================================================
LIST_TYPE_ARGS: set[str] = {
    "group_fields", "fields", "datasets", "conditions", "filters",
    "percentiles", "filters_a", "filters_b",
    "match_values",
}

# Arguments that must be scalar (not a list)
SCALAR_TYPE_ARGS: set[str] = {
    "threshold", "limit", "periods_ahead", "threshold_days",
}

# Arguments that must be a string (not a list or dict)
STRING_TYPE_ARGS: set[str] = {
    "module", "field", "operation", "operator", "agg_field",
    "sort_by", "order", "period",
}

# TOOL LIST OUTPUT SCHEMA
TOOL_LIST_OUTPUT_SCHEMA: dict[str, dict[str, dict]] = {
    "group_by_and_count":     {"groups": {"group_arg": "group_fields", "extra": ["count"]}},
    "group_by_and_aggregate": {"groups": {"group_arg": "group_fields", "extra": ["value"]}},
    "combine_grouped_values": {"groups": {"group_arg": "group_key", "extra": ["value"]}},
    "join_and_aggregate":     {"groups": {"group_arg": "group_fields", "extra": ["value"]}},
    "calculate_age_from_now": {
        "groups": {"group_arg": "group_fields",
                   "extra": ["avg_age_days", "max_age_days", "record_count"]},
    },
    "flag_by_threshold": {
        "groups":          {"group_arg": "group_fields",
                            "extra": ["flagged_count", "total", "flag_ratio"]},
        "flagged_records": {"label_and_scalar": ("label_field", "field")},
    },
    "compare_date_fields": {
        "groups":          {"group_arg": "group_fields",
                            "extra": ["flagged_count", "total", "flag_ratio"]},
        "flagged_records": {"module_arg": "module", "extra": ["day_diff"]},
    },
    "calculate_date_difference_stats": {
        "groups": {"group_arg": "group_fields",
                  "extra": ["records", "avg_diff_days", "max_diff_days", "min_diff_days"]},
    },
    "group_by_time_period": {
        "periods": {"fixed": ["period_label", "count", "value"]},
    },
    "calculate_mtbf": {
        "mtbf_by_asset": {"scalar_arg": "asset_field", "extra": ["failure_count", "mtbf_days"]},
    },
    "forecast_linear": {
        "forecast": {"scalar_arg": "label_key", "default": "period_label", "extra": ["predicted_value"]},
    },
    "get_record_fields":       {"records": {"list_arg": "fields"}},
    "filter_by_prior_results": {"records": {"list_arg": "fields"}},
    "join_and_filter_by_date_diff": {
        "matched_records": {"list_arg": "fields", "always": ["day_diff"]},
    },
    "add_duration_to_date": {
        "records": {"module_arg": "module", "extra": ["expected_end_date", "days_remaining"]},
    },
    "sort_and_limit": {
        "sorted_data": {"passthrough_arg": "data"},
    },
    "merge_and_score": {
        "ranked": {"dynamic_merge_score": True},
    },
}


# =============================================================================
# REQUIRED ARGS
# The minimum arguments each tool must receive for _validate_queue to pass.
# =============================================================================
REQUIRED_ARGS: dict[str, list[str]] = {
    # ── Basic Tools ─────────────────────────────────────────────────────────────
    "count_records":             ["module"],
    "sum_values":                ["module", "field"],
    "get_average":               ["module", "field"],
    "group_by_and_count":        ["module", "group_fields"],
    "group_by_and_aggregate":    ["module", "group_fields", "agg_field", "operation"],
    "join_and_aggregate":        ["module_a", "module_b", "join_field",
                                  "group_fields", "agg_field", "operation"],
    "get_record_fields":         ["module"],
    "filter_by_prior_results":   ["module", "match_field", "match_values"],
    "intersect_record_sets":     ["datasets", "match_field"],
    "sort_and_limit":            ["data"],
    "do_math":                   ["operation", "a"],
    "combine_grouped_values":     ["a", "b", "group_key", "operation"],
    "final_answer_tool":         ["result_ref"],
    # ── Intelligence Tools ───────────────────────────────────────────────────
    "calculate_age_from_now":    ["module", "date_field"],
    "group_by_time_period":      ["module", "date_field"],
    "calculate_mtbf":            ["module", "asset_field", "failure_date_field"],
    "flag_by_threshold":         ["module", "field", "threshold"],
    "calculate_rate_of_change":  ["a", "b"],
    "calculate_percentile":      ["module", "field"],
    "forecast_linear":           ["data"],
    "compare_date_fields":       ["module", "field_a", "field_b", "operator"],
    "merge_and_score":           ["datasets", "group_key"],
    "add_duration_to_date":      ["module", "date_field", "duration_field"],
    "join_and_filter_by_date_diff": ["module_a", "module_b", "join_field",
                                     "date_field_a", "date_field_b",
                                     "operator", "threshold_days"],
    "calculate_date_difference_stats": ["module", "start_date_field", "end_date_field"],
}


# =============================================================================
# OPTIONAL ARGS
# Additional optional arguments each tool accepts (for prompt generation only).
# =============================================================================
OPTIONAL_ARGS: dict[str, list[str]] = {
    # ── Basic Tools ─────────────────────────────────────────────────────────────
    "count_records":             ["condition_field", "condition_value", "conditions", "filters"],
    "sum_values":                ["filters"],
    "get_average":               ["filters"],
    "group_by_and_count":        ["filters"],
    "group_by_and_aggregate":    ["filters", "data"],
    "join_and_aggregate":        ["filters_a", "filters_b"],
    "get_record_fields":         ["fields", "filters", "limit"],
    "filter_by_prior_results":   ["fields", "limit", "filters"],
    "intersect_record_sets":     [],
    "do_math":                   ["b"],
    "combine_grouped_values":     ["value_key"],
    "sort_and_limit":            ["sort_by", "order", "limit"],
    "final_answer_tool":         [],
    # ── Intelligence Tools ───────────────────────────────────────────────────
    "calculate_age_from_now":    ["group_fields", "filters"],
    "group_by_time_period":      ["period", "agg_field", "operation", "filters"],
    "calculate_mtbf":            ["filters"],
    "flag_by_threshold":         ["operator", "group_fields", "label_field", "filters", "data"],
    "calculate_rate_of_change":  [],
    "calculate_percentile":      ["percentiles", "filters", "data"],
    "forecast_linear":           ["periods_ahead", "value_key", "label_key"],
    "compare_date_fields":       ["group_fields", "filters"],
    "merge_and_score":           [],
    "add_duration_to_date":      ["duration_unit", "filters"],
    "join_and_filter_by_date_diff": ["fields", "filters_a", "filters_b"],
    "calculate_date_difference_stats": ["group_fields", "filters", "data"],
}


import logging

logger = logging.getLogger("advance.execution.tool_meta")


# =============================================================================
# DATA ALTERNATIVES FOR FORBIDDEN TOOLS
# Guidance for tools that do not accept data=, mapping to their valid alternative tool.
# =============================================================================
DATA_ALTERNATIVES: dict[str, dict[str, str]] = {
    "get_average": {
        "alternative_tool": "calculate_percentile",
        "guidance": (
            "Cannot average a prior step's list. To average grouped results "
            "use calculate_percentile(data=$step_N.<list_key>) and read the mean, "
            "or use do_math with DIV."
        ),
    },
    "group_by_and_count": {
        "alternative_tool": "group_by_and_aggregate",
        "guidance": (
            "Cannot pass data= to group_by_and_count. To group and count from prior step results, "
            "use group_by_and_aggregate(data=$step_N.<list_key>, operation='COUNT') instead."
        ),
    },
    "compare_date_fields": {
        "alternative_tool": "calculate_date_difference_stats",
        "guidance": (
            "Cannot pass data= to compare_date_fields. To compute date differences on prior step results, "
            "use calculate_date_difference_stats or compute differences at module level."
        ),
    },
    "count_records": {
        "alternative_tool": "group_by_and_aggregate",
        "guidance": (
            "Cannot pass data= to count_records. To count records from a prior step's list output, "
            "use group_by_and_aggregate(data=$step_N.<list_key>, operation='COUNT') instead."
        ),
    },
    "sum_values": {
        "alternative_tool": "group_by_and_aggregate",
        "guidance": (
            "Cannot pass data= to sum_values. To sum values from a prior step's list output, "
            "use group_by_and_aggregate(data=$step_N.<list_key>, operation='SUM') instead."
        ),
    },
}


def get_tool_data_metadata(tool_name: str) -> tuple[bool, bool]:
    """
    Returns (accepts_data, data_required) for a given tool.
    Raises ValueError if tool_name is missing from metadata in tool_meta.py.
    """
    if tool_name not in REQUIRED_ARGS and tool_name not in OPTIONAL_ARGS and tool_name not in TOOL_OUTPUT_KEYS:
        logger.error(f"Tool '{tool_name}' missing data argument metadata in tool_meta.py")
        raise ValueError(f"Tool '{tool_name}' missing data argument metadata in tool_meta.py")
    req = REQUIRED_ARGS.get(tool_name, [])
    opt = OPTIONAL_ARGS.get(tool_name, [])
    data_required = "data" in req
    accepts_data = data_required or ("data" in opt)
    return accepts_data, data_required


def get_primary_list_key(tool_name: str) -> str:
    """Return the primary list output key for a tool (e.g. 'groups', 'records', 'periods', 'sorted_data')."""
    if tool_name in TOOL_LIST_OUTPUT_SCHEMA:
        return list(TOOL_LIST_OUTPUT_SCHEMA[tool_name].keys())[0]
    list_keys = LIST_OUTPUT_KEYS.get(tool_name, set()) - {"filters", "fields_returned"}
    if list_keys:
        return sorted(list_keys)[0]
    return "list_key"


# =============================================================================
# TOOL PURPOSE & OUTPUT STATE DESCRIPTIONS (Consolidated Knowledge)
# =============================================================================
TOOL_PURPOSE_DESCRIPTIONS: dict[str, str] = {
    "count_records": "Count records in a module matching optional conditions. All empty = count all records.",
    "sum_values": "Sum a numeric field in a module with optional pre-filter conditions.",
    "get_average": "Mean of a numeric field in a module with optional pre-filter conditions.",
    "group_by_and_count": "Group records by one or more fields and count per group. Highest count first.",
    "group_by_and_aggregate": "Group records and compute SUM | AVG | MIN | MAX | COUNT | COUNT_DISTINCT on agg_field.",
    "join_and_aggregate": "Inner-join two modules on a shared key field, then group + aggregate the joined result.",
    "get_record_fields": "Return specific fields from records matching filters. Used for tabular extraction.",
    "filter_by_prior_results": "Filter records in a module where match_field appears in a prior step's output list.",
    "intersect_record_sets": "Find common values across multiple already-filtered prior step lists.",
    "do_math": "Arithmetic on two scalar numbers (ADD, SUB, MUL, DIV, MOD, POWER, SQRT, ABS).",
    "combine_grouped_values": "Per-group arithmetic on two prior-step group lists (ADD, SUB, MUL, DIV on group_key).",
    "sort_and_limit": "Sort a prior step's list by sort_by (order: DESC | ASC, limit: N).",
    "final_answer_tool": "Always the last step. Resolves result_ref into final output.",
    "calculate_age_from_now": "Calculate elapsed age in days from a date field to today per record.",
    "calculate_date_difference_stats": "Duration in days between two date fields in the same record (end - start).",
    "group_by_time_period": "Group records by time period (month | week | quarter | year) from a date column.",
    "calculate_mtbf": "Mean days between consecutive failure events per asset (lowest MTBF first).",
    "flag_by_threshold": "Flag records where a numeric field satisfies an operator threshold (gt, lt, gte, lte, eq).",
    "calculate_rate_of_change": "Percentage change from baseline b to current a: ((a-b)/b)*100.",
    "calculate_percentile": "Percentile distribution (P50/P75/P90/P95/P99) of a numeric field.",
    "forecast_linear": "Linear regression forecast on time-series data from group_by_time_period.",
    "compare_date_fields": "Compare two date columns per record (field_a OP field_b) for SLA breach detection.",
    "merge_and_score": "Combine multiple prior-step group results into a composite ranked score.",
    "add_duration_to_date": "Add duration_field to date_field to compute expected_end_date and days_remaining.",
    "join_and_filter_by_date_diff": "Inner-join two modules, compute day diff between dates, filter by threshold.",
}

TOOL_OUTPUT_STATE_NOTES: dict[str, str] = {
    "count_records": (
        "Returns a single number in key 'count'. No columns or records survive. "
        "Reference as $step_N.count."
    ),
    "sum_values": (
        "Returns a single number in key 'total_sum'. No columns or records survive. "
        "Reference as $step_N.total_sum."
    ),
    "get_average": (
        "Returns a single number in key 'average'. No columns or records survive. "
        "Reference as $step_N.average."
    ),
    "group_by_and_count": (
        "Returns 'groups' (list of dicts with group_fields + count). "
        "The count metric column key is 'count'. "
        "Reference as $step_N.groups or $step_N.groups[i].count."
    ),
    "group_by_and_aggregate": (
        "Returns 'groups' (list of dicts with group_fields + value). "
        "Valid operations: SUM | AVG | MIN | MAX | COUNT | COUNT_DISTINCT. No DIV. "
        "CRITICAL: The aggregated metric column key is ALWAYS 'value' (never 'count', even when operation='COUNT'). "
        "When passing $step_N.groups downstream to a tool like flag_by_threshold or another group_by_and_aggregate, use field='value' or agg_field='value'. "
        "Reads from module by default; pass data=$step_N.groups when aggregating prior step output."
    ),
    "join_and_aggregate": (
        "Inner-joins two modules on join_field, groups and aggregates. Result is a flat table. "
        "Do NOT use dotted 'module.field' syntax. Returns 'groups'. Reference as $step_N.groups."
    ),
    "get_record_fields": (
        "Returns 'records' (list of dicts with only the columns in fields arg) and 'total'. "
        "Columns not in fields are dropped. Reference as $step_N.records."
    ),
    "filter_by_prior_results": (
        "Filters a module where match_field appears in a prior step's list. "
        "Returns 'records' (only columns in fields survive) and 'total'. Reference as $step_N.records."
    ),
    "intersect_record_sets": (
        "Returns 'matched_values' (shared values across prior step lists) and 'count'. "
        "Does not return records. Reference as $step_N.matched_values."
    ),
    "do_math": (
        "Arithmetic on TWO SCALAR numbers: ADD | SUB | MUL | DIV | MOD | POWER | SQRT | ABS. "
        "Returns 'result'. Inputs a and b must be scalars, not group lists. Reference as $step_N.result."
    ),
    "combine_grouped_values": (
        "Arithmetic on TWO GROUP LISTS from prior steps aligned on group_key: ADD | SUB | MUL | DIV. "
        "a is numerator for DIV, b is denominator. Returns 'groups' (group_key + value). Reference as $step_N.groups."
    ),
    "sort_and_limit": (
        "Sorts and optionally limits a list from a prior step. Input 'data' must be a $step_N.key list. "
        "Returns 'sorted_data'. limit=0 keeps all records. Reference as $step_N.sorted_data."
    ),
    "final_answer_tool": (
        "Always the LAST step. result_ref is its only argument — a single $step_N.key reference "
        "or a dict of {label: $step_N.key} pairs. Never pass raw math or literal values inside result_ref."
    ),
    "calculate_age_from_now": (
        "Computes elapsed age in days from a date field to today per record, but does "
        "NOT return the per-record rows themselves — only overall stats "
        "(avg_age_days, max_age_days, min_age_days, total_records, calculated) and an "
        "optional per-group breakdown. There is no 'records' output key. "
        "Reference as $step_N.avg_age_days or $step_N.groups."
    ),
    "calculate_date_difference_stats": (
        "Computes (end_date - start_date) in days per record, but does NOT return the "
        "per-record rows themselves — only overall stats (avg_diff_days, max_diff_days, "
        "min_diff_days, total_records, calculated) and an optional per-group breakdown. "
        "There is no 'records' output key. "
        "Reference as $step_N.avg_diff_days or $step_N.groups."
    ),
    "group_by_time_period": (
        "Groups records by time period (month | week | quarter | year). "
        "Returns 'periods' (period_label and count or value). Required input source for forecast_linear. "
        "Reference as $step_N.periods."
    ),
    "calculate_mtbf": (
        "Returns 'mtbf_by_asset' (asset, mtbf_days, failure_count) and 'overall_avg_mtbf_days'. "
        "Reference as $step_N.mtbf_by_asset or $step_N.overall_avg_mtbf_days."
    ),
    "flag_by_threshold": (
        "Returns 'flagged_records', 'flagged_count', 'total_records', 'flag_ratio', and optional 'groups'. "
        "module, field, and threshold are all required. Reference as $step_N.flagged_records or $step_N.flagged_count."
    ),
    "calculate_rate_of_change": (
        "Returns 'pct_change' (float) and 'direction' (up | down | flat) from baseline b to current a: ((a-b)/b)*100. "
        "Reference as $step_N.pct_change or $step_N.direction."
    ),
    "calculate_percentile": (
        "Returns 'percentile_values' (dict keyed p50/p75/...), 'mean', 'std_dev', 'minimum', 'maximum'. "
        "Reads module by default; pass data=$step_N.groups when field is on prior step output. "
        "Reference as $step_N.percentile_values.p75 or $step_N.mean."
    ),
    "forecast_linear": (
        "Linear regression forecast on time-series data from group_by_time_period. "
        "data must be a $step_N.periods reference. Returns 'forecast', 'model_slope', 'model_intercept', 'r_squared'. "
        "Reference as $step_N.forecast."
    ),
    "compare_date_fields": (
        "Compare two date columns per record (field_a OP field_b). "
        "Valid operators: gt (field_a > field_b), lt (field_a < field_b), gte, lte, eq, any. "
        "Returns 'flagged_records', 'flagged_count', 'flag_ratio', 'valid_pairs', and optional 'groups'. "
        "Reference as $step_N.flagged_count or $step_N.flagged_records."
    ),
    "merge_and_score": (
        "Combines multiple prior-step group lists into a composite ranked score. "
        "Returns 'ranked' and 'total_groups'. Reference as $step_N.ranked."
    ),
    "add_duration_to_date": (
        "Adds duration_field to date_field to compute expected_end_date and days_remaining. "
        "Returns 'records' and 'expired_count'. Reference as $step_N.records."
    ),
    "join_and_filter_by_date_diff": (
        "Inner-joins two modules on join_field and computes day diff between dates from each module (date_field_a - date_field_b). "
        "Valid operators: within_days (0 <= diff <= threshold_days), after_days (diff > threshold_days), before_days (diff < 0), "
        "gt, lt, gte, lte, eq, any (matches all joined records without date diff threshold, threshold_days=0). "
        "Returns 'matched_records', 'matched_count', 'total_joined'. Reference as $step_N.matched_records."
    ),
}


# =============================================================================
# BUILD TOOL API BLOCK (Dynamic & Consolidated)
# =============================================================================
_DASH = "─" * 59

def _describe_list_fields(spec: dict) -> str:
    if "fixed" in spec:
        return ", ".join(spec["fixed"])
    if "group_arg" in spec:
        base = f"<{spec['group_arg']}>"
        extra = spec.get("extra", [])
        return f"{base} + {', '.join(extra)}" if extra else base
    if "scalar_arg" in spec:
        base = f"<{spec['scalar_arg']}>"
        extra = spec.get("extra", [])
        return f"{base} + {', '.join(extra)}" if extra else base
    if "list_arg" in spec:
        base = f"exactly <{spec['list_arg']}>"
        always = spec.get("always", [])
        base = f"{base} + {', '.join(always)}" if always else base
        return f"{base} (every column of source when empty)"
    if "module_arg" in spec:
        base = f"every field of <{spec['module_arg']}>"
        extra = spec.get("extra", [])
        return f"{base} + {', '.join(extra)}" if extra else base
    if "label_and_scalar" in spec:
        label_arg, scalar_arg = spec["label_and_scalar"]
        return f"<{label_arg}>, <{scalar_arg}> when {label_arg} given; else source fields"
    if "passthrough_arg" in spec:
        return f"fields from <{spec['passthrough_arg']}>"
    if spec.get("dynamic_merge_score"):
        return "<group_key> + '<dataset>_score' per dataset + composite_score"
    return "(varies)"


def build_tool_api_block(
    selected_tools: set[str] | list[str] | None = None,
    candidate_tools: set[str] | list[str] | None = None,
) -> str:
    """Generate the consolidated Tool Reference, filtered by selected_tools if provided."""
    if candidate_tools is not None:
        selected_tools = candidate_tools
    all_known_basic = [
        "count_records", "sum_values", "get_average",
        "group_by_and_count", "group_by_and_aggregate", "join_and_aggregate",
        "get_record_fields", "filter_by_prior_results", "intersect_record_sets",
        "do_math", "combine_grouped_values", "sort_and_limit", "final_answer_tool",
    ]
    all_known_intel = [
        "calculate_age_from_now", "group_by_time_period", "calculate_mtbf",
        "flag_by_threshold", "calculate_rate_of_change", "calculate_percentile",
        "forecast_linear", "compare_date_fields", "merge_and_score",
        "add_duration_to_date", "join_and_filter_by_date_diff",
        "calculate_date_difference_stats",
    ]

    sel_set = set(selected_tools) if selected_tools is not None else set(all_known_basic + all_known_intel)

    # Ensure final_answer_tool is included
    sel_set.add("final_answer_tool")

    basic = [t for t in all_known_basic if t in sel_set]
    intel = [t for t in all_known_intel if t in sel_set]

    lines = [
        "━" * 59,
        f"AVAILABLE TOOLS ({len(basic) + len(intel)} tools available for this query)",
        "━" * 59,
        "",
    ]

    def _tool_block(name: str) -> list[str]:
        req = REQUIRED_ARGS.get(name, [])
        opt = OPTIONAL_ARGS.get(name, [])
        ret = sorted(TOOL_OUTPUT_KEYS.get(name, set()))
        purpose = TOOL_PURPOSE_DESCRIPTIONS.get(name, "")
        notes = TOOL_OUTPUT_STATE_NOTES.get(name, "")

        block = [f"TOOL: {name}"]
        if purpose:
            block.append(f"  Purpose  : {purpose}")
        if req:
            block.append(f"  Required : {', '.join(req)}")
        if opt:
            block.append(f"  Optional : {', '.join(opt)}")
        if ret:
            block.append(f"  Returns  : {', '.join(ret)}")
        for out_key, spec in TOOL_LIST_OUTPUT_SCHEMA.get(name, {}).items():
            block.append(f"  {out_key} fields : {_describe_list_fields(spec)}")
        if notes:
            block.append(f"  Output State: {notes}")
        block.append("")
        return block

    if basic:
        lines.append("BASIC TOOLS")
        lines.append(_DASH)
        for name in basic:
            lines.extend(_tool_block(name))

    if intel:
        lines.append("INTELLIGENCE TOOLS")
        lines.append(_DASH)
        for name in intel:
            lines.extend(_tool_block(name))

    return "\n".join(lines)


# =============================================================================
# BUILD REASONING CONTEXT (Dynamic)
# =============================================================================
def build_reasoning_context(
    selected_tools: set[str] | list[str] | None = None,
    candidate_tools: set[str] | list[str] | None = None,
) -> str:
    """Generate the execution logic & dependency reasoning rules, pruned for selected_tools."""
    if candidate_tools is not None:
        selected_tools = candidate_tools
    sel = set(selected_tools) if selected_tools is not None else None

    lines = [
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        "EXECUTION LOGIC & DEPENDENCY REASONING",
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        "",
        "Treat the execution queue as a dependency chain. Before finalising the queue,",
        "validate every step against these rules:",
        "",
        "1. $step_N REFERENCE VALIDITY",
        "• A step can only reference steps with a lower index (defined earlier).",
        "• The key after $step_N must be listed in that tool's 'Returns'. Never reference an unlisted key.",
        "• When chaining steps, trace the data path: step output key → required input of next step.",
        "",
    ]

    has_join = sel is None or any(t in sel for t in ["join_and_aggregate", "join_and_filter_by_date_diff", "filter_by_prior_results", "intersect_record_sets"])
    if has_join:
        lines.extend([
            "2. JOIN KEY VALIDATION",
            "• Confirm the join_field exists in BOTH modules using the provided column schema.",
            "• If no shared key exists between the modules, do not plan a join.",
            "",
        ])

    lines.extend([
        "3. EMPTY / MISSING RESULT HANDLING",
        "• If a step can produce an empty result, ensure downstream steps do not cause cascade failures.",
        "",
        "4. TOOL ARGUMENT TYPES & STRICTNESS",
        "• group_fields must always be a JSON array, e.g. [\"<field_name>\"].",
        "• filters must always be a JSON array of {\"field\": str, \"value\": str} objects.",
        "• operation must be an exact supported string (e.g. SUM, AVG, MIN, MAX, COUNT, COUNT_DISTINCT).",
        "• Arguments MUST be strictly from that tool's Required and Optional lists. Unknown args cause immediate plan rejection.",
        "",
        "5. COMPUTED FIELDS EXIST ONLY WHERE THEY WERE COMPUTED",
        "• Fields added by prior steps (e.g. expected_end_date, days_remaining) do not exist on the raw module.",
        "• To use computed fields downstream, pass the step output list through 'data' ($step_N.key).",
        "",
        "6. THE PLAN IS PRODUCED ONCE",
        "• You are called exactly once. The execution queue must completely resolve all parts of the question.",
        "",
        "7. EACH STEP'S SCOPE IS ITS OWN",
        "• A step reads directly from its data source with its own filters. Filters from other steps do not leak over.",
        "",
        "8. THE SHORTEST VALID PLAN IS THE CORRECT ONE",
        "• Every step must be genuinely necessary. Do not recalculate values already produced by prior steps.",
        "",
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        "HARD VALIDATION RULES",
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        "",
        "These rules are enforced by code before your queue runs.",
        "A queue that violates ANY rule is rejected entirely and not executed.",
        "Read these rules before writing your first step.",
        "",
        "RULE 1 — SCALAR vs LIST OUTPUT SHAPE",
        "────────────────────────────────────",
        "Some output keys are SCALAR (a single number or string).",
        "Some output keys are LIST (a list of dicts or values).",
        "You MUST NOT pass a LIST key where a SCALAR is expected, and vice versa.",
        "",
        "SCALAR output keys (use for do_math.a, do_math.b, flag_by_threshold.threshold,",
        "calculate_rate_of_change.a/b, and any argument that expects a single number):",
        "  count, average, total_sum, result, pct_change, overall_avg_mtbf_days,",
        "  avg_age_days, max_age_days, min_age_days, avg_diff_days, flagged_count,",
        "  total_records, matched_count, matched, total, flag_ratio",
        "",
        "LIST output keys (use for sort_and_limit.data, flag_by_threshold.data,",
        "group_by_and_aggregate.data, forecast_linear.data, calculate_percentile.data):",
        "  groups, records, periods, sorted_data, ranked, flagged_records,",
        "  matched_records, matched_values, mtbf_by_asset, forecast",
        "",
        "VALID:   do_math.a = $step_1.count          (count is scalar ✓)",
        "INVALID: do_math.a = $step_1.groups          (groups is a list ✗)",
        "VALID:   sort_and_limit.data = $step_2.groups (groups is a list ✓)",
        "INVALID: sort_and_limit.data = $step_2.count  (count is scalar ✗)",
        "",
        "RULE 2 — ARGUMENT TYPES",
        "───────────────────────",
        "These arguments MUST always be a JSON array (even if only one item):",
        "  group_fields, fields, datasets, conditions, filters, percentiles,",
        "  filters_a, filters_b",
        "",
        "VALID:   group_fields: [\"AssetType\"]",
        "INVALID: group_fields: \"AssetType\"",
        "",
        "These arguments MUST always be a single value (never a list):",
        "  threshold, limit, periods_ahead, threshold_days",
        "",
        "These arguments MUST always be a plain string (never a list or dict):",
        "  module, field, operation, operator, agg_field, sort_by, order, period",
        "",
        "RULE 3 — REFERENCE RULES",
        "────────────────────────",
        "A step can ONLY reference steps with a LOWER index number.",
        "INVALID: step 3 references $step_4 or $step_3 — both are forward references.",
        "",
        "The key after $step_N MUST be listed in that tool's 'Returns'.",
        "INVALID: $step_1.score when step 1 is group_by_and_count (which does not return 'score').",
        "VALID:   $step_1.groups when step 1 is group_by_and_count (which returns 'groups').",
        "",
        "RULE 4 — REQUIRED ARGUMENTS",
        "────────────────────────────",
        "Every required argument MUST be present in every step.",
        "A step with a missing required argument is rejected immediately.",
        "Check the Required list for every tool you use before finalising the queue.",
        "",
        "RULE 5 — NO UNKNOWN ARGUMENTS",
        "──────────────────────────────",
        "Every argument you write MUST appear in that tool's Required or Optional list.",
        "Do NOT invent argument names. Do NOT copy arguments from another tool.",
        "An unrecognised argument causes the entire step to be rejected.",
        "",
    ])

    return "\n".join(lines)


# Retain static constant for backward compatibility
EXECUTION_REASONING_CONTEXT = build_reasoning_context(None)

