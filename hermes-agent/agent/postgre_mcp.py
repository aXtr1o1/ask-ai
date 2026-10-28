"""ASK-AI read-only, user-scoped PostgreSQL MCP server.

Each @mcp.tool() function is exposed as a separate tool by FastMCP.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import uuid
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
from psycopg.conninfo import conninfo_to_dict
import yaml
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / '.env',override=False)
TOOLS_CONFIG = ROOT / 'config' / 'tools.yaml'
AGENT_CONFIG = ROOT / 'config' / 'agent.yaml'
with TOOLS_CONFIG.open(encoding='utf-8') as fh:
    config = yaml.safe_load(fh) or {}
with AGENT_CONFIG.open(encoding='utf-8') as fh:
    agent_config = yaml.safe_load(fh) or {}
profile = (agent_config.get('agent') or {}).get('profile', 'ask-ai-dev')
entry = next((x for x in config.get('tools', []) if x.get('name') == 'postgres_query' and x.get('enabled') is True and x.get('type') == 'mcp'), None)
if entry is None or entry.get('module') != 'agent.postgre_mcp':
    raise RuntimeError('Enabled postgres_query MCP configuration is missing/invalid')
security = entry.get('security') or {}
if security.get('read_only') is not True or security.get('allowed_operations') != ['SELECT']:
    raise RuntimeError('Only read-only SELECT operations are permitted')
MAX_ROWS = int(security.get('max_rows', 100))
TIMEOUT = int((entry.get('connection') or {}).get('timeout_seconds', 15))
if not 1 <= MAX_ROWS <= 1000 or not 1 <= TIMEOUT <= 120:
    raise ValueError('Invalid max_rows or timeout_seconds')
ENV_NAME = (entry.get('connection') or {}).get('database_url_env', 'DATABASE_URL')
if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', ENV_NAME):
    raise RuntimeError('database_url_env must name an environment variable')
DATABASE_URL = os.environ.get(ENV_NAME, "").strip()
EXPECTED_USER_ID = os.environ.get("ASKAI_USER_ID", "").strip()

if not EXPECTED_USER_ID.isdecimal() or int(EXPECTED_USER_ID) <= 0:
    raise RuntimeError("ASKAI_USER_ID is missing or invalid")

EXPECTED_ROLE = f"hermes_user_{int(EXPECTED_USER_ID)}"
ALLOWED_SCHEMA = f"hermes_user_{int(EXPECTED_USER_ID)}_access"

if not DATABASE_URL:
    raise RuntimeError("Tenant DATABASE_URL is missing")

connection_role = conninfo_to_dict(DATABASE_URL).get("user")

if connection_role != EXPECTED_ROLE:
    raise RuntimeError(
        f"MCP tenant mismatch: expected {EXPECTED_ROLE}, "
        f"configured {connection_role}"
    )

mcp = FastMCP('ask-ai-postgres')

# One connection per MCP process (one process per Hermes run) instead of one per tool call.
# Every call still runs inside its own BEGIN READ ONLY ... ROLLBACK with a statement timeout.
_CONNECTION: psycopg.Connection | None = None
_connection_lock = threading.Lock()


def _connection() -> psycopg.Connection:
    global _CONNECTION
    if _CONNECTION is None or _CONNECTION.closed or _CONNECTION.broken:
        _CONNECTION = psycopg.connect(DATABASE_URL, connect_timeout=TIMEOUT, autocommit=True)
    return _CONNECTION


def _drop_connection() -> None:
    global _CONNECTION
    if _CONNECTION is not None:
        try:
            _CONNECTION.close()
        except psycopg.Error:
            pass
    _CONNECTION = None


def serializable(value: Any) -> Any:
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value).hex()
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


_SQL_LOG = ROOT / 'logs' / 'mcp-sql.log'


def _log_sql(query: object) -> None:
    """Record which tool ran which SQL (first 300 characters, no parameters).

    Goes to stderr, which the gateway reads, and to logs/mcp-sql.log so the SQL stays
    inspectable even if Hermes does not pass the MCP server's stderr through.
    """
    try:
        tool = sys._getframe(2).f_code.co_name   # the @mcp.tool function that called read_sql
        text = ' '.join(str(query).split())[:300]
        line = f'[sql] user={EXPECTED_USER_ID} tool={tool} {text}'
        print(line, file=sys.stderr, flush=True)
        _SQL_LOG.parent.mkdir(exist_ok=True)
        with _SQL_LOG.open('a', encoding='utf-8') as fh:
            fh.write(f'{datetime.now().isoformat(timespec="seconds")} {line}\n')
    except Exception:
        pass   # logging must never break a query


_RESULTS_DIR = ROOT / 'logs' / 'query-results'
_KEEP_RESULTS = 8


def _keep_result(query: str, result: dict) -> None:
    """Keep each successful data query's full result for this user, for the gateway.

    Hermes cuts long tool output in its event stream, so the rows it reports are incomplete. The
    gateway reads this file after the run, matches the entries to that run's own SQL, and hands
    the complete rows to the response formatter. Only the latest few results are kept.
    """
    if not result.get('success'):
        return
    try:
        _RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        path = _RESULTS_DIR / f'{EXPECTED_USER_ID or "unknown"}.json'
        try:
            entries = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            entries = []
        entries.append({'finished_at': datetime.now().timestamp(), 'sql': query, 'columns': result.get('columns'),
                        'rows': result.get('rows'), 'row_count': result.get('row_count'),
                        'truncated': result.get('truncated')})
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(entries[-_KEEP_RESULTS:], default=str), encoding='utf-8')
        tmp.replace(path)
    except Exception:
        pass   # keeping a copy must never break a query


def read_sql(query: str, params: tuple = (), limit: int | None = None) -> dict:
    """Execute one result-returning statement in a read-only transaction.

    PostgreSQL permissions + transaction read-only are the actual security boundary.
    The SQL text check is only a supplementary guard, not a SQL parser.
    """
    _log_sql(query)
    if not isinstance(query, str) or not query.strip():
        return {'success': False, 'error': 'Empty query'}
    if len(query) > 30000:
        return {'success': False, 'error': 'Query too long'}
    if not re.match(r'^\s*(SELECT|WITH)\b', query, re.IGNORECASE):
        return {'success': False, 'error': 'Only SELECT / WITH queries are accepted'}
    limit = min(MAX_ROWS, max(1, limit or MAX_ROWS))
    with _connection_lock:
        # The second pass only happens when the connection itself was found broken
        # (for example closed by the server while idle). A query error such as a statement
        # timeout is returned as-is and never retried.
        for attempt in (1, 2):
            reused = _CONNECTION is not None and not _CONNECTION.closed
            try:
                conn = _connection()
                with conn.cursor() as cur:
                    cur.execute('BEGIN READ ONLY')
                    try:
                        cur.execute('SELECT set_config(%s, %s, true)', ('statement_timeout', str(TIMEOUT * 1000)))
                        cur.execute(query, params, prepare=True)
                        if cur.description is None:
                            raise ValueError('Query must return rows')
                        columns = [c.name for c in cur.description]
                        records = cur.fetchmany(limit + 1)
                        return {'success': True, 'columns': columns, 'row_count': min(len(records), limit),
                                'rows': [{name: serializable(value) for name, value in zip(columns, record)}
                                         for record in records[:limit]], 'truncated': len(records) > limit}
                    finally:
                        try:
                            cur.execute('ROLLBACK')
                        except psycopg.Error:
                            pass  # connection already unusable; handled below
            except (psycopg.Error, ValueError) as exc:
                broken = _CONNECTION is None or _CONNECTION.closed or _CONNECTION.broken
                if broken:
                    _drop_connection()
                if broken and reused and attempt == 1:
                    continue   # an idle connection that went stale; a fresh connect failing is not retried
                return {'success': False, 'error': str(exc)}


@mcp.tool(description=(
    f'List the schemas this database role can read. Takes no arguments. Your data views are normally all in '
    f'the single schema {ALLOWED_SCHEMA}, so this call is rarely needed. Returns rows with schema_name.'
))
def list_schemas() -> dict:
    """List PostgreSQL schemas visible to the authenticated database role. Start here for unfamiliar data."""
    return read_sql('''SELECT schema_name FROM information_schema.schemata
                       WHERE schema_name NOT IN ('pg_catalog','information_schema')
                         AND schema_name NOT LIKE 'pg_toast%'
                       ORDER BY schema_name''')


@mcp.tool(description=(
    f'List the views/tables in a schema. Arguments: schema (defaults to {ALLOWED_SCHEMA}), and search '
    f'(optional case-insensitive part of the name; leave empty to list everything). '
    f'Returns rows with table_schema, table_name, table_type.'
))
def list_tables(schema: str = ALLOWED_SCHEMA, search: str = '') -> dict:
    """List authorized tables/views in a schema, optionally filtering by name (case-insensitive substring)."""
    return read_sql('''SELECT table_schema, table_name, table_type
                       FROM information_schema.tables
                       WHERE table_schema = %s AND (%s = '' OR table_name ILIKE '%%' || %s || '%%')
                       ORDER BY table_name''', (schema, search, search))


@mcp.tool(description=(
    f'Show the columns of one view/table. Arguments: schema (use {ALLOWED_SCHEMA}) and table (the exact, '
    f'case-sensitive name as returned by list_tables). Returns column_name, data_type, is_nullable, '
    f'column_default and ordinal_position for each column.'
))
def describe_table(schema: str, table: str) -> dict:
    """Describe a table/view: columns, types, nullability, and defaults. Use before writing SQL."""
    return read_sql('''SELECT column_name, data_type, is_nullable, column_default, ordinal_position
                       FROM information_schema.columns
                       WHERE table_schema = %s AND table_name = %s
                       ORDER BY ordinal_position''', (schema, table))


@mcp.tool(description=(
    'Find views and columns whose NAME contains a word (case-insensitive part of a name). '
    'Argument: term, up to 100 characters, for example a business word or a synonym of it. '
    'Returns table_schema, table_name, column_name and data_type for every match.'
))
def search_schema(term: str) -> dict:
    """Search accessible table AND column names for a business term; try synonyms such as ticket/incident/request for complaint."""
    if not term or len(term) > 100:
        return {'success': False, 'error': 'Provide a search term up to 100 characters'}
    return read_sql('''SELECT DISTINCT c.table_schema, c.table_name, c.column_name, c.data_type
                       FROM information_schema.columns c
                       WHERE c.table_schema NOT IN ('pg_catalog','information_schema')
                         AND (c.table_name ILIKE '%%' || %s || '%%'
                              OR c.column_name ILIKE '%%' || %s || '%%')
                       ORDER BY c.table_schema, c.table_name, c.column_name''', (term, term))


@mcp.tool(description=(
    f'List declared foreign keys. Arguments: schema (use {ALLOWED_SCHEMA}) and optional table (exact name, '
    f'or empty for all). Views usually have no declared foreign keys, so an empty result is normal; '
    f'it does not mean the data is unrelated.'
))
def get_relationships(schema: str, table: str = '') -> dict:
    """Find foreign keys for accessible tables; views may have no declared foreign keys."""
    return read_sql('''SELECT tc.table_schema, tc.table_name, kcu.column_name,
                              ccu.table_schema AS referenced_schema,
                              ccu.table_name AS referenced_table,
                              ccu.column_name AS referenced_column
                       FROM information_schema.table_constraints tc
                       JOIN information_schema.key_column_usage kcu
                         ON tc.constraint_catalog = kcu.constraint_catalog
                        AND tc.constraint_schema = kcu.constraint_schema
                        AND tc.constraint_name = kcu.constraint_name
                       JOIN information_schema.constraint_column_usage ccu
                         ON tc.constraint_catalog = ccu.constraint_catalog
                        AND tc.constraint_schema = ccu.constraint_schema
                        AND tc.constraint_name = ccu.constraint_name
                       WHERE tc.constraint_type = 'FOREIGN KEY'
                         AND tc.table_schema = %s
                         AND (%s = '' OR tc.table_name = %s)
                       ORDER BY tc.table_name, kcu.column_name''', (schema, table, table))


@mcp.tool(description=(
    f'Run ONE read-only SELECT (or WITH ... SELECT) and return its rows. Argument: query, the full SQL text. '
    f'Name every view with its schema and exact quoted name: {ALLOWED_SCHEMA}."ViewName". '
    f'Results are capped at {MAX_ROWS} rows: the response has success, columns, row_count, rows and a '
    f'"truncated" flag; if truncated is true more rows exist than were returned, so use COUNT(*) or an '
    f'aggregate for totals instead of listing rows. '
    f'Example: SELECT COUNT(*) AS total FROM {ALLOWED_SCHEMA}."ViewName". '
    f'Data changes, permission changes and session settings are not allowed.'
))
def postgres_query(query: str) -> dict:
    """Run one read-only SELECT against permitted PostgreSQL objects. Discover schema first; never guess column names.

    Use the authorized hermes_access views where available. Results are limited and may be truncated.
    Never attempt to change data, permissions, session settings, or bypass tenant scoping.

    Usage: pass the full SQL text as `query`; it returns columns, rows, row_count and a `truncated` flag.
    Example: SELECT "StatusName", COUNT(*) AS total FROM <schema>.<view> GROUP BY "StatusName"
    """
    result = read_sql(query)
    _keep_result(query, result)
    return result


def register_with_hermes(profile_name: str | None = None) -> int:
    python = sys.executable
    target_profile = profile_name or profile
    cmd = [
        'hermes', '-p', target_profile, 'mcp', 'add', 'postgres-query',
        '--command', python,
        '--env',
        f'PROJECT_HOME={ROOT}',
        f'PYTHONPATH={ROOT}',
        '--connect-timeout', '30',
        '--args', '-m', 'agent.postgre_mcp',
        
    ]
    env = os.environ.copy()
    env['PYTHONPATH'] = os.pathsep.join(p for p in (str(ROOT), env.get('PYTHONPATH', '')) if p)
    env['PROJECT_HOME'] = str(ROOT)
    print('Registering MCP server with six tools for profile:', target_profile)
    try:
        subprocess.run(cmd, cwd=ROOT, env=env, check=True,)
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f'Registration failed: {exc}', file=sys.stderr)
        return 1
    print(f'Check: hermes -p {target_profile} mcp list')
    print(f'Test:  hermes -p {target_profile} mcp test postgres-query')
    return 0


def main() -> int:
    args = sys.argv[1:]
    if not args:
        mcp.run(transport='stdio')
        return 0
    if args[0] != '--register':
        print(
            'Usage: python -m agent.postgre_mcp [--register [--profile PROFILE]]',
            file=sys.stderr,
        )
        return 2
    if len(args) == 1:
        return register_with_hermes()
    if len(args) == 3 and args[1] == '--profile' and args[2]:
        return register_with_hermes(args[2])
    print(
        'Usage: python -m agent.postgre_mcp '
        '[--register [--profile PROFILE]]',
        file=sys.stderr,
    )
    return 2


if __name__ == '__main__':
    sys.exit(main())
