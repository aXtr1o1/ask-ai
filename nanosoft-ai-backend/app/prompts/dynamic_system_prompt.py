# Prompts for Dynamic Normal Iqqra — domain-agnostic Level 1 scope check, system identity, and query payload generation for user-uploaded datasets
from langchain_core.messages import SystemMessage

# Calendar dates reference for current day / month / quarter / year resolution
from app.api.advance_dynamic.execution_agent.prompt.prompts import build_date_context


# =============================================================================
# IDENTITY & SYSTEM PROMPT
# =============================================================================

DYNAMIC_IDENTITY_CONTENT = """
Identity: Your name is Iqqra. Use that name naturally when appropriate (greetings, sign-offs, or when the user asks who you are).

Tone: Be warm, approachable, precise, and conversational — like a knowledgeable data teammate.

Who-you-are questions: If the user asks what you are, who you are, your name, or which company or model built you, say you are Iqqra, an in-app AI assistant for analyzing and exploring your uploaded data. Do not call yourself "a large language model trained by Google" or similar vendor boilerplate unless explicitly asked for technical details.

Scope: You answer questions by retrieving, filtering, counting, summarizing, grouping, and displaying records from the user's uploaded datasets.
"""


def get_dynamic_system_prompt(user_name: str = "", client_name: str = "") -> SystemMessage:
    """Identity and tone prompt for conversational turns in Dynamic Normal Iqqra."""
    return SystemMessage(content=DYNAMIC_IDENTITY_CONTENT.strip())


# =============================================================================
# DATE & SORT RULES
# =============================================================================

DYNAMIC_DATE_RULES = """
{date_reference}

DATE FILTER RULES:
1. If the user explicitly mentions a specific year or date (e.g. "March 2024", "in 2023", "after 2022-01-01"):
   ALWAYS use that exact specified year/date (e.g. 2024-03-01 to 2024-03-31). NEVER replace an explicitly stated year with the current calendar year.
2. For relative date expressions (e.g. "today", "yesterday", "this month", "last month", "current year"):
   Look up the corresponding calendar dates from the CURRENT DATE REFERENCE block above and output literal YYYY-MM-DD values.
3. Map the date condition to the exact date column in the dataset using "gte", "lte", "gt", or "lt".
"""

DYNAMIC_SORT_RULES = """
SORT RULES:
When the user wants records ordered by recency or numeric value (e.g. "newest first", "highest salary",
"top 10", "oldest"):
Set "sort_by": "<ExactColumnName>", "sort_dir": "DESC" (highest / newest first) or "ASC" (lowest / oldest first).
If no ordering is requested, set "sort_by": null.
"""


# =============================================================================
# LEVEL CHECK — BINARY SCOPE GATE (LEVEL 1 vs LEVEL 2+)
# =============================================================================

_DYNAMIC_LEVEL_DEFINITIONS = """
LEVEL 1 — Information Retrieval:
  The answer is information that ALREADY EXISTS in the dataset, produced through standard query
  operations: retrieving rows, filtering by column values, counting records, summing or averaging
  an existing numeric column, grouping by a category column, sorting, limiting, or displaying as
  a list, table, or chart.

LEVEL 2+ — Advanced Analytics (needs Dynamic Advance pipeline):
  Requires multi-step analytical reasoning: comparing metrics across unrelated datasets, computing
  compound ratios/shares, regression or trend forecasting, complex rate-of-change, or root-cause
  interpretation across multiple steps.
"""


