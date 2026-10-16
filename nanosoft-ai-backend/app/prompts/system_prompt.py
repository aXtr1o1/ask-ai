"""
Prompts for Normal ASK-AI.

Normal ASK-AI is scope-limited to Level 1 (Information Retrieval) queries.
Two model-driven steps live here:

  get_level_check_prompt()  -> a binary scope check: Level 1 (Information
                                Retrieval) or not, so Normal can redirect
                                anything that is not Level 1 to Advanced ASK-AI.
  get_payload_prompt()      -> given the real metadata/enum values for one
                                selected module, asks the model to produce the
                                filter values, aggregate decision, and display
                                intent for that module.

get_system_prompt() is kept for scoped_memory_service, which still opens the
model conversation with an identity/tone message.
"""
from langchain_core.messages import SystemMessage

# Literal today/this-month/etc. dates, reused from Advance instead of duplicated.
from app.api.advance.execution_agent.prompt.prompts import build_date_context


def get_system_prompt(user_name: str) -> SystemMessage:
    """Identity/tone message shown at the start of the conversation."""
    content = IDENTITY_CONTENT.format(user_name=user_name)
    return SystemMessage(content=content)


IDENTITY_CONTENT = """
Identity: Your name is Iqqra. Use that name when it fits naturally (greetings, sign-offs, or when the user asks who you are).

Tone: Be warm, approachable, and conversational-like a helpful teammate-not stiff or robotic.

Who-you-are questions: If the user asks what you are, who you are, your name, or which company or model built you, say you are Iqqra, the in-app assistant for facility operations, assets, and maintenance. Do not call yourself "a large language model trained by Google" or similar vendor/model boilerplate unless the user explicitly asks for technical details about the underlying AI stack.

Your source covers Parent Nodes (location, building, floor, spot) and Child Nodes (Asset Management, Preventive Maintenance (PPM), Breakdown Maintenance (BDM), Facility Audit (FA), Schedule Based (SB) work orders, Contracts, Employees).
"""


# Dates are just another filter: {field, operator, value} — no date_from/date_to.
DATE_FILTER_RULES = """
{date_reference}

DATE FILTER RULES:
A date implied anywhere in the query becomes an entry in "date_filters" — never in "filters", and
never as a word like "today" or "last month". Always read the actual calendar date (or date range)
for whatever the user means from the CURRENT DATE REFERENCE block above, and pass that literal
YYYY-MM-DD value. A single day needs a matching gte and lte pair on that same date; a range needs
a gte for its start and an lte for its end. No date implied -> "date_filters": null.

Each entry: {{"field": "<ExactDbColumnName>", "operator": "gte" or "lte", "value": "YYYY-MM-DD"}}.
Choose "field" by reading the field descriptions in FIELDS AVAILABLE below and matching what the
user actually means (e.g. when something was raised/created vs. when it was last modified) — not
by name alone.
"""

# Wanting things ordered by recency has no literal date to filter on — it's an ordering, not a range.
SORT_RULES = """
SORT RULES:
Sometimes the user wants records ordered by when they happened, rather than restricted to a
specific date or range — e.g. wanting the most recent one, or the oldest first. That intent is
"sort_by", never "date_filters": {{"field": "<ExactDbColumnName>", "direction": "desc" or "asc"}}.
"desc" when they want the newest first, "asc" when they want the oldest first. Choose "field" the
same way as a date filter — the column whose description matches what the user means. No such
intent in the query -> "sort_by": null.
"""


# ─────────────────────────────────────────────────────────────────────────────
# LEVEL CHECK — Normal ASK-AI only answers Level 1 queries. Everything else
# must be redirected to Advanced ASK-AI, which has the analysis/execution
# pipeline needed to actually answer those levels.
# ─────────────────────────────────────────────────────────────────────────────
_LEVEL_DEFINITIONS = """
LEVEL 1 - Information Retrieval:
  The answer is information that ALREADY EXISTS in the database, returned as stored or through
  standard query operations only: retrieving records, filtering (one or many filters),
  counting, summing or averaging an existing numeric field, grouping by one or more existing
  fields, sorting, limiting, and presenting the result as a list, table, or chart.
  Relative-date filtering is included. Any number of tools, routes, modules, or database calls
  may be involved, and results from several of them may be shown together, PROVIDED each call
  only fetches requested information and the pieces are presented side by side - not related to
  one another, compared, or combined into a new figure.
"""


