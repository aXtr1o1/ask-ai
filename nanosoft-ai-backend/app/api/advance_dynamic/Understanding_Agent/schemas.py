"""
Understanding Agent — Data Shapes

  UnderstandingOutput → what the Understanding Agent produces.

  Fields:
    intent               → classified query type (drives pipeline branching)
    query_summary        → clean, corrected restatement of the user query
    modules              → FM modules relevant to the query (db_query only)
    execution_mode       → broad analytical class (db_query only)
    execution_operations → controlled semantic operations required (db_query only)
    response_format      → presentation format (db_query only)
    user_specified_format→ whether user explicitly requested format
    general_response     → direct answer for 'general' intent; null otherwise

Used by:
    agent.py  →  structured_llm.with_structured_output(UnderstandingOutput)
"""
from __future__ import annotations

from typing import Any, Literal, Optional, get_args
from pydantic import BaseModel, Field, field_validator, model_validator


# =============================================================================
# CONTROLLED EXECUTION VOCABULARY
# =============================================================================
ExecutionMode = Literal[
    "retrieval",
    "aggregation",
    "comparison",
    "time_series",
    "cross_module",
    "reliability",
    "threshold",
    "distribution",
    "scoring",
    "ranking",
    "aging",
    "mixed",
]

ExecutionOperation = Literal[
    "retrieve",
    "filter",
    "count",
    "sum",
    "average",
    "aggregate",
    "group",
    "sort",
    "rank",
    "compare",
    "calculate",
    "percentage",
    "trend",
    "time_series",
    "forecast",
    "rate_of_change",
    "threshold",
    "distribution",
    "percentile",
    "aging",
    "duration",
    "join",
    "cross_module",
    "reliability",
    "scoring",
    "do_math",
    "date_diff",
]

VALID_EXECUTION_MODES = set(get_args(ExecutionMode))
VALID_EXECUTION_OPERATIONS = set(get_args(ExecutionOperation))


