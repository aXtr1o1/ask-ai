"""
recovery/agent.py — Orchestrates the full recovery flow.

Single function: attempt_recovery(question, queue, validation_errors, filter_fields, modules)

Flow:
  1. classify_errors()          → abort if unrecoverable, skip if nothing to fix
  2. build_repair_context()     → minimal LLM context (no data rows)
  3. LLM call (ONCE)            → extract Python repair code from response
  4. run_sandbox()              → execute repair code safely
  5. _validate_queue()          → verify the repaired queue is valid
  6. return repaired_queue or None

No retry. One LLM call. One sandbox run.
"""
from __future__ import annotations

import json
import logging
import re
import textwrap

from google.genai import types

from app.api.advance_dynamic.execution_agent.recovery.classifier import classify_errors
from app.api.advance_dynamic.execution_agent.recovery.context import build_repair_context
from app.api.advance_dynamic.execution_agent.recovery.prompt import RECOVERY_SYSTEM_PROMPT
from app.api.advance_dynamic.execution_agent.recovery.sandbox import run_sandbox

logger = logging.getLogger("advance.execution.recovery.agent")

_SEP = "─" * 60
_CODE_BLOCK_RE = re.compile(r"```python\s*(.*?)\s*```", re.DOTALL)


def _extract_code(response_text: str) -> str | None:
    """Extract the Python code block from the LLM response."""
    m = _CODE_BLOCK_RE.search(response_text)
    return m.group(1).strip() if m else None


def _fmt_errors(errors: list[dict]) -> str:
    """Format classified errors into a compact log string."""
    lines = []
    for e in errors:
        step = e.get("step", "?")
        tool = e.get("tool", "?")
        etype = e.get("error_type", "?")
        detail = e.get("details", {})
        got = detail.get("what_was_provided", "")
        exp = detail.get("what_is_expected", "")
        line = f"  step={step} tool={tool} type={etype}"
        if got:
            line += f" | got={got!r}"
        if exp:
            line += f" | expected={exp!r}"
        lines.append(line)
    return "\n".join(lines)


def _fmt_queue(queue: list) -> str:
    """Format a queue into a compact multi-line log string."""
    lines = []
    for step in queue:
        if not isinstance(step, dict):
            lines.append(f"  {step!r}")
            continue
        idx  = step.get("step", step.get("index", "?"))
        tool = step.get("tool", "?")
        args = {k: v for k, v in step.get("args", {}).items()}
        lines.append(f"  [{idx}] {tool}  args={json.dumps(args, default=str)}")
    return "\n".join(lines)


def _call_recovery_llm(context: dict) -> str | None:
    """Call the recovery LLM once and return the raw text response."""
    from app.api.advance.gemini_stream import stream_with_thoughts

    human_message = json.dumps(context, default=str)
    config = types.GenerateContentConfig(
        system_instruction=RECOVERY_SYSTEM_PROMPT,
        temperature=0,
    )

    logger.info(
        "[Recovery] ── LLM INPUT ──────────────────────────────────\n"
        "  question      : %s\n"
        "  queue steps   : %d\n"
        "  errors        : %d\n"
        "  modules       : %s\n"
        "  candidate_tools: %s\n"
        "  schema_fields keys: %s",
        context.get("user_question", ""),
        len(context.get("original_queue", [])),
        len(context.get("errors", [])),
        context.get("modules", []),
        context.get("candidate_tools", []),
        list(context.get("schema_fields", {}).keys()),
    )
    logger.debug(
        "[Recovery] LLM full context payload:\n%s",
        textwrap.indent(json.dumps(context, indent=2, default=str), "  "),
    )

    try:
        _, raw_text, _ = stream_with_thoughts(
            contents=[{"role": "user", "parts": [{"text": human_message}]}],
            config=config,
            thought_cb=None,
        )
        return raw_text
    except Exception as exc:
        logger.warning("[Recovery] LLM call failed: %s", exc)
        return None


