"""
recovery/sandbox_worker.py — Isolated worker function for sandbox execution.

This module must be importable at the top level so multiprocessing spawn
can pickle it. It contains only the worker function — no classes, no lambdas.
"""


ALLOWED_BUILTINS = (
    "len", "range", "enumerate", "isinstance", "dict", "list", "set",
    "tuple", "str", "int", "float", "bool", "min", "max", "sorted",
    "any", "all", "zip", "copy", "math",
)


def worker(repair_code: str, queue: list, context: dict, out_queue) -> None:
    """
    Execute the repair_code string in a restricted environment and put the
    result into out_queue.

    Called inside a spawned subprocess — never called directly.
    """
    import copy
    import math

    builtins_map = {
        "len": len, "range": range, "enumerate": enumerate,
        "isinstance": isinstance, "dict": dict, "list": list,
        "set": set, "tuple": tuple, "str": str, "int": int,
        "float": float, "bool": bool, "min": min, "max": max,
        "sorted": sorted, "any": any, "all": all, "zip": zip,
        "copy": copy, "math": math,
    }

    local_ns: dict = {}
    try:
        exec(repair_code, {"__builtins__": builtins_map}, local_ns)  # noqa: S102
        result = local_ns["repair_queue"](queue, context)
        out_queue.put({"ok": True, "result": result})
    except Exception as exc:
        out_queue.put({"ok": False, "error": f"{type(exc).__name__}: {exc}"})
