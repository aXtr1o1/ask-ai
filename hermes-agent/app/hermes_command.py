"""Build the command that starts a Hermes run.

By default a run goes through agent/hermes_thoughts.py, which is the normal Hermes CLI plus one
addition: the model's thought summaries are included in the stream as `reasoning` records.
If the launcher cannot be used (Hermes's Python is not found, or thoughts are switched off with
HERMES_STREAM_THOUGHTS=false) the plain `hermes` command is used, exactly as before.
"""
from __future__ import annotations

import logging
import os
import re
import shutil
from functools import lru_cache
from pathlib import Path

from config.settings import HERMES_EXECUTABLE

log = logging.getLogger("askai")

LAUNCHER = Path(__file__).resolve().parent.parent / "agent" / "hermes_thoughts.py"


def _truthy(value: str | None, default: bool) -> bool:
    if value is None or not value.strip():
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@lru_cache(maxsize=1)
def _hermes_python() -> str | None:
    """The Python interpreter that Hermes itself runs on (the launcher must use the same one)."""
    explicit = os.environ.get("HERMES_PYTHON")
    if explicit and Path(explicit).is_file():
        return explicit
    found = shutil.which(HERMES_EXECUTABLE)
    if not found:
        return None
    # Windows: hermes.cmd starts `"<python>" -I -c ...`; Linux/macOS: the script's shebang names it.
    for candidate in (Path(found).with_suffix(".cmd"), Path(found)):
        try:
            head = candidate.read_bytes()[:800].decode("utf-8", "ignore")
        except OSError:
            continue
        match = (
            re.search(r'^\s*"([^"\r\n]*python[^"\r\n]*\.exe)"', head, re.MULTILINE | re.IGNORECASE)
            or re.match(r"#!\s*(\S*python\S*)", head)
        )
        if match and Path(match.group(1)).is_file():
            return match.group(1)
    return None


@lru_cache(maxsize=1)
def thoughts_enabled() -> bool:
    if not _truthy(os.environ.get("HERMES_STREAM_THOUGHTS"), True):
        log.info("[hermes] thought streaming is switched off (HERMES_STREAM_THOUGHTS)")
        return False
    if not LAUNCHER.is_file():
        log.warning("[hermes] thoughts launcher missing at %s; using plain hermes", LAUNCHER)
        return False
    if _hermes_python() is None:
        log.warning("[hermes] could not find Hermes's Python (set HERMES_PYTHON); using plain hermes, no thoughts")
        return False
    log.info("[hermes] thought streaming on: launcher=%s python=%s", LAUNCHER.name, _hermes_python())
    return True


def hermes_command(args: list[str]) -> list[str]:
    """The full command for `hermes <args>`, with thought streaming when it is available."""
    if thoughts_enabled():
        return [_hermes_python(), "-I", str(LAUNCHER), *args]
    return [HERMES_EXECUTABLE, *args]