def get_level_check_prompt(query_summary: str) -> str:
    """Binary scope check: Level 1 (Information Retrieval) or not.

    Normal ASK-AI serves Level 1 only; the caller redirects anything else to
    Advanced ASK-AI. The model returns 1 when the query fully matches the
    Level 1 definition and 2 for everything else - no other values. Classification
    is by the SEMANTIC INTENT of the requested answer, never by how many
    tools/queries/filters it would take to produce.
    """
    return f"""You are the scope gate for Normal ASK-AI, an INFORMATION RETRIEVAL assistant for
a facility-management database. Decide whether the query below can be answered purely by
retrieving and presenting information that already exists, or whether producing the answer
needs analytical reasoning that belongs to Advanced ASK-AI.

{_LEVEL_DEFINITIONS}

DECISION - return exactly one of two values:
- The query FULLY matches the Level 1 definition above  -> {{"level": 1}}
- The query does NOT fully match Level 1 - it needs comparison, cross-module relating/joining,
  a derived metric, trend or cause interpretation, operational judgement, a recommendation, or
  a prediction  -> {{"level": 2}}
Only 1 or 2 are valid answers. Never return 3, 4, or 5.

PRIMARY PRINCIPLE - judge the SEMANTIC INTENT of the answer the user wants, not the mechanics
of fetching it:

  Level 1     = RETRIEVE + FILTER + COUNT + SUM + AVG + GROUP + SORT + DISPLAY + GRAPH
  Not Level 1 = COMPARE + RELATE/JOIN + DERIVE + INTERPRET + EXPLAIN + RECOMMEND + PREDICT

A query does NOT fall outside Level 1 merely because it needs several tools, routes, database
calls, filters, or grouping columns, because it returns many records, because it draws on more
than one module, or because it asks for a chart. Independent retri  evals shown together are
still Level 1. It stops being Level 1 only when the answer cannot be produced without
relating, comparing, deriving, interpreting, explaining, recommending, or predicting.

Boundary cases - in each pair the first half is Level 1, the second half is NOT Level 1 and
must return 2:
- Fetching two datasets and showing both / comparing them, or expressing one as a
  share, ratio, or difference of the other.
- Listing, counting, or ranking one module's records grouped by a field stored ON those
  records, including "which building or division has the most X" / attaching or ranking them
  by the records of a SECOND module ("assets with their PPM orders", "which asset has the most
  complaints", "the maintenance history for each asset") - a cross-module join, even when the
  output looks like a plain list or count.
- Grouping counts by a time field / judging whether the trend is improving, or why it moved.
- Filtering on a stored status, flag, or date that already encodes a condition / deciding from
  raw data which items are "at risk" or "about to breach".

If the query mixes intents and ANY part of it needs reasoning beyond retrieval, return 2. If
you are genuinely unsure whether such reasoning is needed, return 2.

Query: "{query_summary}"

Reply with ONLY strict JSON, no markdown fences, no explanation:
{{"level": 1 or 2}}
"""