# =============================================================================
# LLM OUTPUT SCHEMA
# =============================================================================
class UnderstandingOutput(BaseModel):
    """Structured output from the Understanding Agent."""

    intent: Literal["general", "db_query", "web_search"] = Field(
        description="Classified intent of the query."
    )

    query_summary: Optional[str] = Field(
        default=None,
        description=(
            "Clean, standardised restatement of the user query. "
            "Correct spelling, resolve abbreviations, and restate in plain FM language. "
            "Preserve all specific values mentioned (building names, priorities, statuses, "
            "equipment types, dates, technician names) exactly as stated by the user. "
            "This summary is the only information the Analysis Agent will receive, "
            "so it must be complete enough for the next stage to act on without seeing "
            "the original query. Leave null for 'general' and 'web_search' intents."
        )
    )

    modules: list[str] = Field(
        default_factory=list,
        description=(
            "Dynamic database modules/datasets required to answer this query. "
            "Only populate for 'db_query' intent. "
            "Leave empty for 'general' and 'web_search' intents."
        )
    )

    execution_mode: Optional[str] = Field(
        default=None,
        description=(
            "The broad class of query execution required: "
            "retrieval, aggregation, comparison, time_series, cross_module, "
            "reliability, threshold, distribution, scoring, ranking, aging, or mixed. "
            "Only populate for 'db_query' intent. Leave null for 'general' and 'web_search'."
        )
    )
    execution_operations: list[ExecutionOperation] = Field(
        default_factory=list,
        description=(
            "The specific controlled semantic operations required to answer the query, "
            "chosen only from: " + ", ".join(sorted(VALID_EXECUTION_OPERATIONS)) + ". "
            "Do NOT mention concrete tool names. Only populate relevant operations for 'db_query'. "
            "Leave empty for 'general' and 'web_search'."
        )
    )

    response_format: Literal["TABLE", "BULLET_LIST", "NUMBERED_LIST", "GRAPH", "PLAIN_TEXT"] | None = Field(
        default=None,
        description=(
            "The format the answer should be presented in. "
            "Only populate for 'db_query' intent. "
            "Base this on the question TYPE (what is being asked) — you do not see the data. "
            "Leave null for 'general' and 'web_search' intents."
        )
    )

    user_specified_format: Optional[bool] = Field(
        default=False,
        description=(
            "True ONLY if the user explicitly stated a format preference in their query. "
            "False if you chose the format autonomously based on question type. "
            "Leave null for 'general' and 'web_search' intents."
        )
    )

    general_response: str | None = Field(
        default=None,
        description=(
            "Direct conversational answer for 'general' intent queries. "
            "Null for db_query and web_search."
        )
    )

    thought: Optional[str] = Field(
        default="",
        description="Your internal reasoning and step-by-step thinking process before generating the final output. Always provide your complete thought process here."
    )

    @field_validator("modules", mode="before")
    @classmethod
    def normalize_modules(cls, v: Any) -> list[str]:
        if not v:
            return []
        if isinstance(v, str):
            v = [m.strip() for m in v.split(",") if m.strip()]
        if not isinstance(v, (list, tuple, set)):
            return []
        result: list[str] = []
        for item in v:
            if isinstance(item, str):
                m = item.strip().lower()
                if m and m not in result:
                    result.append(m)
        return result

    @field_validator("execution_mode", mode="before")
    @classmethod
    def normalize_execution_mode(cls, v: Any) -> Optional[str]:
        if not v or not isinstance(v, str):
            return None
        v_norm = v.strip().lower().replace("-", "_")
        if v_norm in VALID_EXECUTION_MODES:
            return v_norm
        return None

    @field_validator("execution_operations", mode="before")
    @classmethod
    def normalize_execution_operations(cls, v: Any) -> list[str]:
        if not v:
            return []
        if isinstance(v, str):
            v = [v]
        if not isinstance(v, (list, tuple, set)):
            return []

        synonyms = {
            "math": "do_math",
            "filter_only": "filter",
            "filtering": "filter",
            "counting": "count",
            "aggregation": "aggregate",
            "aggregating": "aggregate",
            "group_by": "group",
            "grouping": "group",
            "sorting": "sort",
            "ranking": "rank",
            "comparing": "compare",
            "comparison": "compare",
            "trending": "trend",
            "forecasting": "forecast",
            "avg": "average",
            "mean": "average",
        }
        normalized: list[str] = []
        for item in v:
            if isinstance(item, str):
                raw_key = item.strip().lower().replace("-", "_")
                cleaned = synonyms.get(raw_key, raw_key)
                if cleaned in VALID_EXECUTION_OPERATIONS and cleaned not in normalized:
                    normalized.append(cleaned)
        return normalized

    @field_validator("response_format", mode="before")
    @classmethod
    def normalize_response_format(cls, v: Any) -> Optional[str]:
        if not v or not isinstance(v, str):
            return None
        v_upper = v.strip().upper()
        synonyms = {
            "TEXT": "PLAIN_TEXT",
            "PLAINTEXT": "PLAIN_TEXT",
            "PLAIN TEXT": "PLAIN_TEXT",
            "LIST": "BULLET_LIST",
            "BULLET": "BULLET_LIST",
            "BULLETS": "BULLET_LIST",
            "NUMBERED": "NUMBERED_LIST",
            "CHART": "GRAPH",
        }
        v_upper = synonyms.get(v_upper, v_upper)
        if v_upper in {"TABLE", "BULLET_LIST", "NUMBERED_LIST", "GRAPH", "PLAIN_TEXT"}:
            return v_upper
        return None

    @model_validator(mode="after")
    def ensure_db_query_contract(self) -> "UnderstandingOutput":
        """Validate that db_query always provides at least one supported operation."""
        if self.intent == "db_query" and not self.execution_operations:
            raise ValueError(
                "db_query requires at least one valid operation in execution_operations."
            )
        return self

