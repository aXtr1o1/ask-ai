"""
recovery/sandbox.py — AST validation + process-isolated execution of repair code.

Function: run_sandbox(repair_code, queue, context, timeout=15.0)

Steps:
  1. AST validation — static check before any execution
  2. Process isolation — runs repair_code in a spawned subprocess
  3. Result handling — verifies output shape and _cannot_recover flag

Returns:
    {
        "status":        "success" | "error" | "cannot_recover",
        "repaired_queue": list or None,
        "error":          str or None,
    }
"""
from __future__ import annotations

import ast
import logging
import multiprocessing
import textwrap

logger = logging.getLogger("advance.execution.recovery.sandbox")


# AST node types that are safe to allow in repair code.
# Uses getattr(..., None) + filter(None, ...) so this works on both Python 3.11
# and Python 3.12+ where ast.Num, ast.Str, ast.Bytes, ast.NameConstant,
# ast.Ellipsis, ast.Index, and ast.ExtSlice were removed.
_ALLOWED_NODES = frozenset(filter(None, [
    ast.Module, ast.FunctionDef, ast.arguments, ast.arg,
    ast.Return, ast.Assign, ast.AugAssign, ast.AnnAssign,
    ast.For, ast.While, ast.If, ast.With,
    ast.Expr, ast.Call, ast.Attribute, ast.Subscript,
    ast.Slice, ast.Load, ast.Store, ast.Del,
    ast.Constant,
    getattr(ast, "Num", None),
    getattr(ast, "Str", None),
    getattr(ast, "Bytes", None),
    getattr(ast, "NameConstant", None),
    getattr(ast, "Ellipsis", None),
    getattr(ast, "Index", None),
    getattr(ast, "ExtSlice", None),
    ast.Name, ast.List, ast.Tuple, ast.Set, ast.Dict,
    ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Pow,
    ast.FloorDiv, ast.BitAnd, ast.BitOr, ast.BitXor,
    ast.LShift, ast.RShift, ast.Invert, ast.Not, ast.UAdd, ast.USub,
    ast.And, ast.Or,
    ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE,
    ast.Is, ast.IsNot, ast.In, ast.NotIn,
    ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp,
    ast.comprehension,
    ast.IfExp, ast.Lambda,
    ast.keyword, ast.alias, ast.withitem,
    ast.Pass, ast.Break, ast.Continue,
    ast.Import, ast.ImportFrom,
    ast.FormattedValue, ast.JoinedStr,
    ast.Starred,
]))

_FORBIDDEN_NAMES = frozenset({
    "open", "exec", "eval", "__import__", "getattr", "setattr",
    "globals", "locals", "compile", "delattr", "hasattr",
})

_ALLOWED_IMPORTS = frozenset({"copy", "math"})


def _ast_validate(repair_code: str) -> str | None:
    """
    Static AST validation of the repair code.

    Returns an error string if validation fails, or None if the code is safe.
    """
    try:
        tree = ast.parse(repair_code)
    except SyntaxError as exc:
        return f"SyntaxError: {exc}"

    # Collect function definitions to verify repair_queue exists
    func_defs = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef)
    ]
    repair_fn = next((f for f in func_defs if f.name == "repair_queue"), None)
    if repair_fn is None:
        return "repair_queue function not found in repair code."

    params = [a.arg for a in repair_fn.args.args]
    if params != ["queue", "context"]:
        return f"repair_queue must have exactly parameters (queue, context). Got: {params}"

    for node in ast.walk(tree):
        node_type = type(node)
        if node_type not in _ALLOWED_NODES:
            return f"Disallowed AST node type: {node_type.__name__}"

        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name not in _ALLOWED_IMPORTS:
                    return f"Disallowed import: {alias.name}"

        if isinstance(node, ast.ImportFrom):
            if node.module not in _ALLOWED_IMPORTS:
                return f"Disallowed import from: {node.module}"

        if isinstance(node, ast.Name) and node.id in _FORBIDDEN_NAMES:
            return f"Forbidden name: {node.id}"

        if isinstance(node, ast.Attribute) and "__" in node.attr:
            return f"Dunder attribute access forbidden: {node.attr}"

        if isinstance(node, ast.Name) and "__" in node.id:
            return f"Dunder name forbidden: {node.id}"

    return None


