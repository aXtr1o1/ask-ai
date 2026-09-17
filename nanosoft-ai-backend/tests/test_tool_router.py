"""
Comprehensive tests for Semantic Tool Routing Pipeline:
1. Understanding Agent Schemas & Validators (ExecutionMode, ExecutionOperation, do_math enforcement)
2. Deterministic Tool Router (Capability mapping, hard constraints, lean retrieval, determinism, deduplication, bounded fallback)
3. Execution Planner Prompt Scoping & Token Reduction
4. Queue Validator Enforcement against Candidate Tools
"""

from typing import get_args
import pytest

from app.api.advance.Understanding_Agent.schemas import (
    UnderstandingOutput,
    ExecutionMode,
    ExecutionOperation,
)
from app.api.advance.execution_agent.prompt.tool_router import (
    route_tools,
    ALL_TOOLS,
    TOOL_CAPABILITIES,
    CROSS_MODULE_TOOLS,
    DATE_DEPENDENT_TOOLS,
    NUMERIC_DEPENDENT_TOOLS,
    has_date_capability,
    has_numeric_capability,
)
from app.api.advance.execution_agent.prompt.prompts import (
    build_planner_prompt,
    PLANNER_SYSTEM_PROMPT,
)
from app.api.advance.execution_agent.prompt.context import build_relationship_context
from app.api.advance.execution_agent.agent.agent import _validate_queue


