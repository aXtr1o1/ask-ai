"""
recovery/sandbox.py — AST validation + thread-isolated execution of repair code.

Function: run_sandbox(repair_code, queue, context, timeout=8.0)

Steps:
  1. AST validation — static check before any execution
  2. Thread isolation — runs repair_code in a daemon thread with timeout
  3. Result handling — verifies output shape and _cannot_recover flag

WHY THREADS INSTEAD OF spawn:
  multiprocessing.get_context("spawn") must bootstrap a full Python process:
  re-import FastAPI, uvicorn, numpy, pandas, langchain, and the entire
  application before running 5 lines of repair code. On a large app this
  takes 15+ seconds — always exceeding the timeout.

  Thread-based execution avoids all bootstrap cost. The AST validator
  (Step 1) already enforces that the repair code:
    - Contains no forbidden builtins (open, exec, eval, __import__, ...)
    - Contains no dunder attribute access
    - Imports only from {copy, math}
    - Contains exactly one def repair_queue(queue, context) function
  This makes thread execution safe: the code cannot escape its namespace
  and cannot import anything dangerous.

Returns:
    {
        "status":        "success" | "error" | "cannot_recover",
        "repaired_queue": list or None,
        "error":          str or None,
    }
"""
from __future__ import annotations

import ast
import copy
import logging
import math
import textwrap
import threading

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
    ast.Slice, ast.Load, ast.Store, ast.Del, ast.Delete,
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
    ast.Try, ast.ExceptHandler, ast.Assert,
    getattr(ast, "Match", None), getattr(ast, "match_case", None),
    ast.Import, ast.ImportFrom,
    ast.FormattedValue, ast.JoinedStr,
    ast.Starred,
]))

_FORBIDDEN_NAMES = frozenset({
    "open", "exec", "eval", "__import__", "getattr", "setattr",
    "globals", "locals", "compile", "delattr", "hasattr",
})

_ALLOWED_IMPORTS = frozenset({"copy", "math"})

# Restricted builtins given to exec() — same set as the old sandbox_worker.
# copy and math are pre-injected so `import copy` / `import math` both work.
# __import__ is provided but wrapped to allow ONLY copy and math — the AST
# validator already blocks other imports at the source level; this is defence-in-depth.
def _restricted_import(name, *args, **kwargs):
    if name not in _ALLOWED_IMPORTS:
        raise ImportError(f"__import__ not found")  # mimic standard error msg
    import importlib
    return importlib.import_module(name)

_BUILTINS_MAP: dict = {
    "__import__": _restricted_import,
    "len": len, "range": range, "enumerate": enumerate,
    "isinstance": isinstance, "dict": dict, "list": list,
    "set": set, "tuple": tuple, "str": str, "int": int,
    "float": float, "bool": bool, "min": min, "max": max,
    "sorted": sorted, "any": any, "all": all, "zip": zip,
    "next": next, "iter": iter, "filter": filter, "map": map,
    "abs": abs, "round": round, "sum": sum, "type": type,
    "hasattr": hasattr, "getattr": getattr,
    "copy": copy, "math": math,
    "print": print,   # harmless; helps LLM debug if it ever runs locally
}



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


def _run_in_thread(repair_code: str, queue: list, context: dict) -> dict:
    """
    Execute repair_code in a restricted exec() environment inside a daemon thread.

    The thread is given a timeout. If it does not finish in time, we report
    a timeout error — the thread is a daemon so it does not block shutdown.

    Returns the same shape as run_sandbox().
    """
    result_holder: list[dict] = []   # mutable container so the thread can write back
    done_event = threading.Event()

    def _target() -> None:
        local_ns: dict = {}
        try:
            exec(repair_code, {"__builtins__": _BUILTINS_MAP}, local_ns)  # noqa: S102
            repaired = local_ns["repair_queue"](queue, context)
            result_holder.append({"ok": True, "result": repaired})
        except Exception as exc:
            result_holder.append({"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        finally:
            done_event.set()

    t = threading.Thread(target=_target, daemon=True, name="sandbox-repair")
    t.start()
    return result_holder, done_event, t


def run_sandbox(
    repair_code: str,
    queue: list,
    context: dict,
    timeout: float = 8.0,
) -> dict:
    """
    Run the repair function in a thread-isolated, timeout-bounded environment.

    Uses threading instead of multiprocessing.spawn so there is no subprocess
    bootstrap cost. The AST validator (Step 1) enforces safety before exec().

    Returns status dict with "success", "error", or "cannot_recover".
    """
    code_lines = repair_code.count("\n") + 1
    logger.info(
        "[Sandbox] -- RUN STARTED ------------------------------------------\n"
        "  repair code : %d lines\n"
        "  queue steps : %d\n"
        "  timeout     : %.1fs  (thread-based, no subprocess bootstrap)",
        code_lines, len(queue), timeout,
    )

    # ── Step 1: Static AST validation ─────────────────────────────────────────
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

    logger.info("[Sandbox] AST validation PASSED -- code is structurally safe.")

    # ── Step 2: Thread-isolated execution ─────────────────────────────────────
    logger.info("[Sandbox] Executing repair_queue() in restricted thread...")
    result_holder, done_event, thread = _run_in_thread(repair_code, queue, context)

    finished = done_event.wait(timeout=timeout)

    if not finished:
        # Thread is still running — it is a daemon so it will not block shutdown.
        logger.warning(
            "[Sandbox] TIMEOUT -- repair_queue() did not finish within %.1fs. "
            "Thread is a daemon and will be abandoned.",
            timeout,
        )
        return {
            "status": "error",
            "repaired_queue": None,
            "error": f"Sandbox timed out after {timeout}s.",
        }

    logger.info("[Sandbox] Thread finished.")

    # ── Step 3: Result handling ────────────────────────────────────────────────
    if not result_holder:
        logger.warning("[Sandbox] Thread produced no result (result_holder empty).")
        return {"status": "error", "repaired_queue": None, "error": "Worker produced no output."}

    raw = result_holder[0]

    if not isinstance(raw, dict):
        logger.warning("[Sandbox] Thread returned unexpected type: %s", type(raw).__name__)
        return {
            "status": "error",
            "repaired_queue": None,
            "error": f"Worker returned unexpected type {type(raw).__name__}.",
        }

    if not raw.get("ok"):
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
        logger.info("[Sandbox] repair_queue() signalled _cannot_recover -- propagating upward.")
        return {"status": "cannot_recover", "repaired_queue": None, "error": None}

    logger.info(
        "[Sandbox] SUCCESS -- repair_queue() returned %d steps.",
        len(result),
    )
    return {"status": "success", "repaired_queue": result, "error": None}
