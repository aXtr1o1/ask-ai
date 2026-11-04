import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# These tests import the gateway, which needs the packages in Hermes's own environment (psycopg and
# others). In another Python they cannot be collected, so say so instead of failing 15 imports.
try:
    import psycopg  # noqa: F401
    _HERMES_ENV = True
except ImportError:
    _HERMES_ENV = False
    collect_ignore_glob = ["test_*.py"]


def pytest_report_header(config):
    if not _HERMES_ENV:
        return ("hermes-agent tests skipped: this Python has no 'psycopg'. "
                "Run them with Hermes's environment: cd hermes-agent; .venv\Scripts\python -m pytest")