# =============================================================================
# 1. Understanding Agent Schemas & Intent Tests
# =============================================================================
class TestUnderstandingAgentRoutingSchemas:
    """Test suite for Understanding Agent schemas, modes, operations, and validators."""

    def test_execution_mode_and_operation_enums(self):
        """Verify Literal definitions for ExecutionMode and ExecutionOperation match spec."""
        expected_modes = {
            "retrieval", "aggregation", "comparison", "time_series",
            "cross_module", "reliability", "threshold", "distribution", "scoring",
            "ranking", "aging", "mixed"
        }
        actual_modes = set(get_args(ExecutionMode))
        for mode in expected_modes:
            assert mode in actual_modes, f"Missing execution mode: {mode}"

        expected_operations = {
            "count", "aggregate", "calculate", "group", "filter", "retrieve",
            "sort", "rank", "compare", "percentage", "time_series", "trend",
            "forecast", "threshold", "distribution", "percentile",
            "reliability", "scoring", "aging", "cross_module", "join",
            "do_math"
        }
        actual_operations = set(get_args(ExecutionOperation))
        for op in expected_operations:
            assert op in actual_operations, f"Missing execution operation: {op}"

    def test_pure_retrieval_query_schema_and_mandatory_do_math(self):
        """
        Pure retrieval query: 'Show me all BDM records.'
        Should have execution_mode = 'retrieval'.
        Even if Understanding Agent LLM doesn't output 'do_math', validator MUST
        automatically inject 'do_math' for intent == db_query.
        """
        output = UnderstandingOutput(
            intent="db_query",
            modules=["bdm"],
            execution_mode="retrieval",
            execution_operations=["retrieve"],
            query_summary="Retrieve all BDM records",
        )
        assert output.execution_mode == "retrieval"
        assert "retrieve" in output.execution_operations
        assert "do_math" in output.execution_operations, "do_math must be automatically injected for db_query"

    def test_simple_count_query_schema(self):
        """
        Simple count: 'How many assets are there?'
        Mode = aggregation, ops = ['count', 'do_math'].
        """
        output = UnderstandingOutput(
            intent="db_query",
            modules=["assets"],
            execution_mode="aggregation",
            execution_operations=["count"],
            query_summary="Count of assets",
        )
        assert output.execution_mode == "aggregation"
        assert "count" in output.execution_operations
        assert "do_math" in output.execution_operations

    def test_average_downtime_query_schema(self):
        """
        Average: 'What is the average downtime?'
        Mode = aggregation, ops = ['aggregate', 'calculate', 'do_math'].
        """
        output = UnderstandingOutput(
            intent="db_query",
            modules=["bdm"],
            execution_mode="aggregation",
            execution_operations=["aggregate", "calculate", "do_math"],
            query_summary="Average downtime calculation",
        )
        assert output.execution_mode == "aggregation"
        assert set(output.execution_operations) == {"aggregate", "calculate", "do_math"}

    def test_ranking_query_schema(self):
        """
        Ranking: 'Top 10 assets by failure count'
        Mode = ranking, ops = ['count', 'sort', 'rank', 'do_math'].
        """
        output = UnderstandingOutput(
            intent="db_query",
            modules=["assets", "bdm"],
            execution_mode="ranking",
            execution_operations=["count", "sort", "rank"],
            query_summary="Top 10 assets by failure count",
        )
        assert output.execution_mode == "ranking"
        assert "sort" in output.execution_operations
        assert "rank" in output.execution_operations
        assert "do_math" in output.execution_operations

    def test_timeseries_query_schema(self):
        """
        Time series: 'Monthly complaint trends for 2024'
        Mode = time_series, ops = ['group', 'aggregate', 'time_series', 'trend', 'do_math'].
        """
        output = UnderstandingOutput(
            intent="db_query",
            modules=["bdm"],
            execution_mode="time_series",
            execution_operations=["group", "aggregate", "time_series", "trend"],
            query_summary="Monthly breakdown complaint trends",
        )
        assert output.execution_mode == "time_series"
        assert "time_series" in output.execution_operations
        assert "trend" in output.execution_operations
        assert "do_math" in output.execution_operations

    def test_reliability_query_schema(self):
        """
        Reliability: 'Calculate MTBF and MTTR for AHU-01'
        Mode = reliability, ops = ['filter', 'reliability', 'do_math'].
        """
        output = UnderstandingOutput(
            intent="db_query",
            modules=["assets", "bdm"],
            execution_mode="reliability",
            execution_operations=["filter", "reliability"],
            query_summary="Reliability analysis for AHU-01",
        )
        assert output.execution_mode == "reliability"
        assert "reliability" in output.execution_operations
        assert "do_math" in output.execution_operations

    def test_cross_module_query_schema(self):
        """
        Cross module: 'Show assets with high breakdown complaints and their contracts'
        Mode = cross_module, ops = ['filter', 'cross_module', 'compare', 'do_math'].
        """
        output = UnderstandingOutput(
            intent="db_query",
            modules=["assets", "bdm", "contracts"],
            execution_mode="cross_module",
            execution_operations=["filter", "cross_module", "compare"],
            query_summary="Cross module assets and contracts",
        )
        assert output.execution_mode == "cross_module"
        assert "cross_module" in output.execution_operations
        assert "do_math" in output.execution_operations

    def test_broad_vague_query_schema(self):
        """
        Broad vague query: 'Give me a complete health check on all systems'
        Must be classified as execution_mode = 'mixed' with a broad recall-biased operations list.
        """
        broad_ops = [
            "retrieve", "count", "aggregate", "group",
            "compare", "calculate", "percentage", "trend", "do_math"
        ]
        output = UnderstandingOutput(
            intent="db_query",
            modules=["assets", "bdm", "ppm"],
            execution_mode="mixed",
            execution_operations=broad_ops,
            query_summary="Complete health check on all systems",
        )
        assert output.execution_mode == "mixed"
        assert set(broad_ops).issubset(set(output.execution_operations))

    def test_non_db_query_does_not_force_do_math(self):
        """
        Non-db_query intents (e.g. general, web_search) must NOT have do_math
        forcibly injected.
        """
        output_general = UnderstandingOutput(
            intent="general",
            general_response="Hello! How can I help you?",
            execution_operations=[],
        )
        assert "do_math" not in output_general.execution_operations

        output_search = UnderstandingOutput(
            intent="web_search",
            query_summary="Search the web",
            execution_operations=["retrieve"],
        )
        assert "do_math" not in output_search.execution_operations

    def test_default_execution_mode_for_db_query(self):
        """If execution_mode is None or omitted for db_query, default to 'retrieval'."""
        output = UnderstandingOutput(
            intent="db_query",
            modules=["assets"],
            query_summary="Find assets",
        )
        assert output.execution_mode == "retrieval"
        assert "do_math" in output.execution_operations


