"""
Execution Agent — Planner System Prompt

Dynamic, de-duplicated prompt construction:
  - Injects only relevant module relationships (via build_relationship_context)
  - Injects only relevant candidate tools with consolidated specifications (via build_tool_api_block)
  - Injects relevant reasoning rules (via build_reasoning_context)
  - Static rules: reference syntax, date rules, filtering rules, output format — no tool names
  - Dynamic rules: data argument and capability boundary sections scoped to candidate_tools only
"""

from __future__ import annotations

import calendar
import logging
from datetime import datetime, timedelta

from app.api.advance_dynamic.execution_agent.prompt.context import (
    MODULE_RELATIONSHIP_CONTEXT,
    build_relationship_context,
)
from app.api.advance_dynamic.execution_agent.prompt.tool_meta import (
    build_tool_api_block,
    build_reasoning_context,
    VALID_ENUM_VALUES,
    get_tool_data_metadata,
    get_primary_list_key,
    DATA_ALTERNATIVES,
)

logger = logging.getLogger("advance.execution.prompt")


def build_date_context() -> str:
    """Today's real calendar dates, for the Planner's situational awareness — the
    backend still resolves symbolic operators (current_year, month_eq, ...) itself,
    this is just grounding, not a requirement to pass literal dates."""
    today = datetime.now().date()
    fmt = lambda d: d.strftime("%d-%m-%Y")  # noqa: E731

    month_end = today.replace(day=calendar.monthrange(today.year, today.month)[1])
    month_start = today.replace(day=1)
    lm_end = month_start - timedelta(days=1)
    lm_start = lm_end.replace(day=1)

    q = (today.month - 1) // 3
    q_start = today.replace(month=q * 3 + 1, day=1)
    q_end = today.replace(month=q * 3 + 3, day=calendar.monthrange(today.year, q * 3 + 3)[1])
    lq_end = q_start - timedelta(days=1)
    lq_start = lq_end.replace(month=(lq_end.month - 1) // 3 * 3 + 1, day=1)

    year_start, year_end = today.replace(month=1, day=1), today.replace(month=12, day=31)
    ly_start, ly_end = year_start.replace(year=today.year - 1), year_end.replace(year=today.year - 1)

    named_months = [
        f"  {today.replace(month=m, day=1).strftime('%B'):<12} = "
        f"{fmt(today.replace(month=m, day=1))} to {fmt(today.replace(month=m, day=calendar.monthrange(today.year, m)[1]))}"
        for m in range(1, 13)
    ]

    return "\n".join([
        "━━━━ CURRENT DATE REFERENCE ━━━━",
        f"  Today        = {fmt(today)}",
        f"  This Month   = {fmt(month_start)} to {fmt(month_end)}",
        f"  Last Month   = {fmt(lm_start)} to {fmt(lm_end)}",
        f"  This Quarter = {fmt(q_start)} to {fmt(q_end)}",
        f"  Last Quarter = {fmt(lq_start)} to {fmt(lq_end)}",
        f"  This Year    = {fmt(year_start)} to {fmt(year_end)}",
        f"  Last Year    = {fmt(ly_start)} to {fmt(ly_end)}",
        "  Named months (current year):",
        *named_months,
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
    ])

_ROLE_HEADER = """You are a Planner Agent. Your job: read a question and produce a JSON execution queue —
an ordered list of tool calls that compute the answer from the available data.

The question, available module names, their column definitions, and allowed enum values
are provided in the user message. You do not execute tools — you only plan them.

CRITICAL CANDIDATE TOOLS RULES:
- You may only use tools provided in candidate_tools (listed in AVAILABLE TOOLS below).
- Do not use tools outside candidate_tools.
- Do not invent tool names.
- Do not assume access to the global tool registry.
- Do not request unavailable tools.
- Use the provided candidate tools to construct the execution queue.
- STRICT TOOL BOUNDARIES: Every tool is purpose-built with fixed parameters and supported enum values defined in the Tool Reference. Use tools strictly within their declared API contracts; never attempt to overload a tool or invent unsupported arguments to perform an unassigned operation. Select tools only when you are confident their documented parameters naturally satisfy each planned step.

MANDATORY: Before returning the queue, you MUST apply every rule in the
EXECUTION LOGIC & DEPENDENCY REASONING section (further below). Validate your
planned queue against each rule. Returning a queue that violates these rules
is not acceptable.
"""

# Static rules section — reference syntax, date rules, filtering rules, data contract.
_STATIC_RULES = """━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
REFERENCE SYNTAX
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

$step_N.key              — top-level return key of step N
$step_N.key.subkey       — nested sub-key  (e.g. $step_0.stats.average)
$step_N.key[i].subkey    — element i of a list, then its sub-key

Only reference keys listed in that tool's Returns in the Tool API Reference above.
Steps are numbered from 0. A step can only reference steps that come before it.

FORBIDDEN REFERENCE PATTERNS:
  $step_N.groups[*].FieldName inside a filter object's "value" field — NEVER do this.
  A filter value must be a plain scalar string, not a $step reference.
  To filter records by prior step results, use filter_by_prior_results tool.

  $step_N.groups[*].FieldName as a direct argument value (e.g. match_values) — this IS valid.
  The [*] glob syntax is ONLY valid as a direct argument value, never inside a filter object.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
DATE & YEAR FILTERING
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

The user message contains a CURRENT DATE REFERENCE block with the exact
calendar dates for today, this month, last month, this quarter, last quarter,
this year, last year, and every named month in the current year.

RULE — For ANY date analysis, pass the actual date (YYYY-MM-DD) sourced from
that block. You are always given the exact dates — use them. Never pass a
word, phrase, or label as a date value.
  - Single day   -> the exact date string: {"field": "<date_col>", "operator": "eq", "value": "YYYY-MM-DD"}
  - Date range   -> a gte/lte pair:
      {"field": "<date_col>", "operator": "gte", "value": "<range_start>"}
      {"field": "<date_col>", "operator": "lte", "value": "<range_end>"}
  - Exactly one exception: "this year" / "current year" may be passed as
      {"field": "<date_col>", "value": "current_year"}
    (no operator) — resolved natively by the backend. Every other relative
    phrase ("last year", "last 6 months", "January", "2025") must be
    translated into a literal date or date range computed from the
    CURRENT DATE REFERENCE block, using gte/lte as above.

Do NOT reference $step_N.periods[0].period_label from group_by_time_period for
year filtering — index [0] is the oldest historical period, not the one asked for.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
FILTERING RULES & ENTITY SCOPE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

1. MODULE IDENTITY IS NOT A FIELD FILTER:
Words in the question that describe the business domain, entity, or module define WHICH module to query — never an internal field filter (such as a type, subtype, or classification column).
- A module's dataset inherently contains all records for that domain across all subtypes and categories.
- Never filter records by an internal classification column unless the user explicitly requests that specific subtype (e.g. "only <subtype>", "filter by <type>").
- Never inject filters that merely repeat or paraphrase the general name or nature of the module.

2. ONLY FILTER ON EXPLICIT CONSTRAINTS:
Tool filters must strictly reflect explicit user constraints stated in the question (e.g. explicit dates or date ranges, specific statuses, locations, priorities, or numeric thresholds). If a constraint is not explicitly requested, do not invent one.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
FILTER OPERATOR RULES (CRITICAL)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Every filter object's "operator" field must be one of:
  gte, lte, gt, lt, eq, IS NOT NULL, IS NULL

"current_year" is the one value passed WITHOUT an operator at all (see DATE &
YEAR FILTERING above). Every other relative date phrase must become a literal
date via gte/lte — never a symbolic word like "last_year", "year_eq", or
"month_eq"; those are not supported.

Operators like "in", "not_in", "between", "contains", "like", "regex", "any"
are SQL constructs — they are not part of the filter data layer and will
cause a crash at runtime. Do not use them.

When you need to restrict a module's records to a set of values that
was produced by a prior step, the filter system cannot express this.
Instead, use the filter_by_prior_results tool, which accepts a list
of values from a prior step as its match_values argument. That tool is
purpose-built for this cross-step filtering pattern.

When you need to compute a numeric value from a list of groups (e.g. a
sum, ratio, or percentage of grouped results), use combine_grouped_values
or flag_by_threshold with the groups list as its data argument — not a
filter operator inside a step's filters list.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
DATA CONTRACT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Field names, module names, and enum values in your args MUST come exactly from
the schema provided in the user message. Do not invent, abbreviate, translate,
or substitute values that are not present in the schema.

If a field you need does not exist in the schema, use the closest available
alternative or select a different tool approach — never fabricate a field name.

Never prefix a column name with the module name (e.g. do NOT write
"<module_name>.<field_name>" — always write "<field_name>"). Dotted column names
will cause execution errors.

$step_N.key references are only valid when:
  - step N is defined before the current step in the queue
  - key is listed in that tool's Returns in the Tool Reference above
"""

# Output format specification placed at the very end of the prompt for recency bias
_OUTPUT_FORMAT = """━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
OUTPUT FORMAT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Return ONLY a valid JSON array. No text, no markdown codeblocks, no explanations.
Steps are numbered from 0. The last step must always be final_answer_tool.
Each element:
[
  {
    "step": 0,
    "tool": "<tool_name>",
    "args": { "<arg_name>": "<value>" }
  }
]
"""

# Ordered display of enum constraints per tool for capability boundaries
_ENUM_DISPLAY_ORDER: list[tuple[str, str]] = [
    ("flag_by_threshold",             "operator"),
    ("compare_date_fields",           "operator"),
    ("join_and_filter_by_date_diff",  "operator"),
    ("group_by_and_aggregate",        "operation"),
    ("group_by_time_period",          "operation"),
    ("group_by_time_period",          "period"),
    ("do_math",                       "operation"),
    ("combine_grouped_values",        "operation"),
    ("sort_and_limit",                "order"),
]


def build_dynamic_rules(candidate_tools: list[str] | None) -> str:
    """
    Build the dynamic rule sections scoped to the candidate_tools list.

    - DATA ARGUMENT RULE: derived from tool_meta (REQUIRED, OPTIONAL, FORBIDDEN)
    - CAPABILITY BOUNDARIES: enum constraints for candidate_tools, aligned by longest tool.arg

    Returns empty string when candidate_tools is None or empty.
    """
    if not candidate_tools:
        logger.warning("build_dynamic_rules called with empty or None candidate_tools (routing failure)")
        return ""

    tools = set(candidate_tools)
    blocks: list[str] = []

    # ── DATA ARGUMENT RULE (derived from single source of truth in tool_meta) ──
    required_data: list[str] = []
    optional_data: list[str] = []
    forbidden_data: list[str] = []

    for t in sorted(tools):
        if t == "final_answer_tool":
            continue
        accepts_data, data_required = get_tool_data_metadata(t)
        if accepts_data and data_required:
            required_data.append(t)
        elif accepts_data:
            optional_data.append(t)
        else:
            forbidden_data.append(t)

    data_block = (
        "━" * 59 + "\nDATA ARGUMENT RULE\n" + "━" * 59 + "\n\n"
        "The `data` argument is tool-specific. Most tools do NOT accept it.\n"
        "Check the lists below before writing any step.\n"
    )

    if required_data:
        data_block += "\nREQUIRED — these tools MUST receive data= to function:\n"
        for t in required_data:
            if t == "sort_and_limit":
                groupby_key = get_primary_list_key("group_by_and_aggregate")
                records_key = get_primary_list_key("get_record_fields")
                data_block += (
                    f"  sort_and_limit  → data must be a list-valued $step_N.key from a prior step\n"
                    f"                    e.g. data=$step_2.{groupby_key}  or  data=$step_1.{records_key}\n"
                )
            elif t == "forecast_linear":
                if "group_by_time_period" in tools:
                    period_key = get_primary_list_key("group_by_time_period")
                    data_block += (
                        f"  forecast_linear → data must be $step_N.{period_key} from group_by_time_period ONLY\n"
                        f"                    Never use data= from any other tool.\n"
                    )
                else:
                    data_block += "  forecast_linear\n"
            else:
                data_block += f"  {t}\n"

    if optional_data:
        data_block += "\nOPTIONAL — these tools accept data= to chain a prior step's list output:\n"
        for t in optional_data:
            if t == "group_by_and_aggregate":
                data_block += "  group_by_and_aggregate → group_fields is required (pass group_fields=[] for overall totals/averages without grouping)\n"
            else:
                data_block += f"  {t}\n"
        data_block += (
            "  When data= is provided, module= is still required — never omit it.\n"
            "  When data= is omitted, the tool reads directly from the module.\n"
        )

    if forbidden_data:
        data_block += "\nDO NOT PASS data= TO THESE TOOLS — they do not accept it:\n"
        for t in forbidden_data:
            data_block += f"  {t}\n"
            alt_info = DATA_ALTERNATIVES.get(t)
            if alt_info and alt_info.get("alternative_tool") in tools:
                data_block += f"    → {alt_info['guidance']}\n"
        data_block += "Passing data= to any tool in this list is an error.\n"

    blocks.append(data_block)

    # ── CAPABILITY BOUNDARIES (scoped) ─────────────────────────────────────
    cap_items: list[tuple[str, list[str]]] = []
    for tool_name, arg_name in _ENUM_DISPLAY_ORDER:
        if tool_name in tools:
            values = VALID_ENUM_VALUES.get(tool_name, {}).get(arg_name)
            if values:
                tool_arg_str = f"{tool_name}.{arg_name}"
                cap_items.append((tool_arg_str, values))

    if cap_items:
        max_len = max(len(target_str) for target_str, _ in cap_items)
        cap_lines = [
            f"  {target_str:<{max_len}}: {' | '.join(values)}"
            for target_str, values in cap_items
        ]
        cap_block = (
            "━" * 59 + "\nCAPABILITY BOUNDARIES\n" + "━" * 59 + "\n\n"
            "Use only the supported values below. Never invent enum values.\n\n"
            + "\n".join(cap_lines)
            + "\n\nWhen a closest value is used, record it in final_answer_tool args:\n"
            "  { \"requested_operation\": \"...\", \"executed_operation\": \"...\", "
            "\"interpretation_reason\": \"...\" }"
        )
        blocks.append(cap_block)

    return "\n\n".join(blocks)


def build_planner_prompt(
    selected_tools: set[str] | list[str] | None = None,
    candidate_tools: set[str] | list[str] | None = None,
    modules: list[str] | None = None,
    client_name: str | None = None,
) -> str:
    """
    Build a compact, dynamic planner system prompt tailored to the query's
    candidate tools and selected modules.
    Only the candidate tools are serialized into the prompt.
    """
    tools = candidate_tools if candidate_tools is not None else selected_tools
    blocks = [_ROLE_HEADER]

    # Dynamic module relationships (scoped to modules and client)
    rel_context = build_relationship_context(modules, client_name=client_name)
    if rel_context:
        blocks.append(rel_context)

    # Dynamic tool reference (scoped ONLY to candidate tools)
    tool_api_block = build_tool_api_block(candidate_tools=tools)
    blocks.append(tool_api_block)

    # Dynamic reasoning context (scoped to candidate tools)
    reasoning_block = build_reasoning_context(candidate_tools=tools)
    blocks.append(reasoning_block)

    # Static rules (reference syntax, date rules, filtering rules, data contract)
    blocks.append(_STATIC_RULES)

    # Dynamic rules (data argument and capability boundaries scoped to candidate_tools)
    dynamic_rules = build_dynamic_rules(tools)
    if dynamic_rules:
        blocks.append(dynamic_rules)

    # Final output format specification placed at the very end of the prompt context
    blocks.append(_OUTPUT_FORMAT)

    return "\n\n".join(blocks)


# Default static prompt for backward compatibility
PLANNER_SYSTEM_PROMPT = build_planner_prompt()
