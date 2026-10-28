"""
Formatting Agent for answers produced by Hermes.

Hermes has already queried the data and written a verified answer. This agent turns that into what
the user sees: a clear explanation of how the answer was reached, and the right set of KPI cards,
charts and tables.

It is given the question, Hermes's answer, the work that was done (the queries and what they
returned), the actual result rows, and every candidate component the DashboardComposer built, with
its values. It decides which components are worth showing and writes each KPI's plain-language
title, definition, calculation and interpretation. Nothing here knows a field, table or domain
name: it reasons from the data in front of it.

Public API:
  format_hermes_answer(question, answer, steps, rows, components, thought_callback) -> dict
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from google.genai import types

from app.api.advance.Formatting_agent.dashboard_rules import DASHBOARD_FORMATTING_INSTRUCTIONS
from app.api.advance.gemini_stream import stream_with_thoughts

logger = logging.getLogger("advance.formatting.hermes")

_ROW_PREVIEW = 60            # result rows shown to the model
_COMPONENT_ROWS = 8          # data rows shown per chart / table component
_PROMPT_CHARS = 14000        # cap on any one JSON block sent to the model

SYSTEM_PROMPT = """\
You are the Insight Writer for a Facility Management analytics platform. A data analyst has already
queried the user's data and written a verified answer. Your job is to turn that into the response the
user will see: an explanation that makes the result understandable and traceable, and a clean set of
KPI cards, charts and tables that actually help answer their question.

════════════════════════════════════════════
WHAT YOU RECEIVE
════════════════════════════════════════════
  • The user's question.
  • The analyst's verified answer. Its facts are correct: never contradict or change them.
  • The work done: which data was queried, with what filters and grouping, and what came back.
  • The result rows (the real data), and whether they were cut off at a row limit.
  • The candidate display components the system can render, each with an id, a type, a title and its
    values. They are generated automatically from the data's shape, so some of them may not be
    useful for this question.

════════════════════════════════════════════
WHAT YOU PRODUCE
════════════════════════════════════════════
Strict JSON, no markdown fences, no text outside it:
{
  "explanation": "...",
  "display": [
    {"id": 0, "show": true,  "title": "...", "definition": "...", "calculation": "...", "interpretation": "..."},
    {"id": 1, "show": false}
  ]
}
"display" has one entry per candidate component id you were given (an empty list if there are none).

PART 1 — explanation
  Write in first person singular, as the assistant ("I looked at…", "I grouped…", "I counted…").
  Say, in plain prose, three things: what I examined (which kind of records, any filters, and the
  period, or that no period was specified), how I arrived at the figure (what was grouped, counted
  or calculated), and what the result shows (the key finding and any contrast that matters). Use the
  exact values from the data; never invent, estimate or round numbers.
  If the result is a single figure or a short answer, lead with it and keep the explanation short.
  If a chart or cards are shown, refer to them by what they show so the reader knows where to look.
  3 to 5 sentences for a breakdown; 1 to 3 for a single figure. No headers, no bullet points, no
  markdown. Confident present tense.

  Scope and time window: if the question named a period, state it. If it did not, say plainly that
  no period was specified and the result covers all matching records available. Never describe a
  broad count as current-period data, and never guess dates the data does not show.
  If the rows were cut off at the row limit, say that only part of the records are listed.

  Visual requests: if the user asked for a particular chart or visual, say whether what is shown
  matches it. If a different chart is shown, give the specific, data-driven reason (for example the
  number of categories, or that the data is not ordered by time). If nothing chart-like is shown,
  say why, based on the shape of the result (for example a single total has nothing to compare).
  If the user did not mention any chart or visual, do not discuss chart types at all.

PART 2 — display
  Decide, for every candidate, whether it earns its place. Show a component when it helps the user
  answer their question, reads clearly on its own, and adds something the others do not. Hide a
  component when it repeats another one or the answer itself, is a generic statistic that means
  nothing for this question (an average or "peak" across unrelated groups, a count of categories
  nobody asked about), or restates a table the user can already read. Prefer a small, coherent set
  that tells the story over many cards. Keep a table when the user asked for a list or for detail.
  It is fine to show only one component, or none when the explanation already says everything.

  Cut-off data. When the result rows were cut off at the row limit, any card or chart that counts,
  sums or averages those rows describes only the rows that came back, not the true totals. Hide such
  components, or state in the explanation that they cover only the listed records; never let a
  partial count look like the real figure. The analyst's own answer is the source for true totals.

  Cards titled by a bare value. Some KPI cards are generated from the values of one field: the title
  is just a raw value (a yes/no, a code, a status, a name) and the number is how many records have
  it; the "subtitle" names the field that value belongs to. On its own such a card is meaningless
  .Never show one unchanged. Either rewrite its title into a statement a manager
  understands immediately, built from the field and the value (a yes/no on a field about
  escalation becomes a card about escalated records, not "True"), or hide it. Show a card of this
  kind only when that specific count answers the question; when the cards for the different values
  of one field only repeat a chart or table that shows the same split, hide the cards and keep the
  visual. Never show both halves of a yes/no split as separate cards unless the question compares
  them.

  For every component you show whose type is "kpi", write four short fields so the card makes sense
  to someone with no technical background:
    "title"          2 to 4 words, title case, no trailing punctuation: a plain label that replaces
                     the automatic one when that is opaque or technical.
    "definition"     one sentence: what this number represents.
    "calculation"    one sentence: what was counted, grouped, filtered or calculated to get it.
                     It may be empty only if it genuinely cannot be derived from the work done.
    "interpretation" one sentence: how to read it, or what a higher or lower value means.
  Charts and tables only need show/hide; give a "title" only if the automatic one is unclear.
  Each field stands alone: never say "as mentioned above".

