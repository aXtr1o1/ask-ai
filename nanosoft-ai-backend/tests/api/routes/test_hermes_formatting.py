"""The Formatting Agent for Hermes answers: real data in, the model's display choices applied."""
import json
from unittest.mock import patch

from app.api.advance.Formatting_agent import hermes_agent
from app.api.advance.Formatting_agent.hermes_agent import apply_display, build_input
from app.services import response_formatter
from app.services.response_formatter import steps_from_summary

ROWS = [{"Building": "Villa 4", "Count": 88}, {"Building": "CANTEEN", "Count": 42}, {"Building": "Camp", "Count": 30}]
SQL = 'SELECT "Building", COUNT(*) AS "Count" FROM hermes_user_590_access."complaints" GROUP BY 1'
RESULT = {"sql": SQL, "columns": ["Building", "Count"], "rows": ROWS, "row_count": 3, "truncated": False}
SUMMARY = {"tool_calls": [
    {"tool": "mcp__postgres_query__search_schema", "detail": '{"term": "complaint"}', "ok": True},
    {"tool": "mcp__postgres_query__postgres_query", "detail": SQL, "ok": True},
]}


def components():
    return [
        {"type": "kpi", "title": "Total Count", "value": "160", "raw": 160, "subtitle": None},
        {"type": "kpi", "title": "Peak Count", "value": "88", "raw": 88, "subtitle": None},
        {"type": "table", "title": "Complaints", "columns": ["Building", "Count"], "rows": [[r["Building"], r["Count"]] for r in ROWS]},
    ]


def test_steps_describe_what_ran_without_the_tenant_schema():
    steps = steps_from_summary(SUMMARY, [RESULT])
    assert steps[0] == {"looked_up": '{"term": "complaint"}', "succeeded": True}
    assert "hermes_user_590" not in steps[1]["data_query"]
    assert steps[1]["rows_returned"] == 3 and steps[1]["cut_off_at_row_limit"] is False


def test_model_input_contains_question_answer_work_rows_and_candidates():
    text = build_input("complaints per building", "Villa 4 has most.", steps_from_summary(SUMMARY, [RESULT]), ROWS, False, components())
    for expected in ("complaints per building", "Villa 4 has most.", "data_query", "Villa 4", '"id": 2', "Peak Count"):
        assert expected in text, expected


def test_truncated_results_are_flagged_to_the_model():
    assert "CUT OFF" in build_input("q", "a", [], ROWS, True, [])


def test_display_choice_hides_components_and_writes_kpi_wording():
    comps = components()
    display = [
        {"id": 0, "show": True, "title": "All Complaints", "definition": "Complaints in total.", "calculation": "Counted per building and added.", "interpretation": "Higher means more work."},
        {"id": 1, "show": False},
    ]
    kept = apply_display(comps, display)
    assert [c["title"] for c in kept] == ["All Complaints", "Complaints"]
    assert kept[0]["definition"] == "Complaints in total." and kept[0]["interpretation"] == "Higher means more work."


def test_unmentioned_components_are_kept_and_bad_output_changes_nothing():
    comps = components()
    assert len(apply_display(comps, [{"id": 1, "show": False}])) == 2
    assert apply_display(comps, "nonsense") is comps


def test_only_kpis_take_the_description_fields():
    comps = components()
    kept = apply_display(comps, [{"id": 2, "show": True, "definition": "x"}])
    assert "definition" not in kept[2]


def fake_model(reply):
    def run(**kwargs):
        if kwargs.get("thought_cb"):
            kwargs["thought_cb"]("Weighing which cards matter")
        return "", reply if isinstance(reply, str) else json.dumps(reply), {"total_tokens": 700}
    return run


def test_end_to_end_formatting_uses_real_rows_and_model_choices():
    reply = {"explanation": "I grouped the complaints by building and Villa 4 leads with 88.",
             "display": [{"id": 0, "show": False}, {"id": 1, "show": False}, {"id": 2, "show": True}]}
    thoughts = []
    with patch.object(response_formatter, "compose", lambda rows: components()),          patch.object(hermes_agent, "stream_with_thoughts", fake_model(reply)):
        result = response_formatter.format_hermes_result(
            "Villa 4 has the most.", "complaints per building",
            {"summary": SUMMARY, "results": [RESULT]}, thoughts.append)
    assert result["explanation"].startswith("I grouped")
    assert [c["type"] for c in result["dashboard"]] == ["table"] and result["layout"] == "DASHBOARD"
    assert result["final_answer"] == ROWS and result["token_usage"] == {"total_tokens": 700}
    assert thoughts == ["Weighing which cards matter"]


def test_single_figure_has_no_components_and_is_plain():
    one = {"sql": "SELECT 1", "columns": ["n"], "rows": [{"n": 3388}], "row_count": 1, "truncated": False}
    reply = {"explanation": "I counted 3,388 assets; no period was specified.", "display": []}
    with patch.object(hermes_agent, "stream_with_thoughts", fake_model(reply)):
        result = response_formatter.format_hermes_result("3,388 assets.", "how many assets", {"summary": None, "results": [one]})
    assert result["dashboard"] == [] and result["layout"] == "PLAIN_TEXT"


def test_model_failure_keeps_the_answer_and_every_component():
    def boom(**kwargs):
        raise RuntimeError("model down")
    with patch.object(response_formatter, "compose", lambda rows: components()),          patch.object(hermes_agent, "stream_with_thoughts", boom):
        result = response_formatter.format_hermes_result("Villa 4 has the most.", "q", {"summary": SUMMARY, "results": [RESULT]})
    assert result["explanation"] == "Villa 4 has the most." and len(result["dashboard"]) >= 1
    assert result["formatting_failed"] is True


def test_unparseable_model_output_keeps_the_answer():
    with patch.object(response_formatter, "compose", lambda rows: components()),          patch.object(hermes_agent, "stream_with_thoughts", fake_model("not json at all")):
        result = response_formatter.format_hermes_result("Villa 4 has the most.", "q", {"summary": SUMMARY, "results": [RESULT]})
    assert result["explanation"] == "Villa 4 has the most."