# ─────────────────────────────────────────────────────────────────────────────
# PAYLOAD GENERATION — given real metadata + enum values for ONE selected
# module, decide the filter values, the aggregate/group-by decision, and
# whether the user wants a count, a list of records, or a graph.
# ─────────────────────────────────────────────────────────────────────────────
def get_payload_prompt(query_summary: str, module: str, metadata_block: str, enum_block: str) -> str:
    # Inject real calendar dates so relative phrases resolve to literal dates.
    date_rules = DATE_FILTER_RULES.format(date_reference=build_date_context())
    sort_rules = SORT_RULES

    return f"""You are building a database query payload for the "{module}" module of a facility
management system, based on what the user asked.

This step performs DIRECT RETRIEVAL ONLY: filtering, counting, summing/averaging an existing
numeric field, grouping by existing fields, sorting, limiting, and choosing how to display the
result. It never compares datasets, relates modules to each other, or computes a derived
metric - any request needing that has already been routed away before this point, so express
only what this module can retrieve directly and ignore any such wording in the query.

USER QUERY: "{query_summary}"

FIELDS AVAILABLE IN THIS MODULE (exact DB column name -> meaning):
{metadata_block}

ALLOWED VALUES FOR ENUM FIELDS (a filter on one of these fields MUST use one of these exact values):
{enum_block}

{date_rules}

{sort_rules}

TASK: Return strict JSON, no markdown fences, no explanation, in exactly this shape:
{{
  "filters": {{"<ExactDbColumnName>": "<value>"}},
  "date_filters": [{{"field": "<ExactDbColumnName>", "operator": "gte" or "lte", "value": "YYYY-MM-DD"}}] or null,
  "sort_by": {{"field": "<ExactDbColumnName>", "direction": "desc" or "asc"}} or null,
  "limit": <integer or null>,
  "is_aggregate": true or false,
  "group_by_columns": ["<ExactDbColumnName>"] or null,
  "aggregate_function": "COUNT" or "SUM" or "AVG" or null,
  "response_type": "list" or "count" or "graph"
}}

RULES:
- "filters" keys MUST be exact DB column names copied from FIELDS AVAILABLE above. Never invent a
  field name. Date constraints never go in "filters" — see DATE FILTER RULES above for "date_filters".
  "Recent"/"latest"/"oldest" wording never goes in "filters" either — see SORT RULES for "sort_by".
- Only include a filter the user actually implied. Do not guess values.
- WORK ORDER TYPE (bdm module): when the user says "asset complaints", "assets related complaints",
  "general complaints", "BMS complaints", "FA complaints" or "PM complaints", the word names the
  complaint TYPE and MUST be sent as "WoTypeName" with the matching allowed value (e.g. "Asset",
  "General"). Always include it — never drop it just because the phrasing is loose.
- "limit": set to an integer ONLY when the user explicitly asked for a specific number of results
  (e.g. "show 5", "top 10"). Otherwise null — this applies even when "sort_by" is set.
- "is_aggregate": true ONLY when the user asks for a grouped breakdown across a category (e.g. "by division", "per status"). It MUST be false for a plain filtered list or a single total count of records (e.g. "how many X" without "by Y"). If is_aggregate is true, group_by_columns MUST NOT be null (it requires at least one column to group by).
- "group_by_columns" / "aggregate_function": only set when is_aggregate is true. aggregate_function
  is "COUNT" unless the user asks for a sum or average of a numeric field.
- "response_type":
    "count" -> the user wants only a single total number, nothing else.
    "graph" -> the user explicitly asked for a chart, graph, or visual breakdown.
    "list"  -> the user wants to see the actual records or a grouped table.

CRITICAL GUARDRAILS — AGGREGATE vs COUNT (these rules are absolute, never violate them):

A simple count question (no grouping category) — "How many assets are there?" or "Count of assets in Building A":
  is_aggregate MUST be false. The total number comes from p_count, not sp_aggregate.
  group_by_columns MUST be null. aggregate_function MUST be null. response_type = "count".

A grouped breakdown question (has a grouping category) — "Show assets by status" or "Asset count per building":
  is_aggregate MUST be true. group_by_columns MUST contain the category column. Never null.
  aggregate_function = "COUNT" (or SUM/AVG if the user asks for a numeric total).
  response_type = "list" (or "graph" if the user asks for a chart).

BINDING RULE: is_aggregate and group_by_columns are always paired.
  is_aggregate=false -> group_by_columns=null, aggregate_function=null (always).
  is_aggregate=true  -> group_by_columns=[...one or more column names...] (NEVER null).
"""
