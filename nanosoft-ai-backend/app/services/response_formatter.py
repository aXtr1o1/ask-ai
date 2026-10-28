"""Safe response formatting boundary for verified Hermes answers."""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from app.api.advance.Formatting_agent.hermes_agent import format_hermes_answer
from app.api.advance.execution_agent.output.dashboard_composer import compose

logger = logging.getLogger("hermes.formatting")


def _structured_answer(content: str) -> Any:
    """Decode JSON or a Markdown table returned by Hermes as structured data."""
    candidate = content.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", candidate, re.DOTALL | re.IGNORECASE)
    if fenced:
        candidate = fenced.group(1).strip()
    if candidate and candidate[0] in "[{":
        try:
            value = json.loads(candidate)
        except json.JSONDecodeError:
            value = None
        if isinstance(value, (dict, list)):
            return value

    lines = [line.strip() for line in content.splitlines() if line.strip()]
    for index in range(len(lines) - 1):
        header = lines[index]
        separator = lines[index + 1]
        if "|" not in header or not re.fullmatch(r"\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?", separator):
            continue
        columns = _split_markdown_row(header)
        if not columns:
            continue
        rows: list[dict[str, str]] = []
        for row_line in lines[index + 2:]:
            if "|" not in row_line:
                break
            cells = _split_markdown_row(row_line)
            if len(cells) != len(columns):
                break
            rows.append(dict(zip(columns, cells)))
        if rows:
            return rows
    return None


def _split_markdown_row(line: str) -> list[str]:
    """Split a simple Markdown table row and remove presentation markup."""
    cells = line.strip().strip("|").split("|")
    return [
        re.sub(r"\*\*(.*?)\*\*", r"\1", cell.strip()).strip()
        for cell in cells
    ]


def _readable(structured: Any, text: str) -> str:
    """A person-readable version of a structured answer, for when the Formatting Agent's own
    wording is unavailable. Raw JSON is never shown to the user."""
    if isinstance(structured, list) and structured and all(isinstance(r, dict) for r in structured):
        columns = list(structured[0].keys())
        shown = structured[:50]
        lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
        lines += ["| " + " | ".join(str(r.get(c, "")) for c in columns) + " |" for r in shown]
        if len(structured) > len(shown):
            lines.append(f"Showing {len(shown)} of {len(structured)} rows.")
        return "\n".join(lines)
    if isinstance(structured, dict):
        return "\n".join(f"- **{k}**: {v}" for k, v in structured.items())
    return text


def _is_payload(text: str) -> bool:
    """True when `text` is raw JSON (optionally fenced) rather than wording for a person."""
    candidate = text.strip()
    candidate = re.sub(r"^```(?:json)?\s*|\s*```$", "", candidate, flags=re.IGNORECASE).strip()
    return bool(candidate) and candidate[0] in "[{" and _structured_answer(candidate) is not None


def _tidy_sql(sql: object) -> str:
    """SQL as the formatter should see it: one line, without the tenant schema name."""
    return re.sub(r"hermes_user_\d+_access\.", "", " ".join(str(sql or "").split()))[:1200]


def steps_from_summary(summary: dict | None, results: list[dict]) -> list[dict]:
    """A plain account of the work Hermes did, built from the calls that actually ran: what it
    looked up, each data query and what it returned. This is what the Formatting Agent explains
    from; it is never sent to the user as it is."""
    steps: list[dict] = []
    queries = iter(results)
    for call in (summary or {}).get("tool_calls") or []:
        name = re.sub(r"[^a-z0-9]", "", str(call.get("tool") or "").lower())
        if name.endswith("postgresquery"):
            result = next(queries, None)
            step: dict[str, Any] = {"data_query": _tidy_sql(call.get("detail")), "succeeded": bool(call.get("ok"))}
            if result is not None:
                step["rows_returned"] = result.get("row_count")
                step["columns"] = result.get("columns")
                step["cut_off_at_row_limit"] = bool(result.get("truncated"))
                if result is not results[-1]:
                    step["sample_rows"] = (result.get("rows") or [])[:5]
            steps.append(step)
        else:
            steps.append({"looked_up": _tidy_sql(call.get("detail"))[:300], "succeeded": bool(call.get("ok"))})
    return steps


def _components_for(rows: Any) -> list[dict]:
    """Candidate display components for result rows: nothing for a lone figure, KPI cards for one
    row, charts, cards and a table for many."""
    if not (isinstance(rows, list) and rows and all(isinstance(r, dict) for r in rows)):
        return compose(rows) if rows is not None else []
    if len(rows) == 1:
        return [] if len(rows[0]) == 1 else compose(rows[0])
    return compose(rows)


def format_hermes_result(
    content: str,
    query: str = "",
    run_data: dict | None = None,
    thought_callback=None,
) -> dict[str, Any]:
    """Turn Hermes's verified answer and the data behind it into what the user sees.

    `run_data` is {"summary": <run.summary event>, "results": [<complete query results>]}; without
    it (older callers, or no saved rows) the answer text alone is used.
    """
    text = (content or "").strip()
    if not text:
        raise ValueError("Hermes returned an empty response")

    results = [r for r in ((run_data or {}).get("results") or []) if isinstance(r, dict)]
    primary = results[-1] if results else None
    structured = primary["rows"] if primary and primary.get("rows") is not None else _structured_answer(text)
    components = _components_for(structured) if structured is not None else []
    steps = steps_from_summary((run_data or {}).get("summary"), results)

    logger.info("➡️ Hermes -> Formatting Agent | answer_chars=%s | rows=%s | candidates=%s",
                len(text), len(structured) if isinstance(structured, list) else "-", len(components))
    try:
        formatted = format_hermes_answer(
            question=query, answer=text, steps=steps, rows=structured,
            truncated=bool(primary and primary.get("truncated")),
            components=components, thought_callback=thought_callback,
        )
        explanation = formatted["explanation"]
        if explanation and _is_payload(explanation):
            logger.warning("Formatting Agent returned raw JSON; showing a readable version instead")
            explanation = _readable(structured, explanation)
        if explanation:
            shown = formatted["components"]
            return {
                "response_type": "dashboard-response" if shown else "plain-response",
                "layout": "DASHBOARD" if shown else "PLAIN_TEXT",
                "explanation": explanation,
                "final_answer": structured,
                "dashboard": shown,
                "token_usage": formatted.get("token_usage") or {},
            }
        logger.warning("Formatting Agent returned nothing usable; preserving the Hermes answer")
    except Exception:
        logger.exception("Formatting Agent failed; preserving Hermes answer")

    # Hermes has already verified the answer against PostgreSQL. Never replace
    # a verified answer with an error-shaped response when formatting fails.
    return {
        "response_type": "dashboard-response" if components else "plain-response",
        "layout": "DASHBOARD" if components else "PLAIN_TEXT",
        "explanation": text if not _is_payload(text) else _readable(structured, text),
        "final_answer": structured,
        "dashboard": components,
        "formatting_failed": True,
    }


def format_hermes_response(content: str, query: str = "") -> str:
    """Return only the explanation for callers that require plain text."""
    return format_hermes_result(content, query)["explanation"]
