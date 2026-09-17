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

from typing import Any, Literal, Optional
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
    "threshold",
    "distribution",
    "percentile",
    "aging",
    "join",
    "cross_module",
    "reliability",
    "scoring",
    "do_math",
]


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
            "FM database modules required to answer this query. "
            "Only populate for 'db_query' intent. "
            "Valid values: assets, bdm, ppm, fa, sb, contracts, employees, location, building, floor, spot. "
            "Leave empty for 'general' and 'web_search' intents."
        )
    )

    execution_mode: Optional[ExecutionMode] = Field(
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
            "chosen only from the controlled vocabulary: retrieve, filter, count, aggregate, "
            "group, sort, rank, compare, calculate, percentage, trend, time_series, forecast, "
            "threshold, distribution, percentile, aging, join, cross_module, reliability, scoring, do_math. "
            "Do NOT mention concrete tool names. Only populate relevant operations for 'db_query'. "
            "Must ALWAYS include 'do_math' for every db_query. "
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

    thought: str = Field(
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
        valid_modules = {
            "assets", "bdm", "ppm", "fa", "sb", "contracts",
            "employees", "location", "building", "floor", "spot"
        }
        result: list[str] = []
        for item in v:
            if isinstance(item, str):
                m = item.strip().lower()
                if m in valid_modules and m not in result:
                    result.append(m)
        return result

    @field_validator("execution_mode", mode="before")
    @classmethod
    def normalize_execution_mode(cls, v: Any) -> Optional[str]:
        if not v:
            return None
        if not isinstance(v, str):
            return None
        v_norm = v.strip().lower().replace("-", "_")
        mode_synonyms = {
            "retrieve": "retrieval",
            "retrieving": "retrieval",
            "aggregate": "aggregation",
            "aggregating": "aggregation",
            "compare": "comparison",
            "comparing": "comparison",
            "rank": "ranking",
            "ranks": "ranking",
            "join": "cross_module",
            "crossmodule": "cross_module",
            "cross_module": "cross_module",
            "time_trend": "time_series",
            "trend": "time_series",
            "forecast": "time_series",
            "forecasting": "time_series",
            "scores": "scoring",
            "score": "scoring",
            "distributions": "distribution",
            "thresholds": "threshold",
            "reliabilities": "reliability",
            "ages": "aging",
            "age": "aging",
        }
        v_norm = mode_synonyms.get(v_norm, v_norm)
        valid_modes = {
            "retrieval", "aggregation", "comparison", "time_series",
            "cross_module", "reliability", "threshold", "distribution",
            "scoring", "ranking", "aging", "mixed",
        }
        if v_norm in valid_modes:
            return v_norm
        return "mixed"

    @field_validator("execution_operations", mode="before")
    @classmethod
    def normalize_execution_operations(cls, v: Any) -> list[str]:
        if not v:
            return []
        if isinstance(v, str):
            v = [v]
        if not isinstance(v, (list, tuple, set)):
            return []

        op_synonyms = {
            "retrieval": "retrieve",
            "retrieving": "retrieve",
            "filtering": "filter",
            "filters": "filter",
            "counting": "count",
            "counts": "count",
            "aggregation": "aggregate",
            "aggregating": "aggregate",
            "grouping": "group",
            "groups": "group",
            "sorting": "sort",
            "ranking": "rank",
            "ranks": "rank",
            "comparison": "compare",
            "comparing": "compare",
            "calculating": "calculate",
            "calculation": "calculate",
            "math": "calculate",
            "arithmetic": "calculate",
            "percent": "percentage",
            "percentages": "percentage",
            "rate": "percentage",
            "trends": "trend",
            "forecasting": "forecast",
            "percentiles": "percentile",
            "joins": "join",
            "crossmodule": "cross_module",
            "cross-module": "cross_module",
            "age": "aging",
            "durations": "calculate",
            "duration": "calculate",
            "do_math": "do_math",
            "domath": "do_math",
        }
        valid_ops = {
            "retrieve", "filter", "count", "aggregate", "group", "sort",
            "rank", "compare", "calculate", "percentage", "trend",
            "time_series", "forecast", "threshold", "distribution",
            "percentile", "aging", "join", "cross_module", "reliability",
            "scoring", "do_math",
        }

        normalized: list[str] = []
        for item in v:
            if not isinstance(item, str):
                continue
            item_norm = item.strip().lower().replace("-", "_")
            item_norm = op_synonyms.get(item_norm, item_norm)
            if item_norm in valid_ops:
                if item_norm not in normalized:
                    normalized.append(item_norm)
        return normalized

    @field_validator("response_format", mode="before")
    @classmethod
    def normalize_response_format(cls, v: Any) -> Optional[str]:
        if not v:
            return None
        if isinstance(v, str):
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
        """
        Contract guarantee:
        For every intent == 'db_query':
          1. Deterministically infer execution_mode if absent or unrecognized.
          2. Deterministically infer execution_operations if absent or empty.
          3. 'do_math' MUST be present in execution_operations.
        For non-db_query intents (general, web_search):
          Preserves current non-db_query behavior.
        """
        if self.intent == "db_query":
            summary_lower = (self.query_summary or "").lower()

            if not self.execution_mode:
                if any(w in summary_lower for w in ("trend", "month", "year", "time", "history", "timeline", "quarter")):
                    self.execution_mode = "time_series"
                elif any(w in summary_lower for w in ("top", "bottom", "most", "least", "highest", "lowest", "rank")):
                    self.execution_mode = "ranking"
                elif any(w in summary_lower for w in ("report", "performance", "overall", "health", "analysis", "audit", "summary")):
                    self.execution_mode = "mixed"
                elif any(w in summary_lower for w in ("how many", "count", "number of", "total", "average", "avg", "mean", "sum")):
                    self.execution_mode = "aggregation"
                elif any(w in summary_lower for w in ("compare", "versus", "vs", "difference")):
                    self.execution_mode = "comparison"
                elif any(w in summary_lower for w in ("mtbf", "mttr", "failure rate", "reliability")):
                    self.execution_mode = "reliability"
                else:
                    self.execution_mode = "retrieval"

            if not self.execution_operations:
                mode_defaults = {
                    "retrieval": ["retrieve", "do_math"],
                    "aggregation": ["aggregate", "count", "do_math"],
                    "comparison": ["compare", "calculate", "do_math"],
                    "time_series": ["time_series", "trend", "count", "do_math"],
                    "ranking": ["count", "sort", "rank", "do_math"],
                    "cross_module": ["cross_module", "join", "filter", "do_math"],
                    "reliability": ["reliability", "calculate", "do_math"],
                    "threshold": ["threshold", "filter", "do_math"],
                    "distribution": ["distribution", "group", "do_math"],
                    "scoring": ["scoring", "rank", "do_math"],
                    "aging": ["aging", "calculate", "do_math"],
                    "mixed": ["retrieve", "count", "aggregate", "group", "compare", "calculate", "percentage", "trend", "do_math"],
                }
                self.execution_operations = list(mode_defaults.get(self.execution_mode, ["retrieve", "do_math"]))

            if "do_math" not in self.execution_operations:
                self.execution_operations.append("do_math")

        return self