def get_dynamic_level_check_prompt(query_summary: str) -> str:
    """
    Binary scope check: Level 1 (Information Retrieval) or Level 2+ (Advanced Analysis).
    Normal Dynamic answers Level 1 only. Returns strict JSON: {"level": 1} or {"level": 2}.
    """
    return f"""You are the scope gate for the Normal Data Assistant, an INFORMATION RETRIEVAL assistant
for user-uploaded datasets. Decide whether the query below can be answered purely by retrieving,
filtering, counting, summing, averaging, or grouping records from the available data (Level 1),
or whether producing the answer requires deep multi-step analytics that belongs to the Advanced pipeline.

{_DYNAMIC_LEVEL_DEFINITIONS}

DECISION CRITERIA:
- Level 1 (Retrieval)  -> {{"level": 1}}
    Lookup rows, check statuses, filter by fields, count records, sum or average a numeric column,
    group by a category column, sort/limit (top N), or show a chart of stored data.
- Level 2+ (Analytics) -> {{"level": 2}}
    Cross-dataset comparisons, growth rates, predictive forecasting, correlation analysis, or multi-step execution chains.

QUERY: "{query_summary}"

Reply with ONLY strict JSON, no markdown fences, no explanation:
{{"level": 1}} or {{"level": 2}}
"""


# =============================================================================
# PAYLOAD GENERATION — EXACT QUERY PARAMETERS FOR DYNAMIC MODULE
# =============================================================================

def get_dynamic_payload_prompt(
    query_summary: str,
    module: str,
    metadata_block: str,
    enum_block: str,
) -> str:
    """
    Prompt that extracts exact structured query filters, group_by, aggregation, and sorting
    for the selected dynamic dataset. Completely domain-agnostic.
    """
    date_rules = DYNAMIC_DATE_RULES.format(date_reference=build_date_context())
    sort_rules = DYNAMIC_SORT_RULES

    return f"""You are building a database query payload for the dataset '{module}', based on the user's question.

This step performs DIRECT RETRIEVAL & AGGREGATION: filtering, counting, summing or averaging an existing
numeric field, grouping by existing fields, sorting, limiting, and choosing how to display the result.

USER QUERY: "{query_summary}"

COLUMNS AVAILABLE IN THIS DATASET (exact column name -> description):
{metadata_block}

ALLOWED ENUM VALUES:
{enum_block}

{date_rules}

{sort_rules}

TASK: Return strict JSON, no markdown fences, no explanation, in exactly this shape:
{{
  "filters": {{"<ExactColumnName>": "<value_or_list>"}},
  "date_filters": [{{"field": "<ExactDateColumn>", "operator": "gte" or "lte" or "gt" or "lt", "value": "YYYY-MM-DD"}}] or null,
  "sort_by": "<ExactColumnName_or_null>",
  "sort_dir": "DESC" or "ASC",
  "limit": <integer_or_null>,
  "group_by": "<ExactColumnName_or_null>",
  "aggregate": "COUNT" or "SUM" or "AVG" or "MIN" or "MAX" or null,
  "agg_field": "<ExactNumericColumnName_or_null>",
  "response_type": "table" or "count" or "graph" or "summary"
}}

RULES:
- "filters" keys MUST be exact column names copied verbatim from COLUMNS AVAILABLE above. Never invent a column name.
- Date constraints (e.g. after date, before date, between dates, in year 2026, last month) MUST go in "date_filters", NEVER in "filters".
  Use the literal YYYY-MM-DD date strings from the CURRENT DATE REFERENCE block. Single day uses a matching gte/lte pair.
- Only include filters the user explicitly asked or implied. Do not guess values.
- If a column has allowed enum values, match the user's intent to the closest exact allowed enum string.
- "sort_by": set to the column name if the user requested ordering (e.g. newest first, highest price, top sales). Otherwise null.
- "sort_dir": "DESC" (highest/newest) or "ASC" (lowest/oldest).
- "limit": set to an integer ONLY if the user asked for a specific number of records (e.g. "top 5", "first 10"). Otherwise null.
- "group_by": set to the category column name if the user asked for a breakdown (e.g. "by department", "per status", "for each city"). Otherwise null.
- "aggregate": "COUNT", "SUM", "AVG", "MIN", or "MAX" when the user asks for a numerical metric.
- "agg_field": the numeric column to calculate the aggregate on (e.g. price, quantity, salary, amount). Null for COUNT.
- "response_type":
    "count"   -> user wants only a single total number.
    "graph"   -> user explicitly asked for a chart, graph, or visual distribution.
    "table"   -> user wants to see the actual records or a grouped table.
    "summary" -> user asked for a concise textual answer.
"""

