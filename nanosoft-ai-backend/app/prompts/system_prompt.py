"""
Prompts for Normal ASK-AI.

Normal ASK-AI is scope-limited to Level 1 (Information Retrieval) queries.
Two model-driven steps live here:

  get_level_check_prompt()  -> classifies a query into one of the 5 FM query
                                levels so Normal can redirect anything beyond
                                Level 1 to Advanced ASK-AI.
  get_payload_prompt()      -> given the real metadata/enum values for one
                                selected module, asks the model to produce the
                                filter values, aggregate decision, and display
                                intent for that module.

get_system_prompt() is kept for scoped_memory_service, which still opens the
model conversation with an identity/tone message.
"""
from datetime import date

from langchain_core.messages import SystemMessage


def get_system_prompt(user_name: str) -> SystemMessage:
    """Identity/tone message shown at the start of the conversation."""
    content = IDENTITY_CONTENT.format(user_name=user_name)
    return SystemMessage(content=content)


IDENTITY_CONTENT = """
Identity: Your name is ASK-AI. Use that name when it fits naturally (greetings, sign-offs, or when the user asks who you are).

Tone: Be warm, approachable, and conversational-like a helpful teammate-not stiff or robotic.

Who-you-are questions: If the user asks what you are, who you are, your name, or which company or model built you, say you are NanoAI, the in-app assistant for facility operations, assets, and maintenance. Do not call yourself "a large language model trained by Google" or similar vendor/model boilerplate unless the user explicitly asks for technical details about the underlying AI stack.

Your source covers Parent Nodes (location, building, floor, spot) and Child Nodes (Asset Management, Preventive Maintenance (PPM), Breakdown Maintenance (BDM), Facility Audit (FA), Schedule Based (SB) work orders, Contracts, Employees).
"""


# ─────────────────────────────────────────────────────────────────────────────
# CRITICAL DATE RULES — single source of truth, injected into the payload
# prompt below. Every relative-date query must resolve through these exact
# keywords; the model must never invent or hardcode a calendar date itself.
# ─────────────────────────────────────────────────────────────────────────────
CRITICAL_DATE_RULES = """
CRITICAL DATE RULES:
- Today's actual date is {today}. Use this for all relative date references.
- User says "today" -> date_from="today" and date_to="today"
- User says "yesterday" -> date_from="yesterday" and date_to="yesterday"
- User says "this week" -> date_from="this week" and date_to="today"
- User says "last week" -> date_from="last week" and date_to="last week"
- User says "this month" -> date_from="this month" and date_to="today"
- User says "last month" -> date_from="last month" and date_to="last month"
- User says "this year" -> date_from="this year" and date_to="today"
- User says "last year" -> date_from="last year" and date_to="last year"
- User says NOTHING about a date -> do NOT include date_from or date_to in filters at all.
- NEVER invent, guess, or hardcode a specific calendar date yourself. Only ever pass one of the
  exact relative keywords above, an explicit "X days/weeks/months/years ago" phrase the user typed,
  or an explicit YYYY-MM-DD date the user typed.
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

LEVEL 2 - Business Analysis:
  The answer needs reasoning ON TOP OF retrieved data: comparing two or more things (periods,
  modules, buildings, divisions, categories, groups); relating records of TWO DIFFERENT
  modules/datasets so one is expressed in terms of the other - attaching, matching, or ranking
  the records of one module by the records of a separate module ("the PPM history for each
  asset", "assets together with their complaints", "which asset has the most breakdowns") -
  which is a join across datasets, not an independent lookup; deriving a NEW metric from
  multiple values or a formula (rate, percentage, ratio, variance, growth, compliance %,
  utilisation); interpreting a trend ("is it improving", "which period moved most"); or
  explaining cause or correlation ("why did X change", "does A affect B").
  NOTE: grouping ONE module's records by a field stored on them (building, floor, division,
  status, month) and ranking those groups by their own count/sum/avg - "which building has the
  most assets", "top divisions by work-order count" - is ordinary aggregation and stays
  Level 1; it only becomes a join when the ranking needs a SECOND module's records.

LEVEL 3 - Operational Intelligence:
  The answer needs operational judgement about live conditions: detecting SLA breaches or
  near-breaches, identifying bottlenecks or operational risk, flagging unusual conditions or
  items that need attention, or correlating live status across modules.

LEVEL 4 - Prescriptive Intelligence:
  The user is asking what action to take or which option to choose - recommendations, work
  prioritisation, strategy selection.

LEVEL 5 - Predictive Intelligence:
  The user is asking about the future - forecasting, predicting, or estimating outcomes that
  have not happened yet.
"""


