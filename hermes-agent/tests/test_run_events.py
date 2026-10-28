"""The gateway passes tool detail, timings and token counts on, for the caller's log and provenance."""
from app.main import parse_event


def test_tool_call_carries_the_sql():
    event = parse_event({"type": "tool_use", "name": "postgres_query", "input": {"query": "SELECT 1"}}, "r")
    assert event["type"] == "tool.started" and event["detail"] == "SELECT 1"


def test_tool_result_carries_duration_and_a_summary():
    output = '{"success": true, "row_count": 3, "rows": [], "columns": ["a"]}'
    event = parse_event({"type": "tool_result", "name": "postgres_query", "output": output, "duration_ms": 205}, "r")
    assert event["duration_ms"] == 205 and event["summary"].startswith("OK - 3 row(s)")


def test_failed_tool_result_summary_is_the_error():
    event = parse_event({"type": "tool_result", "name": "postgres_query", "is_error": True, "error": "syntax error"}, "r")
    assert event["success"] is False and "syntax error" in event["summary"]


def test_result_event_carries_tokens_and_hermes_time():
    event = parse_event({"type": "result", "text": "ok", "tokens": {"input": 10, "output": 2}, "duration_ms": 900}, "r")
    assert event["tokens"] == {"input": 10, "output": 2} and event["duration_ms"] == 900


def test_run_results_are_only_this_runs_own_queries(tmp_path, monkeypatch):
    import json, time
    from app import main
    monkeypatch.setattr(main, "_LOG_DIR", tmp_path)
    (tmp_path / "query-results").mkdir()
    now = time.time()
    entries = [
        {"finished_at": now, "sql": "SELECT a FROM t;", "columns": ["a"], "rows": [{"a": 1}], "row_count": 1, "truncated": False},
        {"finished_at": now, "sql": "SELECT other FROM t", "columns": ["other"], "rows": [], "row_count": 0, "truncated": False},
        {"finished_at": now - 500, "sql": "SELECT a FROM t", "columns": ["a"], "rows": [{"a": 9}], "row_count": 1, "truncated": False},
    ]
    (tmp_path / "query-results" / "590.json").write_text(json.dumps(entries), encoding="utf-8")
    trace = [{"tool": "mcp__postgres_query__postgres_query", "detail": "select  a from t"},
             {"tool": "mcp__postgres_query__search_schema", "detail": "SELECT other FROM t"}]
    found = main.collect_run_results(590, now - 5, trace)
    assert [r["rows"] for r in found] == [[{"a": 1}]]          # not the other user-run's SQL, not the old one


def test_system_prompt_reaches_an_existing_profile_when_it_changes(tmp_path, monkeypatch):
    from app import main
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    profile = tmp_path / "hermes" / "profiles" / "ask-ai-1"
    profile.mkdir(parents=True)
    (profile / "SOUL.md").write_text("old prompt", encoding="utf-8")
    monkeypatch.setattr(main, "load_system_prompt", lambda: "new prompt")
    assert main.sync_system_prompt("ask-ai-1") is True
    assert (profile / "SOUL.md").read_text(encoding="utf-8") == "new prompt"
    assert main.sync_system_prompt("ask-ai-1") is False          # already current: nothing rewritten
    assert main.sync_system_prompt("ask-ai-404") is False        # no such profile: nothing created
