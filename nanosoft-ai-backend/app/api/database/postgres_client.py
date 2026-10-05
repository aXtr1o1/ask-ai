"""
PostgreSQL client with thread-safe connection pooling (psycopg2 ThreadedConnectionPool).
"""
import logging
import threading
from contextlib import contextmanager
import psycopg2
from psycopg2.pool import ThreadedConnectionPool, PoolError
from psycopg2.extensions import connection
from app.config import settings

logger = logging.getLogger("postgres_client")
logger.setLevel(logging.INFO)
ch = logging.StreamHandler()
ch.setFormatter(logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s"))
if not logger.handlers:
    logger.addHandler(ch)

_pool: ThreadedConnectionPool | None = None
_pool_lock = threading.Lock()
_thread_local = threading.local()

# Backward compatibility alias
_client: connection | None = None


def _init_pool() -> ThreadedConnectionPool:
    """Initialize the ThreadedConnectionPool if not already created."""
    global _pool
    if _pool is not None:
        return _pool

    with _pool_lock:
        if _pool is None:
            if not all([settings.PG_HOST, settings.PG_DATABASE, settings.PG_USER, settings.PG_PASSWORD]):
                logger.critical("Database credentials not set in environment variables")
                raise RuntimeError("Database credentials not set in environment variables")

            min_conn = getattr(settings, "PG_POOL_MIN", 5)
            max_conn = getattr(settings, "PG_POOL_MAX", 30)

            logger.info("🔄 Initializing PostgreSQL ThreadedConnectionPool (min=%d, max=%d)...", min_conn, max_conn)
            _pool = ThreadedConnectionPool(
                minconn=min_conn,
                maxconn=max_conn,
                host=settings.PG_HOST,
                port=settings.PG_PORT,
                dbname=settings.PG_DATABASE,
                user=settings.PG_USER,
                password=settings.PG_PASSWORD,
            )
            logger.info("✅ PostgreSQL ThreadedConnectionPool initialized successfully")
    return _pool


def is_connection_alive(conn: connection) -> bool:
    """Check if a psycopg2 connection is alive and healthy."""
    if conn is None or conn.closed:
        return False
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
        return True
    except Exception:
        return False


def get_pool() -> connection:
    """Get a thread-dedicated PostgreSQL connection from the connection pool.

    Each thread receives and reuses its own isolated connection, ensuring
    concurrent threads/workers do not conflict or block each other.
    Handles stale/dead connections by refreshing from the pool.
    """
    global _client
    pool = _init_pool()

    conn = getattr(_thread_local, "conn", None)

    # Validate existing thread connection
    if conn is not None:
        if not is_connection_alive(conn):
            logger.warning("⚠️ Thread-local PostgreSQL connection dead or closed — refreshing from pool")
            try:
                pool.putconn(conn, close=True)
            except Exception:
                pass
            conn = None
            _thread_local.conn = None

    if conn is None:
        try:
            conn = pool.getconn()
            conn.autocommit = False
            _thread_local.conn = conn
            _client = conn  # keep alias alive
        except PoolError as e:
            logger.error("❌ Connection pool exhausted: %s — attempting direct fallback connection", e)
            conn = psycopg2.connect(
                host=settings.PG_HOST,
                port=settings.PG_PORT,
                dbname=settings.PG_DATABASE,
                user=settings.PG_USER,
                password=settings.PG_PASSWORD,
            )
            _thread_local.conn = conn
            _client = conn

    return conn


def get_dedicated_connection() -> connection:
    """Acquire a dedicated, independent connection directly from the pool.

    Callers must return this connection via release_connection(conn) when finished.
    """
    pool = _init_pool()
    conn = pool.getconn()
    conn.autocommit = False
    return conn


def release_connection(conn: connection, close: bool = False):
    """Return a dedicated connection back to the pool."""
    if _pool and conn:
        try:
            _pool.putconn(conn, close=close)
        except Exception as e:
            logger.warning("Failed to release connection back to pool: %s", e)


@contextmanager
def get_db_cursor(commit: bool = False):
    """Context manager for obtaining a database cursor with automatic rollback/commit."""
    conn = get_pool()
    cursor = conn.cursor()
    try:
        yield cursor
        if commit:
            conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        try:
            cursor.close()
        except Exception:
            pass


def close_pool():
    """Close all connections in the pool (for graceful application shutdown)."""
    global _pool
    with _pool_lock:
        if _pool:
            try:
                _pool.closeall()
                logger.info("Closed all PostgreSQL connections in pool")
            except Exception as e:
                logger.error("Error closing connection pool: %s", e)
            _pool = None

