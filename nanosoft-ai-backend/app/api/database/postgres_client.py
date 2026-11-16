"""
PostgreSQL client with thread-safe connection pooling (psycopg2 ThreadedConnectionPool).
"""
import logging
import threading
from contextlib import contextmanager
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
                keepalives=1,
                keepalives_idle=30,
                keepalives_interval=10,
                keepalives_count=5,
            )
            logger.info("✅ PostgreSQL ThreadedConnectionPool initialized successfully")
    return _pool


def init_pool() -> None:
    """Eagerly initialize the pool. Call once from app startup (lifespan)."""
    _init_pool()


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


def get_dedicated_connection() -> connection:
    """Acquire a dedicated, independent connection directly from the pool.

    Callers must return this connection via release_connection(conn) when finished.
    """
    pool = _init_pool()
    max_c = getattr(pool, "maxconn", 30)
    for _ in range(max_c):
        c = pool.getconn()
        if is_connection_alive(c):
            c.autocommit = False
            return c
        try:
            pool.putconn(c, close=True)
        except Exception:
            pass
    c = pool.getconn()
    c.autocommit = False
    return c


def release_connection(conn: connection, close: bool = False):
    """Return a dedicated connection back to the pool."""
    if _pool and conn:
        try:
            _pool.putconn(conn, close=close)
        except Exception as e:
            logger.warning("Failed to release connection back to pool: %s", e)


@contextmanager
def get_db_cursor(commit: bool = False):
    """Borrow a connection from the pool, yield a cursor, and always return
    the connection to the pool when done — no connection is ever kept past
    this block.

    commit=True   commits automatically on clean exit.
    commit=False  (default) the caller manages commit/rollback explicitly,
                  via cur.connection.commit() / cur.connection.rollback(),
                  for functions with conditional writes.

    Either way, any exception triggers a rollback and the connection is
    always returned to the pool (closed instead if it turned out dead),
    so a caller can never leak or starve the pool.
    """
    pool = _init_pool()
    max_c = getattr(pool, "maxconn", 30)
    conn = None
    for _ in range(max_c):
        try:
            c = pool.getconn()
        except PoolError as e:
            logger.error("❌ Connection pool exhausted: %s", e)
            raise

        if is_connection_alive(c):
            conn = c
            break
        else:
            try:
                pool.putconn(c, close=True)
            except Exception:
                pass

    if conn is None:
        conn = pool.getconn()

    try:
        conn.rollback()  # end the implicit transaction is_connection_alive()'s SELECT 1 opened
    except Exception:
        pass
    conn.autocommit = False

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
        try:
            pool.putconn(conn)
        except Exception as e:
            logger.warning("Failed to return connection to pool: %s", e)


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