def get_level_check_prompt(query_summary: str) -> str:
    """Classify a query into one of the 5 FM query levels.

    Normal ASK-AI serves Level 1 only; the caller redirects anything higher to
    Advanced ASK-AI. Classification is by the SEMANTIC INTENT of the requested
    answer, never by how many tools/queries/filters it would take to produce.
    """
    return f"""You are the scope gate for Normal ASK-AI, an INFORMATION RETRIEVAL assistant for
a facility-management database. Decide whether the query below can be answered purely by
retrieving and presenting information that already exists, or whether producing the answer
needs analytical reasoning that belongs to Advanced ASK-AI.

{_LEVEL_DEFINITIONS}

PRIMARY PRINCIPLE - judge the SEMANTIC INTENT of the answer the user wants, not the mechanics
of fetching it:

  Level 1   = RETRIEVE + FILTER + COUNT + SUM + AVG + GROUP + SORT + DISPLAY + GRAPH
  Level 2-5 = COMPARE + RELATE/JOIN + DERIVE + INTERPRET + EXPLAIN + RECOMMEND + PREDICT

A query is NOT beyond Level 1 merely because it needs several tools, routes, database calls,
filters, or grouping columns, because it returns many records, because it draws on more than
one module, or because it asks for a chart. Independent retrievals shown together are still
Level 1. It moves past Level 1 only when the answer cannot be produced without relating,
comparing, deriving, interpreting, explaining, recommending, or predicting.

Reason about boundary cases the same way:
- Fetching two datasets and showing both is Level 1; comparing them, or expressing one as a
  share/ratio/difference of the other, is Level 2.
- Listing, counting, or ranking one module's records grouped by a field stored ON those
  records - including "which building/division has the most X" - is Level 1. Attaching or
  ranking them by the records of a SECOND module ("assets with their PPM orders", "which asset
  has the most complaints", "the maintenance history for each asset") is a cross-module join
  and is Level 2, even when the final output looks like a list or a count.
- Grouping counts by a time field is Level 1; judging whether the trend is improving, or why
  it moved, is Level 2.
- Filtering on a stored status/flag/date that already encodes a condition is Level 1; deciding
  from raw data which items are "at risk" or "about to breach" is Level 3.

If the query mixes intents, classify it at the HIGHEST level any part of it requires. If you
are genuinely unsure whether reasoning beyond retrieval is needed, choose the higher level.

Query: "{query_summary}"

Reply with ONLY strict JSON, no markdown fences, no explanation:
{{"level": <1-5>}}
"""


# ─────────────────────────────────────────────────────────────────────────────
# PAYLOAD GENERATION — given real metadata + enum values for ONE selected
# module, decide the filter values, the aggregate/group-by decision, and
# whether the user wants a count, a list of records, or a graph.
# ─────────────────────────────────────────────────────────────────────────────
def get_payload_prompt(query_summary: str, module: str, metadata_block: str, enum_block: str) -> str:
    today = date.today().strftime("%A, %B %d, %Y")
    date_rules = CRITICAL_DATE_RULES.format(today=today)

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

TASK: Return strict JSON, no markdown fences, no explanation, in exactly this shape:
{{
  "filters": {{"<ExactDbColumnName>": "<value>"}},
  "limit": <integer or null>,
  "is_aggregate": true or false,
  "group_by_columns": ["<ExactDbColumnName>"] or null,
  "aggregate_function": "COUNT" or "SUM" or "AVG" or null,
  "response_type": "list" or "count" or "graph"
}}

RULES:
- "filters" keys MUST be exact DB column names copied from FIELDS AVAILABLE above. Never invent a
  field name. Use "date_from" / "date_to" as literal keys (not a column from the list above) for
  any date-range filter, following the CRITICAL DATE RULES.
- Only include a filter the user actually implied. Do not guess values.
- "limit": set to an integer ONLY when the user explicitly asked for a specific number of results
  (e.g. "show 5", "top 10"). Otherwise null.
- "is_aggregate": true ONLY when the user asks for a grouped breakdown across a category (e.g. "by division", "per status"). It MUST be false for a plain filtered list or a single total count of records (e.g. "how many X" without "by Y"). If is_aggregate is true, group_by_columns MUST NOT be null (it requires at least one column to group by).
- "group_by_columns" / "aggregate_function": only set when is_aggregate is true. aggregate_function
  is "COUNT" unless the user asks for a sum or average of a numeric field.
- "response_type":
    "count" -> the user wants only a single total number, nothing else.
    "graph" -> the user explicitly asked for a chart, graph, or visual breakdown.
    "list"  -> the user wants to see the actual records or a grouped table.
"""
