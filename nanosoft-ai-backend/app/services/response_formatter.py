"""Safe response formatting boundary for verified Hermes answers."""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from app.api.advance.Formatting_agent.agent import format_response
from app.api.advance.Formatting_agent.dashboard_rules import (
    DASHBOARD_FORMATTING_INSTRUCTIONS,
)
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


def format_hermes_result(content: str, query: str = "") -> dict[str, Any]:
    text = (content or "").strip()
    if not text:
        raise ValueError("Hermes returned an empty response")

    structured = _structured_answer(text)
    dashboard = compose(structured) if structured is not None else []

    logger.info("➡️ Hermes -> Formatting Agent | answer_chars=%s", len(text))
    try:
        formatted = format_response(
            formatting_context={
                # Keep the verified structured value in the formatter prompt.
                # The dashboard is a separate deterministic frontend payload.
                "response_format": "PLAIN_TEXT",
                "final_answer": structured if structured is not None else text,
                "planned_steps": [{
                    "step": 1,
                    "tool": "hermes_verified_answer",
                    "args": {
                        "instruction": "Format the verified Hermes answer without changing facts.",
                    },
                }],
                "shape_descriptor": {
                    "shape": "structured" if structured is not None else "plain_text",
                },
                "dashboard": dashboard,
                "formatting_instructions": DASHBOARD_FORMATTING_INSTRUCTIONS,
            },
            query_summary=query,
        )
        explanation = str(formatted.get("explanation") or "").strip()
        if explanation:
            logger.info(
                "✅ Formatting Agent -> NanoSoft | formatted_chars=%s",
                len(explanation),
            )
            return {
                "response_type": "dashboard-response" if dashboard else "plain-response",
                "layout": "DASHBOARD" if dashboard else "PLAIN_TEXT",
                "explanation": explanation,
                "final_answer": structured,
                "dashboard": dashboard,
            }
        logger.warning("Formatting Agent returned empty output; preserving Hermes answer")
    except Exception:
        logger.exception("Formatting Agent failed; preserving Hermes answer")

    # Hermes has already verified the answer against PostgreSQL. Never replace
    # a verified answer with an error-shaped response when formatting fails.
    return {
        "response_type": "dashboard-response" if dashboard else "plain-response",
        "layout": "DASHBOARD" if dashboard else "PLAIN_TEXT",
        "explanation": text,
        "final_answer": structured,
        "dashboard": dashboard,
    }


def format_hermes_response(content: str, query: str = "") -> str:
    """Return only the explanation for callers that require plain text."""
    return format_hermes_result(content, query)["explanation"]