# =============================================================================
# 2. Deterministic Tool Router Tests
# =============================================================================
class TestDeterministicToolRouter:
    """Test suite for Tool Router pruning, hard constraints, determinism, and safety."""

    def test_pure_retrieval_does_not_expose_do_math(self):
        """
        Critical requirement: Even though 'do_math' is semantically present in
        execution_operations for db_query, pure retrieval queries MUST stay lean
        and MUST NOT expose the concrete 'do_math' tool to the planner.
        """
        candidates = route_tools(
            execution_mode="retrieval",
            execution_operations=["retrieve", "do_math"],
            modules=["assets"],
        )
        assert "do_math" not in candidates, "Concrete 'do_math' tool must not be exposed for pure retrieval"
        assert "get_record_fields" in candidates
        assert "final_answer_tool" in candidates
        assert len(candidates) <= 4

    def test_simple_count_includes_do_math(self):
        """do_math is always in execution_operations (contract guarantee), router must include it."""
        candidates = route_tools(
            execution_mode="aggregation",
            execution_operations=["count", "do_math"],
            modules=["assets"],
        )
        assert "count_records" in candidates
        assert "final_answer_tool" in candidates
        assert "do_math" in candidates, "do_math is in execution_operations, router must include it"

    def test_calculation_exposes_do_math(self):
        """Queries requiring actual calculation/arithmetic MUST expose do_math."""
        candidates = route_tools(
            execution_mode="aggregation",
            execution_operations=["aggregate", "calculate", "do_math"],
            modules=["bdm"],
            schema={"DowntimeHours": "float"},
        )
        assert "do_math" in candidates
        assert "final_answer_tool" in candidates

    def test_percentage_exposes_math_and_supporting_tools(self):
        """Percentage mode/operation must expose do_math, combine_grouped_values, and count_records."""
        candidates = route_tools(
            execution_mode="aggregation",
            execution_operations=["group", "percentage", "do_math"],
            modules=["assets"],
            schema={"Status": "text"},
        )
        assert "do_math" in candidates
        assert "combine_grouped_values" in candidates
        assert "count_records" in candidates
        assert "group_by_and_count" in candidates

    def test_single_module_prunes_cross_module_tools(self):
        """
        Hard constraint: Single-module queries MUST NEVER include CROSS_MODULE_TOOLS,
        even if execution_mode or operations requested cross_module.
        """
        candidates = route_tools(
            execution_mode="cross_module",
            execution_operations=["join", "cross_module", "filter", "do_math"],
            modules=["assets"],  # Only 1 module
        )
        for cross_tool in CROSS_MODULE_TOOLS:
            assert cross_tool not in candidates, f"Cross-module tool '{cross_tool}' found in single-module query"

    def test_multi_module_allows_cross_module_tools(self):
        """Multi-module queries with cross-module operation include cross-module tools."""
        candidates = route_tools(
            execution_mode="cross_module",
            execution_operations=["join", "cross_module", "filter", "do_math"],
            modules=["assets", "bdm"],  # 2 modules
        )
        assert any(t in candidates for t in CROSS_MODULE_TOOLS), "Multi-module cross-module query should include cross-module tools"

    def test_no_dates_prunes_date_dependent_tools(self):
        """
        Hard constraint: When schema provably contains no date fields, all
        DATE_DEPENDENT_TOOLS must be removed.
        """
        # Schema with no date fields
        pure_text_schema = {
            "AssetName": "Asset Name (text)",
            "StatusCode": "Status code (int)",
            "Category": "Asset Category (text)",
        }
        candidates = route_tools(
            execution_mode="time_series",
            execution_operations=["time_series", "trend", "do_math"],
            modules=["custom_module"],
            schema=pure_text_schema,
            records={},
        )
        for date_tool in DATE_DEPENDENT_TOOLS:
            assert date_tool not in candidates, f"Date tool '{date_tool}' included when no dates exist"

    def test_has_dates_retains_date_tools(self):
        """When schema contains date fields, requested date tools are retained."""
        date_schema = {
            "CreatedDate": "Creation timestamp (datetime)",
            "AssetName": "Asset Name (text)",
        }
        candidates = route_tools(
            execution_mode="time_series",
            execution_operations=["time_series", "trend", "do_math"],
            modules=["custom_module"],
            schema=date_schema,
            records={},
        )
        assert "group_by_time_period" in candidates

    def test_no_numerics_prunes_numeric_dependent_tools(self):
        """
        Hard constraint: When schema provably contains no numeric fields, all
        NUMERIC_DEPENDENT_TOOLS must be removed.
        """
        text_only_schema = {
            "Category": "Category (text)",
            "Status": "Status (text)",
        }
        candidates = route_tools(
            execution_mode="aggregation",
            execution_operations=["aggregate", "distribution", "percentile", "do_math"],
            modules=["custom_module"],
            schema=text_only_schema,
            records={},
        )
        for num_tool in NUMERIC_DEPENDENT_TOOLS:
            assert num_tool not in candidates, f"Numeric tool '{num_tool}' included when no numeric fields exist"

    def test_has_numerics_retains_numeric_tools(self):
        """When schema contains numeric fields, requested numeric tools are retained."""
        numeric_schema = {
            "Cost": "Total repair cost (float)",
            "Status": "Status (text)",
        }
        candidates = route_tools(
            execution_mode="aggregation",
            execution_operations=["aggregate", "calculate", "do_math"],
            modules=["custom_module"],
            schema=numeric_schema,
            records={},
        )
        assert "sum_values" in candidates
        assert "get_average" in candidates

    def test_ambiguous_intent_bounded_safe_fallback(self):
        """
        When intent is ambiguous or missing:
        - NEVER expose the entire global tool catalog (25 tools)
        - Return a bounded safe core set (< 10 tools)
        """
        candidates = route_tools(
            execution_mode=None,
            execution_operations=[],
            modules=["assets"],
        )
        assert len(candidates) < 10, f"Ambiguous fallback returned too many tools: {len(candidates)}"
        assert len(candidates) < len(ALL_TOOLS), "Ambiguous fallback must not dump all tools"
        assert "final_answer_tool" in candidates
        assert "get_record_fields" in candidates
        assert "count_records" in candidates
        # Highly specialized intelligence tools must NEVER be in ambiguous fallback
        assert "forecast_linear" not in candidates
        assert "calculate_mtbf" not in candidates

    def test_mixed_mode_bounds_unrequested_intelligence_tools(self):
        """
        Mixed mode returns a broader operational set, but strictly prunes
        unrequested specialty intelligence tools (forecast, reliability, threshold, scoring).
        """
        candidates = route_tools(
            execution_mode="mixed",
            execution_operations=[
                "retrieve", "count", "aggregate", "group",
                "compare", "calculate", "percentage", "trend", "do_math"
            ],
            modules=["assets"],  # Single module
        )
        # Unrequested specialty tools must be pruned
        assert "forecast_linear" not in candidates
        assert "calculate_mtbf" not in candidates
        assert "flag_by_threshold" not in candidates
        assert "merge_and_score" not in candidates
        # Cross module tools must also be pruned for single module
        for cross_tool in CROSS_MODULE_TOOLS:
            assert cross_tool not in candidates

    def test_router_determinism(self):
        """
        Determinism: Calling route_tools with the same inputs multiple times
        MUST return the exact same tools in the exact same order.
        """
        args = {
            "execution_mode": "ranking",
            "execution_operations": ["count", "sort", "rank", "do_math"],
            "modules": ["assets"],
            "limit": 10,
        }
        first_run = route_tools(**args)
        for _ in range(10):
            assert route_tools(**args) == first_run, "Tool router output is not deterministic"

    def test_router_deduplication(self):
        """Tool router output must contain zero duplicate tool names."""
        candidates = route_tools(
            execution_mode="mixed",
            execution_operations=[
                "retrieve", "count", "aggregate", "group",
                "compare", "calculate", "percentage", "trend", "do_math"
            ],
            modules=["assets", "bdm"],
        )
        assert len(candidates) == len(set(candidates)), "Duplicate tools returned by router"

    def test_schema_and_records_shapes_robustness(self):
        """
        The router must handle various data and schema shapes gracefully:
        - dict of dicts
        - dict of lists
        - nested p_list records
        - empty records
        - None schema
        """
        # Dict of dicts schema
        s1 = {"assets": {"AssetId": "int", "CreatedDate": "datetime"}}
        r1 = route_tools(execution_mode="retrieval", execution_operations=["retrieve", "do_math"], schema=s1)
        assert "get_record_fields" in r1

        # Dict of lists schema
        s2 = {"assets": ["AssetId", "AssetName"]}
        r2 = route_tools(execution_mode="retrieval", execution_operations=["retrieve", "do_math"], schema=s2)
        assert "get_record_fields" in r2

        # Nested p_list records
        rec = {"assets": {"p_list": [{"AssetId": 1, "Cost": 500, "CreatedDate": "2024-01-01"}]}}
        assert has_date_capability(schema=None, records=rec) is True
        assert has_numeric_capability(schema=None, records=rec) is True

        # Empty / None
        assert isinstance(route_tools(execution_mode="retrieval", schema=None, records=None), list)


