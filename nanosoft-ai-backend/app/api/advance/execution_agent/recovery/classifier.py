"""
recovery/classifier.py — Error classification for the recovery system.

Takes the raw list of validation error strings from _validate_queue() and
classifies each one into a structured error dict with:
  - step: int
  - tool: str
  - error_type: enum string (see ERROR_TYPES)
  - is_unrecoverable: bool
  - details: dict { what_was_provided, what_is_expected }

Only functions, no classes.
"""
from __future__ import annotations

import re


# Canonical error type identifiers
ERROR_TYPES = {
    "MISSING_REQUIRED_ARG",
    "INVALID_ARG_VALUE",
    "WRONG_ARG_TYPE",
    "WRONG_REF_KEY",
    "WRONG_REF_STEP",
    "WRONG_DATA_SHAPE",
    "TOOL_DATA_INCOMPATIBILITY",
    "FIELD_LINEAGE_VIOLATION",
    "UNKNOWN_TOOL",
    "UNKNOWN_ARG",       # arg name not in tool's required or optional list
}

# Pattern: "Step N (tool_name): ..."
_STEP_PATTERN = re.compile(r"Step (\d+) \(([^)]+)\):(.*)", re.DOTALL)

# Patterns for extracting Got/Expected from formatted errors
_GOT_PATTERN      = re.compile(r"Got:\s*(.+?)(?:\.|$)", re.DOTALL)
_EXPECTED_PATTERN = re.compile(r"Expected:\s*(.+?)(?:\.|$)", re.DOTALL)


def _parse_step_tool(error_msg: str) -> tuple[int | None, str | None, str]:
    """Extract (step_index, tool_name, remainder) from a standard error message."""
    m = _STEP_PATTERN.match(error_msg.strip())
    if m:
        return int(m.group(1)), m.group(2).strip(), m.group(3).strip()
    return None, None, error_msg.strip()


def _extract_got_expected(text: str) -> tuple[str, str]:
    got = ""
    expected = ""
    m = _GOT_PATTERN.search(text)
    if m:
        got = m.group(1).strip()
    m = _EXPECTED_PATTERN.search(text)
    if m:
        expected = m.group(1).strip()
    return got, expected


def _classify_single(error_msg: str) -> dict:
    """Classify a single validation error string into a structured dict."""
    step_idx, tool_name, remainder = _parse_step_tool(error_msg)
    got, expected = _extract_got_expected(remainder)

    lower = remainder.lower()

    if "missing required argument" in lower:
        error_type = "MISSING_REQUIRED_ARG"
    elif "invalid enum value" in lower:
        error_type = "INVALID_ARG_VALUE"
    elif "must be a list" in lower or "must be a scalar" in lower or "must be a string" in lower:
        error_type = "WRONG_ARG_TYPE"
    elif "not a valid output" in lower or "valid output" in lower:
        error_type = "WRONG_REF_KEY"
    elif any(phrase in lower for phrase in [
        "does not exist before step",
        "cannot parse step reference",
        "forward reference",
        "step index",
        "referenced step",
        "does not exist in queue",
        "invalid step reference",
    ]):
        error_type = "WRONG_REF_STEP"
    elif "expects a scalar but references a list" in lower:
        error_type = "WRONG_DATA_SHAPE"
    elif "must reference output from" in lower or "references scalar output key" in lower \
            or "no valid upstream step exists" in lower:
        error_type = "TOOL_DATA_INCOMPATIBILITY"
    elif "invalid data dependency" in lower or "not available in" in lower:
        error_type = "FIELD_LINEAGE_VIOLATION"
    elif "not defined for this tool" in lower or "not in tool's required or optional" in lower:
        error_type = "UNKNOWN_ARG"
    elif "not in candidate_tools" in lower or "unknown tool" in lower:
        error_type = "UNKNOWN_TOOL"
    else:
        error_type = "MISSING_REQUIRED_ARG"  # safe default

    # is_unrecoverable: only for truly unfixable situations
    is_unrecoverable = error_type == "UNKNOWN_TOOL"

    # TOOL_DATA_INCOMPATIBILITY is unrecoverable only when data= is structurally
    # incompatible (forecast_linear pointing to wrong tool) and no substitution exists
    # Only block when no valid upstream step can satisfy the input — i.e. the
    # incompatibility is structural, not just a wrong reference that can be fixed.
    # "must reference output from" messages ARE fixable: the LLM just needs to
    # point data= at the correct upstream step.
    if error_type == "TOOL_DATA_INCOMPATIBILITY" and "no valid upstream step exists" in lower:
        is_unrecoverable = True

    return {
        "step":             step_idx,
        "tool":             tool_name,
        "error_type":       error_type,
        "is_unrecoverable": is_unrecoverable,
        "details": {
            "what_was_provided": got,
            "what_is_expected":  expected,
            "raw_message":       error_msg,
        },
    }


def classify_errors(queue: list, validation_errors: list[str]) -> dict:
    """
    Classify each validation error from _validate_queue() into a structured dict.

    Returns:
        {
            "has_recoverable":   bool,
            "has_unrecoverable": bool,
            "errors":            list of classified error dicts,
        }
    """
    classified = [_classify_single(e) for e in validation_errors]

    has_unrecoverable = any(e["is_unrecoverable"] for e in classified)
    has_recoverable   = any(not e["is_unrecoverable"] for e in classified)

    return {
        "has_recoverable":   has_recoverable,
        "has_unrecoverable": has_unrecoverable,
        "errors":            classified,
    }