def run_sandbox(
    repair_code: str,
    queue: list,
    context: dict,
    timeout: float = 15.0,
) -> dict:
    """
    Run the repair function in an isolated subprocess.

    Returns status dict with "success", "error", or "cannot_recover".
    """
    code_lines = repair_code.count("\n") + 1
    logger.info(
        "[Sandbox] ── RUN STARTED ──────────────────────────────────\n"
        "  repair code : %d lines\n"
        "  queue steps : %d\n"
        "  timeout     : %.1fs",
        code_lines, len(queue), timeout,
    )

    # Step 1: Static AST validation
    ast_error = _ast_validate(repair_code)
    if ast_error:
        logger.warning(
            "[Sandbox] AST VALIDATION FAILED:\n"
            "  reason: %s\n"
            "  code preview:\n%s",
            ast_error,
            textwrap.indent(repair_code[:400], "    "),
        )
        return {"status": "error", "repaired_queue": None, "error": ast_error}

    logger.info("[Sandbox] AST validation PASSED — code is structurally safe.")

    # Step 2: Process isolation
    ctx = multiprocessing.get_context("spawn")
    out_queue = ctx.Queue()

    from app.api.advance.execution_agent.recovery.sandbox_worker import worker

    proc = ctx.Process(
        target=worker,
        args=(repair_code, queue, context, out_queue),
        daemon=True,
    )

    logger.info("[Sandbox] Spawning isolated subprocess (timeout=%.1fs)...", timeout)

    # Fix 7: separate timeout handling from exception handling.
    # A `return` inside `finally` would silently override any `return` inside
    # `except`, swallowing the real exception with a misleading "timed out" message.
    # Instead we set a flag inside `finally` and check it afterwards.
    timed_out = False
    try:
        proc.start()
        logger.info("[Sandbox] Subprocess started (pid=%s) — waiting up to %.1fs.", proc.pid, timeout)
        proc.join(timeout)
    except Exception as exc:
        logger.warning("[Sandbox] Process start/join failed: %s", exc)
        if proc.is_alive():
            proc.terminate()
            proc.kill()
        return {"status": "error", "repaired_queue": None, "error": str(exc)}
    finally:
        if proc.is_alive():
            proc.terminate()
            proc.kill()
            timed_out = True

    if timed_out:
        logger.warning(
            "[Sandbox] TIMEOUT — worker did not finish within %.1fs. Process killed.",
            timeout,
        )
        return {
            "status": "error",
            "repaired_queue": None,
            "error": f"Sandbox timed out after {timeout}s.",
        }

    logger.info("[Sandbox] Subprocess finished (exit_code=%s).", proc.exitcode)

    # Step 3: Result handling
    # worker puts {"ok": True, "result": ...} or {"ok": False, "error": ...}
    if out_queue.empty():
        logger.warning("[Sandbox] Worker produced no output (empty queue). Exit code: %s", proc.exitcode)
        return {"status": "error", "repaired_queue": None, "error": "Worker produced no output."}

    try:
        raw = out_queue.get_nowait()
    except Exception as exc:
        logger.warning("[Sandbox] Failed to read worker output: %s", exc)
        return {"status": "error", "repaired_queue": None, "error": str(exc)}

    if not isinstance(raw, dict):
        logger.warning("[Sandbox] Worker returned unexpected type: %s", type(raw).__name__)
        return {
            "status": "error",
            "repaired_queue": None,
            "error": f"Worker returned unexpected type {type(raw).__name__}.",
        }

    if not raw.get("ok"):
        # Worker caught a runtime exception inside the repair function
        worker_error = raw.get("error", "Unknown worker error")
        logger.warning(
            "[Sandbox] RUNTIME ERROR in repair_queue():\n"
            "  error: %s",
            worker_error,
        )
        return {"status": "error", "repaired_queue": None, "error": worker_error}

    result = raw["result"]

    if not isinstance(result, list):
        logger.warning(
            "[Sandbox] repair_queue() returned wrong type: %s (expected list)",
            type(result).__name__,
        )
        return {
            "status": "error",
            "repaired_queue": None,
            "error": f"Repair function returned {type(result).__name__}, expected list.",
        }

    if result and isinstance(result[0], dict) and result[0].get("_cannot_recover"):
        logger.info("[Sandbox] repair_queue() signalled _cannot_recover — propagating upward.")
        return {"status": "cannot_recover", "repaired_queue": None, "error": None}

    logger.info(
        "[Sandbox] SUCCESS — repair_queue() returned %d steps.",
        len(result),
    )
    return {"status": "success", "repaired_queue": result, "error": None}