# =============================================================================
# 3. Execution Planner Scoping & Prompt Reduction Tests
# =============================================================================
class TestExecutionPlannerScopingAndValidation:
    """Test suite verifying Execution Planner prompt scoping, token reduction, and queue validation."""

    def test_build_planner_prompt_scoping(self):
        """
        Planner prompt built with candidate subset MUST include documentation
        ONLY for candidate tools and OMIT unselected tools.
        """
        candidate_subset = ["count_records", "final_answer_tool"]
        prompt = build_planner_prompt(candidate_tools=candidate_subset)

        # Scoped tools must be present
        assert "count_records" in prompt
        assert "final_answer_tool" in prompt

        # Unselected tools must NOT be documented in the prompt
        unselected_tools = [
            "forecast_linear",
            "calculate_mtbf",
            "cross_module_gap_analysis",
            "calculate_percentile",
            "merge_and_score",
            "join_and_aggregate",
        ]
        for tool in unselected_tools:
            assert f"### {tool}" not in prompt, f"Unselected tool '{tool}' found in scoped prompt"

        # Mandatory planner constraints must be present
        assert "CRITICAL CANDIDATE TOOLS RULES" in prompt
        assert "Do not use tools outside candidate_tools" in prompt
        assert "Do not invent tool names" in prompt
        assert "Do not assume access to the global tool registry" in prompt

    def test_planner_prompt_token_character_reduction(self):
        """
        Verify that scoping candidate tools drastically reduces prompt size
        compared to the full global catalog (all 25 tools).
        Target: > 40% reduction for lean candidate sets.
        """
        full_prompt = build_planner_prompt(candidate_tools=ALL_TOOLS)
        lean_candidates = ["get_record_fields", "final_answer_tool"]
        scoped_prompt = build_planner_prompt(candidate_tools=lean_candidates)

        full_len = len(full_prompt)
        scoped_len = len(scoped_prompt)
        reduction_pct = (full_len - scoped_len) / full_len * 100

        print(f"\n[Prompt Reduction] Full: {full_len} chars, Scoped: {scoped_len} chars, Reduction: {reduction_pct:.1f}%")
        assert scoped_len < full_len, "Scoped prompt must be smaller than full prompt"
        assert reduction_pct >= 40.0, f"Expected >= 40% reduction, got {reduction_pct:.1f}%"

    def test_relationship_context_scoping(self):
        """Single module queries omit relationship context; multi-module includes it."""
        single_rel = build_relationship_context(["assets"])
        assert single_rel == "", "Single-module query must have empty relationship context"

        multi_rel = build_relationship_context(["assets", "bdm"])
        assert "[bdm → assets]" in multi_rel
        assert "FM MODULE RELATIONSHIPS" in multi_rel

    def test_queue_validator_rejects_non_candidate_tool(self):
        """
        _validate_queue MUST reject any planned step whose tool is not in candidate_tools.
        """
        candidate_tools = ["count_records", "final_answer_tool"]
        invalid_queue = [
            {"step": 1, "tool": "count_records", "args": {"module": "assets"}},
            {"step": 2, "tool": "forecast_linear", "args": {"series": []}},
            {"step": 3, "tool": "final_answer_tool", "args": {"result_ref": "$step_1.count"}},
        ]

        with pytest.raises(ValueError) as exc_info:
            _validate_queue(invalid_queue, candidate_tools=candidate_tools)

        err_msg = str(exc_info.value)
        assert "Step 2: tool 'forecast_linear' is not in candidate_tools" in err_msg
        assert "Allowed candidate tools" in err_msg

    def test_queue_validator_accepts_valid_candidate_tools(self):
        """_validate_queue succeeds when all planned tools are in candidate_tools."""
        candidate_tools = ["count_records", "final_answer_tool"]
        valid_queue = [
            {"step": 1, "tool": "count_records", "args": {"module": "assets"}},
            {"step": 2, "tool": "final_answer_tool", "args": {"result_ref": "$step_1.count"}},
        ]
        # Should not raise any exception
        _validate_queue(valid_queue, candidate_tools=candidate_tools)


