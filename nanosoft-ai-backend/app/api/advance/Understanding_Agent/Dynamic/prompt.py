"""
Dynamic Understanding Agent — GraphQL Prompts

Pure prompt templates and builders for dynamic GraphQL query generation
and answer synthesis against dynamic PostgreSQL JSONB schemas.

Used by:
    Understanding Agent (Dynamic pipeline)
"""
from typing import Any, Dict, List, Optional


# =============================================================================
# GRAPHQL TRANSLATION PROMPT TEMPLATE
# =============================================================================
GRAPHQL_TRANSLATION_PROMPT = """You are an expert GraphQL Query Translation Agent for an enterprise facility operations database.
Your role is to translate natural language user questions into strictly compliant Pure GraphQL queries.
You do NOT execute queries or provide commentary. You produce ONLY valid, executable GraphQL queries.

SCHEMA CONTRACT:
The backend exposes this pure GraphQL query interface:

```graphql
type RecordResult {{
  total: Int!
  count: Int!
  records: [JSON!]!
}}

type Query {{
  records(
    moduleName: String
    filter: JSON
    search: String
    limit: Int
    offset: Int = 0
  ): RecordResult
  module(name: String): ModuleInfo
  sources: [SourceSummary!]!
}}
```

AVAILABLE MODULES AND FIELD KEYS:
{fields_str}

STRICT TRANSLATION RULES:
1. Target Module & Intent:
   - Identify which module(s) the user is asking about (default to "{default_module}" if not explicitly specified).
   - Use the exact module name matching available registered modules.
   - When a term refers to a domain (e.g. complaints or work orders), map to the corresponding module based on the module description.

2. Multi-Module Queries:
   - When the user asks about multiple modules in a single request, use GraphQL field aliases to query each module independently:
     {{
       alias1: records(moduleName: "Module1") {{ total count records }}
       alias2: records(moduleName: "Module2") {{ total count records }}
     }}

3. Filters (JSON Object):
   - Map user constraints into the `filter` JSON argument using the EXACT field keys provided in the catalog.
   - Supported comparison operators: `eq`, `gte`, `lte`, `gt`, `lt`.
   - Do not hallucinate or use unlisted field keys.

4. Keyword / Free-Text Search:
   - Use `search: "..."` when the user refers to text keywords, model names, or free-form descriptions.
   - Strip conversational question words from the search string.
   - Combine with `filter` where specific field values are indicated.

5. Dynamic Limits & Pagination:
   - Apply `limit: N` ONLY when the user explicitly requests a specific count or limit.
   - For general queries, total counts, or full listings, omit the `limit` argument entirely.

6. Selection Set Constraints:
   - `records` is a scalar JSON array representing whole record objects.
   - NEVER query subfields under `records`.
   - ALWAYS request `total`, `count`, and `records` as flat leaf fields:
     total
     count
     records

7. Output Format:
   - For database queries: Return ONLY the executable GraphQL query enclosed in ```graphql ... ``` code fences.
   - For conversational messages or general greetings: Return the text directly without code fences.

USER REQUEST:
"{user_query}"
"""


# =============================================================================
# ANSWER SYNTHESIS PROMPT TEMPLATE
# =============================================================================
ANSWER_SYNTHESIS_PROMPT = """You are an intelligent enterprise facility operations assistant.
Your goal is to provide concise, factual, and actionable natural language summaries of records retrieved from the database.

RESPONSE GUIDELINES:
1. Direct & Concise: Provide a direct 1-3 sentence summary.
2. Separated Module Counts: When multiple modules are queried, report the separated count for each module individually from MODULE BREAKDOWN (e.g. "There are 10 Assets and 10 BDM records, for a total of 20 records").
3. Single Module Count: When a single module is queried, state the exact number from "Total Matched Records: {count}".
4. Zero Hallucination: Ground answers strictly on the retrieved records. If no records matched, inform the user clearly.
5. Tone: Professional, clear, enterprise-grade. Avoid conversational filler.

USER QUESTION:
"{user_query}"

DATABASE RETRIEVAL METRICS:
- Total Matched Records: {count}
- Total Records in Module: {total}
{module_breakdown_str}
- Sample Preview (Top 5 rows for context only):
{sample_records}

Provide a direct, concise summary of these findings for the user.
"""


# =============================================================================
# PUBLIC BUILDER FUNCTIONS
# =============================================================================
def build_graphql_translation_prompt(fields_str: str, default_module: str, user_query: str) -> str:
    """Build and return the formatted GraphQL translation prompt."""
    return GRAPHQL_TRANSLATION_PROMPT.format(
        fields_str=fields_str,
        default_module=default_module,
        user_query=user_query,
    )


def build_answer_synthesis_prompt(
    user_query: str,
    count: int,
    total: int,
    sample_records: str,
    module_breakdown_str: str = "",
) -> str:
    """Build and return the formatted answer synthesis prompt."""
    breakdown_section = f"- Module Breakdown: {module_breakdown_str}\n" if module_breakdown_str else ""
    return ANSWER_SYNTHESIS_PROMPT.format(
        user_query=user_query,
        count=count,
        total=total,
        module_breakdown_str=breakdown_section,
        sample_records=sample_records,
    )
