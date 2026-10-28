"""Run `hermes chat --format stream-json` with the model's thought summaries included.

Hermes already receives Gemini's thought summaries (it asks for `includeThoughts` and turns the
thought parts into `reasoning` text), but its `stream-json` output mode only forwards the answer
text and tool events. This launcher is a drop-in replacement for the `hermes` command: it starts
the same Hermes CLI, with one addition, a `reasoning` record per thought chunk:

    {"type": "reasoning", "text": "...", "timestamp": ...}

Everything else in the stream is unchanged, so the gateway can read both. Hermes itself is not
modified; the addition is applied in memory when this process starts.

Run it with Hermes's own Python interpreter (see HERMES_PYTHON in app/main.py), for example:
    <hermes python> -I agent/hermes_thoughts.py -p ask-ai-590 chat --oneshot -q "..." --format stream-json
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path


def apply_thinking_override(config: dict | None, model: str, level: str | None, budget: str | int | None) -> dict | None:
    """Return Hermes's Gemini thinking config with this run's thinking setting applied.

    Gemini 2.5 models take a numeric `thinkingBudget`; Gemini 3 models take a `thinkingLevel`.
    Only the kind that matches the model is ever sent, because mixing them can be rejected by the
    API. Thought summaries (`includeThoughts`) stay on. If nothing is requested, or the model is
    not a Gemini one, the original config is returned unchanged.
    """
    name = (model or "").strip().lower().removeprefix("google/")
    wants_budget = budget not in (None, "") and name.startswith("gemini-2.5")
    wants_level = bool(level) and name.startswith("gemini-3")
    if not (wants_budget or wants_level):
        return config
    updated = dict(config or {"includeThoughts": True})
    updated.pop("thinkingBudget", None)
    updated.pop("thinkingLevel", None)
    if wants_budget:
        updated["thinkingBudget"] = int(budget)
    else:
        updated["thinkingLevel"] = str(level).strip().lower()
    return updated


def _hermes_agent_dir() -> Path:
    """The installed Hermes source folder (HERMES_AGENT_DIR, else the per-user default)."""
    explicit = os.environ.get("HERMES_AGENT_DIR")
    if explicit:
        return Path(explicit)
    local = os.environ.get("LOCALAPPDATA")
    base = Path(local) / "hermes" if local else Path.home() / ".hermes"
    return base / "hermes-agent"


def main() -> int:
    # Same start-up as the `hermes` command: use Hermes's own source tree, not the caller's env.
    os.environ.pop("PYTHONHOME", None)
    os.environ.pop("PYTHONPATH", None)
    root = _hermes_agent_dir()
    if not (root / "hermes_cli").is_dir():
        print(f"hermes_thoughts: Hermes source not found at {root}", file=sys.stderr)
        return 3
    sys.path.insert(0, str(root))
    sys._hermes_pin_default_home = True
    import hermes_bootstrap  # noqa: F401  (must run before other Hermes imports, as `hermes` does)

    if not os.environ.get("HERMES_HOME"):
        from hermes_constants import get_default_hermes_root
        os.environ["HERMES_HOME"] = str(get_default_hermes_root())

    from hermes_cli import stream_json

    original_attach = stream_json.StreamJsonEmitter.attach

    def on_reasoning(self, text) -> None:
        if text:
            self._emit({"type": "reasoning", "text": str(text)})

    def attach(self, agent):
        original_attach(self, agent)
        agent.reasoning_callback = self.on_reasoning   # set after Hermes has cleared it
        return self

    stream_json.StreamJsonEmitter.on_reasoning = on_reasoning
    stream_json.StreamJsonEmitter.attach = attach

    # Per-run thinking setting, passed by the gateway as environment variables of THIS process
    # only (one process per request), so concurrent requests never share it.
    level = os.environ.get("ASKAI_THINKING_LEVEL")
    budget = os.environ.get("ASKAI_THINKING_BUDGET")
    if level or budget:
        from agent.transports import chat_completions as _cc

        original_builder = _cc._build_gemini_thinking_config

        reported = []

        def _builder(model, reasoning_config):
            result = apply_thinking_override(original_builder(model, reasoning_config), model, level, budget)
            if not reported:   # once per run; the gateway logs stderr, so this shows what Gemini was sent
                reported.append(True)
                print(f"thinking config sent for {model}: {result}", file=sys.stderr, flush=True)
            return result

        _cc._build_gemini_thinking_config = _builder

    from hermes_cli.main import main as hermes_main

    sys.argv[0] = re.sub(r"(-script\.pyw|\.exe|\.py)?$", "", sys.argv[0]) or "hermes"
    return hermes_main()


if __name__ == "__main__":
    sys.exit(main())