# =============================================================================
# 4. End-to-End Pipeline Trace Simulation Test
# =============================================================================
class TestEndToEndSemanticRoutingSimulation:
    """Simulates the full deterministic routing pipeline flow."""

    def test_simulated_end_to_end_flow(self):
        """
        Trace: User Query -> Understanding Output -> Router -> Scoped Prompt -> Queue Validation.
        Query: 'How many assets do we have?'
        """
        # Step 1: Understanding Agent Output
        ua_output = UnderstandingOutput(
            intent="db_query",
            modules=["assets"],
            execution_mode="aggregation",
            execution_operations=["count"],
            query_summary="Count of all assets",
        )
        assert ua_output.execution_mode == "aggregation"
        assert "count" in ua_output.execution_operations
        assert "do_math" in ua_output.execution_operations

        # Step 2: Tool Router produces candidate tools
        candidate_tools = route_tools(
            execution_mode=ua_output.execution_mode,
            execution_operations=ua_output.execution_operations,
            modules=ua_output.modules,
        )
        assert "count_records" in candidate_tools
        assert "do_math" in candidate_tools  # always present via contract guarantee
        assert "final_answer_tool" in candidate_tools

        # Step 3: Planner Prompt is built scoped ONLY to candidate_tools
        planner_prompt = build_planner_prompt(
            candidate_tools=candidate_tools,
            modules=ua_output.modules,
        )
        assert "count_records" in planner_prompt
        assert "final_answer_tool" in planner_prompt
        assert "### forecast_linear" not in planner_prompt
        assert "FM MODULE RELATIONSHIPS" not in planner_prompt  # single module

        # Step 4: Planner generates queue using candidate tools
        planned_queue = [
            {"step": 1, "tool": "count_records", "args": {"module": "assets"}},
            {"step": 2, "tool": "final_answer_tool", "args": {"result_ref": "$step_1.count"}},
        ]

        # Step 5: Queue Validator validates queue against candidate tools
        _validate_queue(planned_queue, candidate_tools=candidate_tools)

    def test_schema_with_filtered_fields_retains_module_dates_and_numerics(self):
        """
        When Analysis Agent produces filter_fields with only non-date/non-numeric columns,
        the router must still inspect MODULE_SCHEMAS for the module so that date and
        numeric capabilities are preserved.
        """
        # bdm has ComplainedDateTime and DowntimeHours in MODULE_SCHEMAS,
        # but filter_fields only contains Priority (text).
        candidates_date = route_tools(
            execution_mode="time_series",
            execution_operations=["time_series", "trend", "do_math"],
            modules=["bdm"],
            schema={"bdm": {"Priority": "High"}},
        )
        assert "group_by_time_period" in candidates_date, "group_by_time_period must be retained for bdm"

        candidates_num = route_tools(
            execution_mode="aggregation",
            execution_operations=["aggregate", "calculate", "do_math"],
            modules=["bdm"],
            schema={"bdm": {"Priority": "High"}},
        )
        assert "sum_values" in candidates_num, "sum_values must be retained for bdm"
        assert "get_average" in candidates_num, "get_average must be retained for bdm"

    def test_aging_tools_pruned_for_non_aging_calculation(self):
        """
        Calculation/aggregation queries must NOT pull in specialized aging tools
        (calculate_age_from_now, add_duration_to_date) unless aging intent is specified.
        """
        candidates = route_tools(
            execution_mode="aggregation",
            execution_operations=["aggregate", "calculate", "do_math"],
            modules=["bdm"],
        )
        assert "calculate_age_from_now" not in candidates
        assert "add_duration_to_date" not in candidates
        assert "calculate_date_difference_stats" not in candidates

    def test_re_export_compatibility(self):
        """Verify that execution_agent.router and execution_agent.tool_router export the same API."""
        from app.api.advance.execution_agent.router import route_tools as rt_router
        from app.api.advance.execution_agent.tool_router import route_tools as rt_tool_router
        from app.api.advance.execution_agent.prompt.tool_router import route_tools as rt_prompt_router
        assert rt_router is rt_prompt_router
        assert rt_tool_router is rt_prompt_router

