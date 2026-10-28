"""A short, separate log of every Advance request that goes through Hermes: the question, the
model's thoughts, and one closing line with the total time, model and token counts.

    2026-10-26 11:09:58 req 63054173 user 590 | +  58.5s | DONE in 58.5s | model gemini-2.5-flash, thinking budget 256 | tokens: ...
"""
from __future__ import annotations

import logging
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

LOG_PATH = Path(__file__).resolve().parents[2] / "hermes_advance.log"

_log = logging.getLogger("hermes.advance_pipeline")
_log.setLevel(logging.INFO)
_log.propagate = False       # this file only; the application log keeps its own lines
if not _log.handlers:
    _handler = RotatingFileHandler(LOG_PATH, maxBytes=10_000_000, backupCount=3, encoding="utf-8")
    _handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%Y-%m-%d %H:%M:%S"))
    _log.addHandler(_handler)

def one_line(value: object, limit: int) -> str:
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


class HermesRunLog:
    """The log of one request: the question, the model's thoughts, and one closing line with the
    total time and token counts. Tool calls and stage details are deliberately not logged."""

    def __init__(self, request_id: str, user_id: Any, session_id: str):
        self.tag = f"req {request_id[:8]} user {user_id}"
        self.session_id = session_id
        self.start = time.monotonic()
        self.summary: dict | None = None
        self.formatting_tokens: int | None = None

    def say(self, text: str) -> None:
        _log.info("%s | +%6.1fs | %s", self.tag, time.monotonic() - self.start, text)

    def request(self, query: str) -> None:
        self.say(f'QUESTION: "{one_line(query, 300)}"')

    def hermes_event(self, event: dict) -> None:
        kind = event.get("type")
        if kind == "reasoning.delta":
            thought = one_line(str(event.get("content") or "").replace("**", ""), 300)
            if thought:
                self.say("THOUGHT: " + thought)
        elif kind == "run.summary":
            self.summary = event

    def formatting(self, usage: dict | None) -> None:
        self.formatting_tokens = (usage or {}).get("total_tokens")

    def error(self, text: str, status_code: int | None = None) -> None:
        code = f" (status {status_code})" if status_code else ""
        self.say(f"ERROR{code}: {one_line(text, 500)}")

    def done(self) -> None:
        summary = self.summary or {}
        tokens = summary.get("tokens") or {}
        thinking = summary.get("thinking") or {}
        used = [t for t in (tokens.get("input"), tokens.get("output"), self.formatting_tokens) if isinstance(t, int)]
        self.say(
            f"DONE in {time.monotonic() - self.start:.1f}s | model {summary.get('model')}, "
            f"thinking {thinking.get('type')} {thinking.get('value')} | tokens: Hermes in/out "
            f"{tokens.get('input')}/{tokens.get('output')}, formatting {self.formatting_tokens}, "
            f"total {sum(used)}"
        )