def attempt_recovery(
    question: str,
    queue: list,
    validation_errors: list[str],
    filter_fields: dict,
    modules: list[str],
    candidate_tools: list[str] | None = None,
) -> list | None:
    """
    Attempt to repair a failed queue using LLM-generated Python code.

    Returns the repaired (and re-validated) queue on success, or None if
    recovery is not possible or fails at any stage.
    """
    logger.info(
        "[Recovery] %s\n"
        "[Recovery] ATTEMPT STARTED\n"
        "  question       : %s\n"
        "  queue steps    : %d\n"
        "  validation errs: %d\n"
        "  modules        : %s\n"
        "  candidate_tools: %s",
        _SEP,
        question,
        len(queue),
        len(validation_errors),
        modules,
        candidate_tools,
    )

    logger.info(
        "[Recovery] ORIGINAL QUEUE:\n%s",
        _fmt_queue(queue),
    )
    logger.info(
        "[Recovery] RAW VALIDATION ERRORS:\n%s",
        "\n".join(f"  {i+1}. {e}" for i, e in enumerate(validation_errors)),
    )

    # ── Step 1: Classify errors ───────────────────────────────────────────────
    classification = classify_errors(queue, validation_errors)

    logger.info(
        "[Recovery] CLASSIFICATION:\n"
        "  has_unrecoverable: %s\n"
        "  has_recoverable  : %s\n"
        "  classified errors:\n%s",
        classification["has_unrecoverable"],
        classification["has_recoverable"],
        _fmt_errors(classification["errors"]),
    )

    if classification["has_unrecoverable"]:
        logger.info("[Recovery] ABORT — unrecoverable error detected. Recovery skipped.")
        return None

    if not classification["has_recoverable"]:
        logger.info("[Recovery] SKIP — no recoverable errors found.")
        return None

    classified_errors = classification["errors"]

    # ── Step 2: Build repair context ──────────────────────────────────────────
    context = build_repair_context(
        question, queue, classified_errors, filter_fields,
        modules=modules,
        candidate_tools=candidate_tools,
    )
    logger.info(
        "[Recovery] CONTEXT BUILT:\n"
        "  tool_contracts keys: %s\n"
        "  arg_type_rules     : %s",
        list(context.get("tool_contracts", {}).keys()),
        {k: len(v) for k, v in context.get("arg_type_rules", {}).items()},
    )

    # ── Step 3: Call LLM ──────────────────────────────────────────────────────
    raw_response = _call_recovery_llm(context)
    if raw_response is None:
        logger.warning("[Recovery] ABORT — LLM returned no response.")
        return None

    logger.info(
        "[Recovery] LLM RAW RESPONSE (%d chars):\n%s",
        len(raw_response),
        textwrap.indent(raw_response, "  "),
    )

    repair_code = _extract_code(raw_response)
    if not repair_code:
        # Secondary extraction: LLM may have returned valid Python without
        # the ```python wrapper. Look for def repair_queue directly.
        import re as _re
        fn_match = _re.search(
            r'((?:import\s+\w+\s*\n|from\s+\w+.*\n)*'
            r'\s*def\s+repair_queue\s*\(.*?\).*)',
            raw_response,
            _re.DOTALL,
        )
        if fn_match:
            repair_code = fn_match.group(1).strip()
            logger.info(
                "[Recovery] Secondary extraction succeeded — "
                "found repair_queue function without code block wrapper. "
                "(%d lines)", repair_code.count("\n") + 1,
            )
        else:
            logger.warning(
                "[Recovery] ABORT — LLM response contained no code block "
                "and no repair_queue function.\n"
                "  raw_response preview: %s",
                raw_response[:300],
            )
            return None


    logger.info(
        "[Recovery] EXTRACTED REPAIR CODE (%d lines):\n%s",
        repair_code.count("\n") + 1,
        textwrap.indent(repair_code, "  "),
    )

    # ── Step 4: Sandbox ───────────────────────────────────────────────────────
    logger.info("[Recovery] SANDBOX — starting isolated execution...")
    sandbox_result = run_sandbox(repair_code, queue, context)

    logger.info(
        "[Recovery] SANDBOX RESULT:\n"
        "  status       : %s\n"
        "  error        : %s\n"
        "  repaired_steps: %s",
        sandbox_result["status"],
        sandbox_result.get("error"),
        len(sandbox_result.get("repaired_queue") or []),
    )

    if sandbox_result["status"] == "cannot_recover":
        logger.info("[Recovery] ABORT — repair code signalled cannot_recover.")
        return None

    if sandbox_result["status"] == "error":
        logger.warning(
            "[Recovery] ABORT — sandbox execution failed.\n  error: %s",
            sandbox_result.get("error"),
        )
        return None

    repaired_queue = sandbox_result["repaired_queue"]
    logger.info(
        "[Recovery] REPAIRED QUEUE (before re-validation):\n%s",
        _fmt_queue(repaired_queue),
    )

    # ── Step 5: Re-validate ───────────────────────────────────────────────────
    logger.info("[Recovery] RE-VALIDATION — running _validate_queue on repaired queue...")
    try:
        from app.api.advance_dynamic.execution_agent.agent.agent import _validate_queue
        _validate_queue(repaired_queue, candidate_tools=candidate_tools)
    except ValueError as exc:
        logger.warning(
            "[Recovery] ABORT — repaired queue failed re-validation.\n  error: %s",
            exc,
        )
        return None

    logger.info(
        "[Recovery] %s\n"
        "[Recovery] SUCCESS — queue repaired and validated.\n"
        "  original steps : %d\n"
        "  repaired steps : %d",
        _SEP,
        len(queue),
        len(repaired_queue),
    )
    return repaired_queue
