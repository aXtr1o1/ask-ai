"""Run log, formatting stage and the no-raw-payload rule; the gateway and the formatting model are faked."""
import json
import logging
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import hermes_advance_compat as compat
from app.services import response_formatter

# Tests must not write their lines into the real hermes_advance.log.
_pipeline_log = logging.getLogger("hermes.advance_pipeline")
for _h in list(_pipeline_log.handlers):
    if isinstance(_h, logging.FileHandler):
        _pipeline_log.removeHandler(_h)

app = FastAPI()
app.include_router(compat.router, prefix="/api")
http = TestClient(app)

SQL = 'SELECT "Status", COUNT(*) FROM hermes_user_590_access."bdm" b JOIN hermes_user_590_access.asset a ON a.id=b.id GROUP BY 1'

SUMMARY = {
    "type": "run.summary", "model": "gemini-2.5-flash",
    "thinking": {"type": "budget", "value": 256},
    "tokens": {"input": 17255, "output": 2221}, "hermes_ms": 43483, "total_ms": 58500,
    "tool_calls": [
        {"tool": "describe_table", "detail": '{"table": "bdm"}', "ok": True, "ms": 3717, "result": "OK - 44 row(s)"},
        {"tool": "postgres_query", "detail": SQL, "ok": True, "ms": 205, "result": "OK - 3 row(s) (columns: Status, count)"},
    ],
}


class FakeHermes:
    def __init__(self, events):
        self.events = events

    async def stream(self, **kwargs):
        for event in self.events:
            yield event


def run_request(events, formatted=None):
    lines = []

    class Capture(logging.Handler):
        def emit(self, record):
            lines.append(record.getMessage())

    handler = Capture()
    log = logging.getLogger("hermes.advance_pipeline")
    log.addHandler(handler)
    try:
        formatted = formatted or {"explanation": "3 open.", "layout": "PLAIN_TEXT", "final_answer": None,
                                  "dashboard": [], "token_usage": {"total_tokens": 900}}
        with patch.object(compat, "client", FakeHermes(events)), \
             patch.object(compat, "get_model_settings", return_value=None), \
             patch.object(compat, "format_hermes_result", return_value=formatted):
            body = http.post("/api/advance/ask-ai", json={"query": "How many?", "session_id": "s", "user_id": "590"}).text
    finally:
        log.removeHandler(handler)
    sse = [json.loads(chunk[5:]) for chunk in body.split("\n\n") if chunk.startswith("data:")]
    return sse, lines


def test_log_has_the_question_thoughts_and_one_closing_line_only():
    events = [
        {"type": "session.started", "model": "gemini-2.5-flash"},
        {"type": "reasoning.delta", "content": "**Plan** count the open ones"},
        {"type": "tool.started", "tool": "postgres_query", "detail": SQL},
        {"type": "tool.completed", "tool": "postgres_query", "success": True, "duration_ms": 205, "summary": "OK - 3 row(s)"},
        SUMMARY,
        {"type": "message.completed", "content": "3 open."},
    ]
    sse, lines = run_request(events)
    text = "\n".join(lines)
    assert 'QUESTION: "How many?"' in text
    assert "THOUGHT: Plan count the open ones" in text
    assert "DONE in" in text and "model gemini-2.5-flash" in text
    assert "tokens: Hermes in/out 17255/2221, formatting 900, total 20376" in text
    for unwanted in ("TOOL CALL", "TOOL RESULT", "FORMATTING AGENT", "Hermes started", "SELECT"):
        assert unwanted not in text, unwanted
    assert len(lines) == 3          # question, one thought, done
    result = sse[-1]["result"]["formatted_result"]
    assert "token_usage" not in result and "provenance" not in result


def test_formatting_thoughts_stream_under_their_own_stage_before_the_result():
    def formatter(content, query, run_data, on_thought):
        on_thought("**Choosing** the cards")
        return {"explanation": "ok", "layout": "PLAIN_TEXT", "final_answer": None, "dashboard": []}

    events = [SUMMARY, {"type": "message.completed", "content": "3 open."}]
    with patch.object(compat, "client", FakeHermes(events)), \
         patch.object(compat, "get_model_settings", return_value=None), \
         patch.object(compat, "format_hermes_result", formatter):
        body = http.post("/api/advance/ask-ai", json={"query": "q", "session_id": "s", "user_id": "590"}).text
    sse = [json.loads(c[5:]) for c in body.split("\n\n") if c.startswith("data:")]
    kinds = [(e["status"], e.get("stage")) for e in sse if e["status"] != "keepalive"]
    assert kinds == [("running_start", "hermes"), ("running_end", "hermes"), ("running_start", "Formatting Agent"),
                     ("running_chunk", "Formatting Agent"), ("running_end", "Formatting Agent"), ("complete", None)]
    assert next(e for e in sse if e["status"] == "running_chunk")["word"] == "Choosing the cards"


def test_failure_is_logged_with_the_reason():
    sse, lines = run_request([{"type": "run.error", "message": "Hermes timed out", "code": "timeout"}])
    assert sse[-1]["status"] == "error"
    assert any("ERROR" in line and "Hermes timed out" in line for line in lines)


# --- no raw payload ---------------------------------------------------------------------------

ROWS = [{"Building": "Villa 4", "Count": 88}, {"Building": "CANTEEN", "Count": 42}]


def _model_says(explanation):
    from app.api.advance.Formatting_agent import hermes_agent
    reply = json.dumps({"explanation": explanation, "display": []})
    return patch.object(hermes_agent, "stream_with_thoughts", lambda **kw: ("", reply, {}))


def test_formatting_failure_shows_a_readable_table_not_json():
    from app.api.advance.Formatting_agent import hermes_agent
    with patch.object(hermes_agent, "stream_with_thoughts", side_effect=RuntimeError("model down")):
        result = response_formatter.format_hermes_result(json.dumps(ROWS), "complaints per building")
    assert not result["explanation"].lstrip().startswith(("[", "{"))
    assert "| Building | Count |" in result["explanation"] and "Villa 4" in result["explanation"]
    assert result["formatting_failed"] is True


def test_formatter_returning_json_text_is_replaced_by_a_readable_version():
    with _model_says(json.dumps(ROWS)):
        result = response_formatter.format_hermes_result(json.dumps(ROWS), "q")
    assert result["explanation"].startswith("| Building | Count |")


def test_normal_wording_is_left_alone():
    with _model_says("Villa 4 has 88."):
        result = response_formatter.format_hermes_result(json.dumps(ROWS), "q")
    assert result["explanation"] == "Villa 4 has 88."
