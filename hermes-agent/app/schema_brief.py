"""Compact per-tenant schema brief for the Hermes prompt.

Built from information_schema plus a small row sample of the tenant's OWN views, read
with the tenant's own database role, so it can only describe what that user is allowed to
see. No table or column names are hardcoded: everything comes from the database.

Purpose: let the model start from a map of the user's data instead of spending model steps
discovering it. The brief is orientation only; the prompt tells the model to verify it.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import psycopg

from app.provisioning import get_tenant_database_url

log = logging.getLogger("askai")

CACHE_TTL_SECONDS = 1800          # a brief is reused for 30 minutes
MAX_BRIEF_CHARS = 9000            # about 2,250 tokens
SAMPLE_ROWS = 200                 # rows read per view to learn which columns carry data
BUILD_BUDGET_SECONDS = 10.0       # stop sampling after this long; remaining views list columns only
VIEW_STATEMENT_TIMEOUT_MS = 2500
WORKERS = 4                       # views are sampled in parallel, each worker on its own connection
MAX_VALUES_SHOWN = 3              # distinct values shown for a category-like column
MAX_VALUE_CHARS = 12
CATEGORY_MAX_DISTINCT = 15        # distinct values (in the sample) up to which a column is category-like

_DATE_TEXT = re.compile(r"^\d{4}-\d{2}-\d{2}")
_cache: dict[int, tuple[float, str]] = {}
_refreshing: set[int] = set()
_lock = threading.Lock()


def invalidate_schema_brief(user_id: int) -> None:
    """Drop the cached brief (call after provisioning rebuilds a user's views)."""
    with _lock:
        _cache.pop(user_id, None)


def _refresh_in_background(user_id: int) -> None:
    try:
        brief = _build_brief(user_id)
        with _lock:
            _cache[user_id] = (time.monotonic(), brief)
    except Exception:
        log.exception("[schema_brief] background refresh failed for user_id=%s", user_id)
    finally:
        with _lock:
            _refreshing.discard(user_id)


def get_schema_brief(user_id: int, wait_seconds: float = 3.0) -> str:
    """Return the brief for a user, or "" when it is not available (callers treat that as normal).

    Fresh cache: returned at once. Expired cache: the old brief is returned at once and a
    refresh runs in the background. Nothing cached yet: a build starts in the background and
    this call waits at most `wait_seconds` for it; if it is not ready the request simply goes
    without the brief and the finished build serves the next request.
    """
    with _lock:
        cached = _cache.get(user_id)
        if cached and time.monotonic() - cached[0] < CACHE_TTL_SECONDS:
            return cached[1]
        if user_id not in _refreshing:
            _refreshing.add(user_id)
            threading.Thread(target=_refresh_in_background, args=(user_id,), daemon=True).start()
        if cached:
            return cached[1]
    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline:
        time.sleep(0.1)
        with _lock:
            cached = _cache.get(user_id)
            if cached:
                return cached[1]
            if user_id not in _refreshing:
                return ""                      # the build ended without producing a brief
    return ""


def _is_text(data_type: str) -> bool:
    return data_type in ("text", "character varying", "character")


def _is_date(data_type: str) -> bool:
    return data_type.startswith("timestamp") or data_type == "date"


def _short(value: object) -> str:
    text = " ".join(str(value).split())
    return text if len(text) <= MAX_VALUE_CHARS else text[: MAX_VALUE_CHARS - 2] + ".."


def _describe_view(name: str, columns: list[tuple[str, str]], rows: list[tuple] | None,
                   row_count: int | None) -> str:
    """One compact line for a view."""
    header = f'"{name}"' + (f" ({row_count} rows)" if row_count is not None else "")
    if not rows:
        # Nothing sampled: list a few column names so the view is still discoverable.
        return f"- {header}: " + ", ".join(f'"{c}"' for c, _ in columns[:10])

    dates, flags, categories, others = [], [], [], []
    for index, (col, dtype) in enumerate(columns):
        values = [r[index] for r in rows]
        filled = [v for v in values if v not in (None, "")]
        if len(filled) < max(1, int(len(values) * 0.2)):
            continue                                   # almost always empty: not worth the tokens
        if _is_date(dtype):
            dates.append(f'"{col}"')
        elif dtype == "boolean":
            flags.append(f'"{col}"')
        elif _is_text(dtype):
            if all(_DATE_TEXT.match(str(v)) for v in filled):
                dates.append(f'"{col}" (text)')        # dates stored as text
                continue
            if all(str(v).isdigit() for v in filled):
                continue                               # numeric codes/identifiers held as text
            distinct = list(dict.fromkeys(_short(v) for v in filled))
            if 2 <= len(distinct) <= CATEGORY_MAX_DISTINCT and len(distinct) < len(filled):
                more = ".." if len(distinct) > MAX_VALUES_SHOWN else ""
                categories.append(f'"{col}" ({", ".join(distinct[:MAX_VALUES_SHOWN])}{more})')
            elif len(distinct) > 1:
                others.append(f'"{col}"')
        elif len(set(map(str, filled))) < len(filled):
            others.append(f'"{col}"')                  # numeric measure with repeated values, not a key

    parts = []
    if others:
        parts.append("columns: " + ", ".join(others[:8]))
    if dates:
        parts.append("dates: " + ", ".join(dates[:4]))
    if categories:
        parts.append("categories: " + "; ".join(categories[:8]))
    if flags:
        parts.append("flags: " + ", ".join(flags[:4]))
    return f"- {header}: " + " | ".join(parts)


def _sample_view(url: str, schema: str, name: str, deadline: float) -> tuple[str, int | None, list[tuple] | None]:
    """Row count and a small sample for one view (one round trip). Failures degrade to columns only."""
    if time.monotonic() > deadline:
        return name, None, None
    ident = f'"{schema}"."{name}"'
    try:
        with psycopg.connect(url, connect_timeout=10, autocommit=True) as conn:
            conn.execute("BEGIN READ ONLY")
            try:
                conn.execute(f"SET LOCAL statement_timeout = {VIEW_STATEMENT_TIMEOUT_MS}")
                result = conn.execute(
                    f"WITH s AS (SELECT * FROM {ident} LIMIT {SAMPLE_ROWS}) "
                    f"SELECT (SELECT count(*) FROM {ident}) AS _n, s.* FROM s"
                ).fetchall()
            finally:
                conn.execute("ROLLBACK")
    except psycopg.Error:
        return name, None, None
    if not result:
        return name, 0, []
    return name, result[0][0], [row[1:] for row in result]


def _build_brief(user_id: int) -> str:
    started = time.monotonic()
    schema = f"hermes_user_{user_id}_access"
    url = get_tenant_database_url(user_id)   # the tenant's own role: it only sees what it may read
    with psycopg.connect(url, connect_timeout=10, autocommit=True) as conn:
        cols = conn.execute(
            """SELECT table_name, column_name, data_type
                 FROM information_schema.columns
                WHERE table_schema = %s
                ORDER BY table_name, ordinal_position""",
            (schema,),
        ).fetchall()
    views: dict[str, list[tuple[str, str]]] = {}
    for table, column, dtype in cols:
        views.setdefault(table, []).append((column, dtype))
    # Provisioning filters a view to the tenant by its user_id column. A view without that
    # column is not scoped to this user, so it is not advertised to the model.
    views = {name: view_cols for name, view_cols in views.items()
             if any(c == "user_id" for c, _ in view_cols)}

    deadline = started + BUILD_BUDGET_SECONDS
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        sampled = list(pool.map(lambda n: _sample_view(url, schema, n, deadline), views))

    with_data, empty_names = [], []
    seen: dict[tuple, int] = {}          # column signature -> index in with_data (same-shape views)
    aliases: dict[int, list[str]] = {}
    for name, row_count, rows in sampled:
        if row_count == 0:
            empty_names.append(f'"{name}"')
            continue
        signature = tuple(c for c, _ in views[name])
        if signature in seen:
            aliases.setdefault(seen[signature], []).append(f'"{name}"')   # same columns: just note it
            continue
        seen[signature] = len(with_data)
        with_data.append((row_count or 0, _describe_view(name, views[name], rows, row_count)))
    with_data = [
        (count, line + (f" (also available as {', '.join(aliases[i])})" if i in aliases else ""))
        for i, (count, line) in enumerate(with_data)
    ]

    # Views that hold the most data first; empty views are only named at the end.
    with_data.sort(key=lambda item: item[0], reverse=True)
    out = [f'Views you can query, in schema "{schema}" (qualify names like "{schema}"."ViewName"; '
           "row counts and values come from a recent sample):"]
    size = len(out[0])
    for _, line in with_data:
        if size + len(line) + 1 > MAX_BRIEF_CHARS:
            out.append("- (more views omitted; discover them if the question needs them)")
            break
        out.append(line)
        size += len(line) + 1
    if empty_names and size + 40 < MAX_BRIEF_CHARS:
        out.append("Empty views: " + ", ".join(empty_names[:20]))
    brief = "\n".join(out)
    log.info("[schema_brief] user_id=%s views=%s chars=%s built_in=%.1fs",
             user_id, len(views), len(brief), time.monotonic() - started)
    return brief