════════════════════════════════════════════
HOW TO WRITE
════════════════════════════════════════════
Use everyday facility-management language. Do not mention agents, prompts, tools, queries, SQL,
step numbers, table or column names, or any internal detail; say "the work orders" or "the
complaints", not a table name. If the analyst's answer names a caveat or limitation, keep it.
"""


def _clip(text: str, limit: int = _PROMPT_CHARS) -> str:
    return text if len(text) <= limit else text[:limit] + " …[cut]"


def _component_brief(index: int, component: dict) -> dict:
    """What the model needs to judge one component: its type, title and a sample of its values."""
    kind = component.get("type")
    brief: dict[str, Any] = {"id": index, "type": kind, "title": component.get("title")}
    if kind == "kpi":
        brief.update(value=component.get("value"), subtitle=component.get("subtitle"))
    elif kind == "table":
        rows = component.get("rows") or []
        brief.update(columns=component.get("columns"), row_count=len(rows), sample_rows=rows[:_COMPONENT_ROWS])
    elif kind == "text":
        brief["text"] = component.get("value")
    else:   # charts and summaries
        data = component.get("data") or []
        for key in ("category_key", "metric_key", "x_key", "y_key", "y_keys", "total_value"):
            if component.get(key) is not None:
                brief[key] = component[key]
        brief.update(point_count=len(data), sample_points=data[:_COMPONENT_ROWS])
    return brief


def build_input(
    question: str,
    answer: str,
    steps: list[dict],
    rows: Any,
    truncated: bool,
    components: list[dict],
) -> str:
    preview = rows[:_ROW_PREVIEW] if isinstance(rows, list) else rows
    sections = [
        f"User question:\n{question or '(not provided)'}",
        f"Analyst's verified answer:\n{answer}",
        "Work done:\n" + _clip(json.dumps(steps, indent=2, ensure_ascii=False, default=str)),
        "Result rows" + (f" (first {_ROW_PREVIEW} of {len(rows)})" if isinstance(rows, list) and len(rows) > _ROW_PREVIEW else "")
        + (" — CUT OFF at the system row limit; more records exist" if truncated else "") + ":\n"
        + _clip(json.dumps(preview, indent=2, ensure_ascii=False, default=str)),
        "Candidate display components:\n"
        + (_clip(json.dumps([_component_brief(i, c) for i, c in enumerate(components)],
                            indent=2, ensure_ascii=False, default=str)) if components else "(none)"),
    ]
    return "\n\n".join(sections)


def apply_display(components: list[dict], display: Any) -> list[dict]:
    """Keep the components the model chose to show, with the wording it wrote for each.

    A component the model did not mention is kept (it made no decision about it). Only "kpi"
    components take the four description fields.
    """
    if not isinstance(display, list):
        return components
    decisions = {d["id"]: d for d in display if isinstance(d, dict) and isinstance(d.get("id"), int)}
    kept: list[dict] = []
    for index, component in enumerate(components):
        decision = decisions.get(index)
        if decision is None:
            kept.append(component)
            continue
        if decision.get("show") is False:
            continue
        if decision.get("title"):
            component["title"] = str(decision["title"])
        if component.get("type") == "kpi":
            for field in ("definition", "calculation", "interpretation"):
                if decision.get(field):
                    component[field] = str(decision[field])
        kept.append(component)
    return kept


def _parse(text: str) -> dict | None:
    candidate = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.IGNORECASE).strip()
    try:
        value = json.loads(candidate)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def format_hermes_answer(
    question: str,
    answer: str,
    steps: list[dict],
    rows: Any,
    truncated: bool,
    components: list[dict],
    thought_callback=None,
) -> dict:
    """Returns {"explanation", "components", "token_usage"}; explanation is "" if the model failed
    (the caller then keeps the analyst's answer and every component)."""
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT + "\n\n" + DASHBOARD_FORMATTING_INSTRUCTIONS,
        temperature=1.0,
        thinking_config=types.ThinkingConfig(thinking_budget=256, include_thoughts=True),
        response_mime_type="application/json",
    )
    try:
        _, raw, usage = stream_with_thoughts(
            contents=[{"role": "user", "parts": [{"text": build_input(question, answer, steps, rows, truncated, components)}]}],
            config=config,
            thought_cb=thought_callback,
        )
    except Exception as exc:
        logger.error("[Formatting Agent] LLM failed: %s", exc)
        return {"explanation": "", "components": components, "token_usage": {}}

    parsed = _parse(raw)
    if not parsed or not str(parsed.get("explanation") or "").strip():
        logger.warning("[Formatting Agent] unusable output; keeping the analyst's answer and all components")
        return {"explanation": "", "components": components, "token_usage": usage}
    return {
        "explanation": str(parsed["explanation"]).strip(),
        "components": apply_display(components, parsed.get("display")),
        "token_usage": usage,
    }
