"""
User profile usage tracking (PostgreSQL).

UPDATE-only behavior:
- we ONLY update existing `user_profile` rows
- if the user row doesn't exist, we log a warning (no insert)
"""

import logging
from decimal import Decimal, ROUND_HALF_UP
from psycopg2 import InterfaceError, OperationalError, errors

from app.api.database.postgres_client import get_db_cursor


logger = logging.getLogger("user_profile_service")
logger.setLevel(logging.INFO)

ch = logging.StreamHandler()
ch.setFormatter(
    logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
)

if not logger.handlers:
    logger.addHandler(ch)


# =============================================================================
# CREDIT CONFIGURATION
# =============================================================================

TOKENS_PER_CREDIT = Decimal("4000")
CREDIT_PRECISION = Decimal("0.000001")


def calculate_credits(total_tokens: int) -> Decimal:
    """
    Convert total LLM token usage into fractional credits.

    4,000 tokens = 1 credit.
    Credits are kept with 6 decimal places internally.
    """
    total_tokens = int(total_tokens or 0)

    if total_tokens <= 0:
        return Decimal("0")

    credits = Decimal(total_tokens) / TOKENS_PER_CREDIT

    return credits.quantize(
        CREDIT_PRECISION,
        rounding=ROUND_HALF_UP,
    )


# =============================================================================
# CREDIT BALANCE
# =============================================================================

def get_credits_remaining(
    external_user_id: str,
    name: str,
    user_id: int,
) -> Decimal | None:
    """
    Return credits_remaining for an existing user, else None.
    """
    if not name:
        raise ValueError("name is required")

    with get_db_cursor() as cur:
        cur.execute(
            """
            SELECT credits_remaining
            FROM public.user_profile
            WHERE external_user_id = %s AND user_id = %s
            LIMIT 1
            """,
            (external_user_id, user_id),
        )

        row = cur.fetchone()

        if not row:
            logger.warning(
                "⚠️ user_profile missing for name=%s external_user_id=%s "
                "(credits check skipped)",
                name,
                external_user_id,
            )
            return None

        try:
            return Decimal(str(row[0] or 0))
        except Exception:
            return Decimal("0")



# =============================================================================
# PROFILE IDENTITY RESOLUTION
# =============================================================================

def get_profile_name_by_external_user_id(
    external_user_id: str,
    user_id: int | None = None,
) -> tuple[str, int] | None:
    """
    Resolve user_profile.name only when external_user_id and user_id identify
    the same profile row.

    Both identifiers are required to prevent resolving the wrong profile.

    Example:
        external_user_id='poc', user_id=42
        -> ('vishal', 42)
    """
    if user_id is None or not external_user_id:
        return None

    row = None
    for attempt in range(2):
        try:
            with get_db_cursor() as cur:
                cur.execute(
                    """
                    SELECT name, user_id
                    FROM public.user_profile
                    WHERE external_user_id = %s
                      AND user_id = %s
                    LIMIT 1
                    """,
                    (external_user_id, user_id),
                )

                row = cur.fetchone()
            break
        except (OperationalError, InterfaceError):
            if attempt == 1:
                raise
            logger.warning(
                "Profile lookup connection dropped; retrying with a fresh pooled connection "
                "for external_user_id=%s user_id=%s",
                external_user_id,
                user_id,
            )

    if not row:
        logger.warning(
            "⚠️ user_profile missing for external_user_id=%s user_id=%s",
            external_user_id,
            user_id,
        )
        return None

    return (row[0], row[1])


def resolve_billing_profile(
    client_or_user: str | None = None,
    user_id: int | None = None,
) -> tuple[str, str, int] | None:
    """
    Resolve (external_user_id, name, user_id) from public.user_profile.

    Tries to match in this order:
    1. external_user_id = client_or_user AND user_id = user_id
    2. name = client_or_user AND user_id = user_id
    3. user_id = user_id (since user_id is unique across user_profile)
    """
    if not user_id and not client_or_user:
        return None

    query_attempts = []
    if client_or_user and user_id:
        query_attempts.append((
            """
            SELECT external_user_id, name, user_id
            FROM public.user_profile
            WHERE external_user_id = %s AND user_id = %s
            LIMIT 1
            """,
            (client_or_user, user_id),
        ))
        query_attempts.append((
            """
            SELECT external_user_id, name, user_id
            FROM public.user_profile
            WHERE name = %s AND user_id = %s
            LIMIT 1
            """,
            (client_or_user, user_id),
        ))
    if user_id:
        query_attempts.append((
            """
            SELECT external_user_id, name, user_id
            FROM public.user_profile
            WHERE user_id = %s
            LIMIT 1
            """,
            (user_id,),
        ))

    for sql, params in query_attempts:
        for attempt in range(2):
            try:
                with get_db_cursor() as cur:
                    cur.execute(sql, params)
                    row = cur.fetchone()
                    if row and len(row) >= 3:
                        return (str(row[0]), str(row[1]), int(row[2]))
                break
            except (OperationalError, InterfaceError):
                if attempt == 1:
                    raise
                logger.warning(
                    "Profile lookup connection dropped; retrying for params=%s",
                    params,
                )

    logger.warning(
        "⚠️ user_profile missing for client_or_user=%s user_id=%s",
        client_or_user,
        user_id,
    )
    return None


# =============================================================================
# PROFILE CREATION
# =============================================================================

def get_or_create_user_profile(
    *,
    external_user_id: str,
    name: str,
    user_id: int,
    email: str | None = None,
    plan_name: str = "free",
    plan_status: str = "active",
    credits_limit: Decimal | int | float = Decimal("2000"),
    request_limit: int = 0,
    graph_limit: int = 0,
    audio_limit: int = 0,
    token_limit: int = 0,
) -> dict:
    """Fetch a profile by external ID or create it with initial allowances."""
    if not external_user_id or not name or not user_id:
        raise ValueError("external_user_id, name and user id are required")

    credits_limit = Decimal(str(credits_limit or 0))

    with get_db_cursor() as cur:
        cur.execute(
            """
            SELECT id, name, email, plan_name, plan_status,
                   credits_limit, credits_used, credits_remaining,
                   request_limit, user_id, graph_limit, audio_limit, token_limit
            FROM public.user_profile
            WHERE external_user_id = %s
              AND name = %s
              AND user_id = %s
            LIMIT 1
            """,
            (external_user_id, name, user_id),
        )
        exact_match = cur.fetchone()
        if exact_match is None:
            logger.info("No existing profile found — inserting new row for external_user_id=%s user_id=%s", external_user_id, user_id)
            cur.execute(
                """
                INSERT INTO public.user_profile
                    (external_user_id, name, email, plan_name, plan_status,
                     credits_limit, credits_remaining,
                     request_limit, graph_limit, audio_limit, token_limit, user_id)
                VALUES
                    (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    external_user_id,
                    name,
                    email,
                    plan_name,
                    plan_status,
                    credits_limit,
                    credits_limit,
                    request_limit,
                    graph_limit,
                    audio_limit,
                    token_limit,
                    user_id,
                ),
            )

        if email:
            cur.execute(
                """
                UPDATE public.user_profile
                SET email = %s,
                    updated_at = NOW()
                WHERE external_user_id = %s
                AND name = %s
                AND user_id = %s
                AND (email IS NULL OR BTRIM(email) = '')
                """,
                (email, external_user_id, name, user_id),
            )

        cur.execute(
            """
            SELECT id, name, email, plan_name, plan_status,
                credits_limit, credits_used, credits_remaining,
                request_limit, user_id, graph_limit, audio_limit, token_limit
            FROM public.user_profile
            WHERE external_user_id = %s
            AND name = %s
            AND user_id = %s
            LIMIT 1
            """,
            (external_user_id, name, user_id),
        )
        row = cur.fetchone()

        if row is None:
            cur.connection.rollback()
            raise RuntimeError(
                f"user_profile could not be created for external_user_id={external_user_id}"
            )

        cur.connection.commit()

    (
        profile_id,
        db_name,
        db_email,
        db_plan_name,
        db_plan_status,
        db_credits_limit,
        credits_used,
        credits_remaining,
        db_request_limit,
        db_user_id,
        db_graph_limit,
        db_audio_limit,
        db_token_limit,
    ) = row

    if db_name != name:
        logger.warning(
            "⚠️ profile name mismatch for external_user_id=%s: db=%s incoming=%s",
            external_user_id,
            db_name,
            name,
        )

    return {
        "id": profile_id,
        "name": db_name,
        "email": db_email,
        "plan_name": db_plan_name,
        "plan_status": db_plan_status,
        "credits_limit": db_credits_limit,
        "credits_used": credits_used,
        "credits_remaining": credits_remaining,
        "request_limit": db_request_limit,
        "graph_limit": db_graph_limit,
        "audio_limit": db_audio_limit,
        "token_limit": db_token_limit,
        "user_id": db_user_id,
    }


# =============================================================================
# GRAPH USAGE
# =============================================================================

def get_graph_count_and_limit(
    external_user_id: str,
    name: str,
    user_id: int,
) -> tuple[int, int] | None:
    """
    Return (graph_count, graph_limit) for an existing user, else None.

    The profile is identified by external_user_id + name.
    """
    if not external_user_id or not name:
        raise ValueError("external_user_id and name are required")

    with get_db_cursor() as cur:
        cur.execute(
            """
            SELECT graph_count, graph_limit
            FROM public.user_profile
                        WHERE external_user_id = %s AND user_id = %s
            LIMIT 1
            """,
                        (external_user_id, user_id),
        )

        row = cur.fetchone()

        if not row:
            logger.warning(
                "⚠️ user_profile missing for "
                "external_user_id=%s name=%s "
                "(graph check skipped)",
                external_user_id,
                name,
            )
            return None

        try:
            graph_count = int(row[0] or 0)
            graph_limit = int(row[1] or 0)

            return graph_count, graph_limit

        except Exception:
            return 0, 0


# =============================================================================
# GENERAL USAGE UPDATE
# =============================================================================

def update_usage_if_exists(
    *,
    external_user_id: str,
    name: str,
    user_id: int,
    tokens_used_delta: int = 0,
    request_delta: int = 1,
    graph_delta: int = 0,
    credits_delta: Decimal | int | float = Decimal("0"),
    audio_seconds_delta: int = 0,
) -> None:
    """
    Atomic UPDATE of counters for an existing user_profile row.

    If no row exists for the external_user_id + name pair, we log and return.
    """

    if not external_user_id or not name:
        raise ValueError("external_user_id and name are required")

    tokens_used_delta = int(tokens_used_delta or 0)
    request_delta = int(request_delta or 0)
    graph_delta = int(graph_delta or 0)
    credits_delta = Decimal(str(credits_delta or 0))
    audio_seconds_delta = int(audio_seconds_delta or 0)

    with get_db_cursor() as cur:
        cur.execute(
            """
            UPDATE public.user_profile
            SET
                request_count     = request_count + %(request_delta)s,
                graph_count       = graph_count + %(graph_delta)s,
                audio_seconds     = audio_seconds + %(audio_seconds_delta)s,
                tokens_used       = tokens_used + %(tokens_used_delta)s,
                credits_used      = credits_used + %(credits_delta)s,
                credits_remaining = GREATEST(
                    credits_limit - (
                        credits_used + %(credits_delta)s
                    ),
                    0
                ),
                last_request_at   = NOW(),
                updated_at        = NOW()
                        WHERE external_user_id = %(external_user_id)s AND user_id = %(user_id)s
            """,
            {
                "external_user_id": external_user_id,
                "name": name,
                "user_id": user_id,
                "tokens_used_delta": tokens_used_delta,
                "request_delta": request_delta,
                "graph_delta": graph_delta,
                "audio_seconds_delta": audio_seconds_delta,
                "credits_delta": credits_delta,
            },
        )

        if cur.rowcount == 0:
            logger.warning(
                "⚠️ user_profile missing for "
                "external_user_id=%s name=%s "
                "(no update applied)",
                external_user_id,
                name,
            )
            cur.connection.rollback()
            return

        cur.connection.commit()

    logger.info(
        "✅ update_usage_if_exists | "
        "external_user_id=%s name=%s | tokens=%s | credits=%s | "
        "requests=%s | graphs=%s | audio=%s",
        external_user_id,
        name,
        tokens_used_delta,
        credits_delta,
        request_delta,
        graph_delta,
        audio_seconds_delta,
    )


# =============================================================================
# AUDIO USAGE
# =============================================================================

def consume_audio_seconds_if_available(
    *,
    external_user_id: str,
    name: str,
    user_id: int,
    audio_seconds_delta: int,
) -> bool | None:
    """
    Atomically consume audio credits:

      - If user exists and
        (audio_seconds + delta) <= audio_limit → True
      - If user exists but not enough credits → False
      - If user missing (or audio columns unavailable) → None
    """

    if not external_user_id or not name:
        raise ValueError("external_user_id and name are required")

    audio_seconds_delta = int(audio_seconds_delta or 0)

    if audio_seconds_delta <= 0:
        logger.warning(
            "⚠️ audio_seconds_delta <= 0 for name=%s; "
            "skipping consume",
            name,
        )
        return None

    with get_db_cursor() as cur:
        try:
            cur.execute(
                """
                UPDATE public.user_profile
                SET
                    audio_seconds = audio_seconds + %(delta)s,
                    updated_at = NOW()
                WHERE external_user_id = %(external_user_id)s AND user_id = %(user_id)s
                  AND audio_seconds + %(delta)s <= audio_limit
                """,
                {
                    "external_user_id": external_user_id,
                    "name": name,
                    "user_id": user_id,
                    "delta": audio_seconds_delta,
                },
            )

        except Exception as e:
            logger.warning(
                "⚠️ audio credits consume failed "
                "(missing columns?): external_user_id=%s name=%s err=%s",
                external_user_id,
                name,
                str(e)[:200],
            )
            cur.connection.rollback()
            return None

        if cur.rowcount and cur.rowcount > 0:
            cur.connection.commit()
            return True

        # rowcount == 0 could be:
        # out of audio credits OR user missing.
        cur.execute(
            """
            SELECT
                audio_limit,
                audio_seconds
            FROM public.user_profile
            WHERE external_user_id = %s AND user_id = %s
            """,
            (external_user_id, user_id),
        )

        row = cur.fetchone()

        if not row:
            logger.warning(
                "⚠️ user_profile missing for "
                "external_user_id=%s name=%s "
                "(audio check skipped)",
                external_user_id,
                name,
            )
            cur.connection.rollback()
            return None

        audio_limit, audio_seconds_used = row

        try:
            audio_limit = int(audio_limit or 0)
            audio_seconds_used = int(audio_seconds_used or 0)

        except Exception:
            logger.warning(
                "⚠️ invalid audio_limit/audio_seconds values "
                "for external_user_id=%s name=%s (audio check skipped)",
                external_user_id,
                name,
            )
            cur.connection.rollback()
            return None

        if audio_seconds_used + audio_seconds_delta > audio_limit:
            logger.info(
                "⛔ Audio credits exhausted | "
                "external_user_id=%s name=%s used=%s delta=%s limit=%s",
                external_user_id,
                name,
                audio_seconds_used,
                audio_seconds_delta,
                audio_limit,
            )
            cur.connection.rollback()
            return False

        # Fallback: something else prevented update; allow.
        logger.warning(
            "⚠️ audio credits consume did not apply but "
            "no exhaustion detected for external_user_id=%s name=%s",
            external_user_id,
            name,
        )

        cur.connection.rollback()
        return None


# =============================================================================
# USER USAGE STATS
# =============================================================================

def get_user_usage_stats(
    external_user_id: str,
    user_id: int,
    name: str = None,
) -> dict:
    """
    Return current user usage plus the last 7 days of usage history.

    Credit values are returned as floats so the API preserves
    fractional credits.
    """

    if not external_user_id:
        raise ValueError(
            "external_user_id is required"
        )

    with get_db_cursor() as cur:

        # ── Query 1: user_profile ──────────────────────────────

        cur.execute(
            """
            SELECT
                credits_limit,
                credits_used,
                credits_remaining,
                audio_seconds,
                audio_limit,
                graph_count,
                graph_limit,
                request_count,
                request_limit,
                tokens_used,
                token_limit,
                name
            FROM public.user_profile
                        WHERE external_user_id = %s AND user_id = %s
            LIMIT 1
            """,
                        (external_user_id, user_id),
        )

        row = cur.fetchone()

        if not row:
            logger.warning(
                "⚠️ user_profile missing for "
                "external_user_id=%s name=%s",
                external_user_id,
                name,
            )
            return {}

        (
            credits_limit,
            credits_used,
            credits_remaining,
            audio_seconds,
            audio_limit,
            graph_count,
            graph_limit,
            request_count,
            request_limit,
            tokens_used,
            token_limit,
            fetched_name,
        ) = row

        # Use fetched name for usage_history query
        name = name or fetched_name

        # ── Query 2: usage_history ────────────────────────────

        cur.execute(
            """
            SELECT
                date,
                credits_used,
                audio_seconds,
                graph_count,
                request_count,
                tokens_used
            FROM public.usage_history
                        WHERE external_user_id = %s AND name = %s
            ORDER BY date DESC
            LIMIT 7
            """,
            (external_user_id, name),
        )

        history_rows = cur.fetchall()

        history = [
            {
                "date": str(r[0]),
                "credits_used": float(r[1] or 0),
                "audio_seconds": int(r[2] or 0),
                "graph_count": int(r[3] or 0),
                "request_count": int(r[4] or 0),
                "tokens_used": int(r[5] or 0),
            }
            for r in reversed(history_rows)
        ]

        logger.info(
            "✅ get_user_usage_stats | "
            "external_user_id=%s name=%s | history_days=%s",
            external_user_id,
            name,
            len(history),
        )

        return {
            "credits_limit": float(credits_limit or 0),
            "credits_used": float(credits_used or 0),
            "credits_remaining": float(
                credits_remaining or 0
            ),

            "audio_seconds": int(audio_seconds or 0),
            "audio_limit": int(audio_limit or 0),

            "graph_count": int(graph_count or 0),
            "graph_limit": int(graph_limit or 0),

            "request_count": int(request_count or 0),
            "request_limit": int(request_limit or 0),

            "tokens_used": int(tokens_used or 0),
            "token_limit": int(token_limit or 0),

            "tokens_remaining": max(
                int(token_limit or 0)
                - int(tokens_used or 0),
                0,
            ),

            "history": history,
        }


# =============================================================================
# DAILY USAGE HISTORY
# =============================================================================

def update_daily_history(
    *,
    external_user_id: str,
    name: str,
    user_id: int,
    credits_delta: Decimal | int | float = Decimal("0"),
    audio_seconds_delta: int = 0,
    graph_delta: int = 0,
    request_delta: int = 1,
    tokens_delta: int = 0,
) -> None:

    if not external_user_id or not name:
        logger.warning(
            "⚠️ update_daily_history — "
            "missing external_user_id or name"
        )
        return

    credits_delta = Decimal(
        str(credits_delta or 0)
    )

    audio_seconds_delta = int(
        audio_seconds_delta or 0
    )

    graph_delta = int(graph_delta or 0)
    request_delta = int(request_delta or 0)
    tokens_delta = int(tokens_delta or 0)

    with get_db_cursor() as cur:

        # ── Guard: user_profile must exist ────────────────

        cur.execute(
            """
            SELECT 1
            FROM public.user_profile
                        WHERE external_user_id = %s AND user_id = %s
            """,
                        (external_user_id, user_id),
        )

        if not cur.fetchone():
            logger.warning(
                "⚠️ update_daily_history skipped — "
                "user_profile missing for "
                "external_user_id=%s name=%s",
                external_user_id,
                name,
            )
            cur.connection.rollback()
            return

        # ── Insert / accumulate today's usage ─────────────

        cur.execute(
            """
            INSERT INTO public.usage_history
                (
                    external_user_id,
                    name,
                    date,
                    credits_used,
                    audio_seconds,
                    graph_count,
                    request_count,
                    tokens_used,
                    updated_at
                )
            VALUES
                (
                    %s,
                    %s,
                    CURRENT_DATE,
                    %s,
                    %s,
                    %s,
                    %s,
                    %s,
                    NOW()
                )
            ON CONFLICT (
                external_user_id,
                name,
                date
            )
            DO UPDATE SET
                credits_used =
                    usage_history.credits_used
                    + EXCLUDED.credits_used,

                audio_seconds =
                    usage_history.audio_seconds
                    + EXCLUDED.audio_seconds,

                graph_count =
                    usage_history.graph_count
                    + EXCLUDED.graph_count,

                request_count =
                    usage_history.request_count
                    + EXCLUDED.request_count,

                tokens_used =
                    usage_history.tokens_used
                    + EXCLUDED.tokens_used,

                updated_at = NOW()
            """,
            (
                external_user_id,
                name,
                max(
                    credits_delta,
                    Decimal("0"),
                ),
                max(
                    audio_seconds_delta,
                    0,
                ),
                max(
                    graph_delta,
                    0,
                ),
                max(
                    request_delta,
                    0,
                ),
                max(
                    tokens_delta,
                    0,
                ),
            ),
        )

        if cur.rowcount == 0:
            logger.warning(
                "⚠️ update_daily_history did not affect rows | "
                "external_user_id=%s name=%s",
                external_user_id,
                name,
            )
            cur.connection.rollback()
            return

        cur.connection.commit()

    logger.info(
        "✅ update_daily_history | "
        "external_user_id=%s name=%s | "
        "credits=%s audio=%s graph=%s "
        "reqs=%s tokens=%s",
        external_user_id,
        name,
        credits_delta,
        audio_seconds_delta,
        graph_delta,
        request_delta,
        tokens_delta,
    )
    
    
# =============================================================================
# USER PROFILE
# =============================================================================

def get_user_profile(external_user_id: str) -> list[dict]:
    """
    Return all user_profile rows for an external_user_id (organization).

    Returns:
        list[dict]: List of user profile data. Empty list if none exist.
    """
    if not external_user_id:
        raise ValueError("external_user_id is required")

    with get_db_cursor() as cur:
        cur.execute(
            """
            SELECT
                external_user_id,
                name,
                email,
                plan_name,
                plan_status,
                plan_expiry,
                credits_limit,
                credits_used,
                credits_remaining,
                request_count,
                graph_count,
                audio_seconds,
                graph_limit,
                audio_limit,
                has_graph,
                has_audio,
                has_file_upload
            FROM public.user_profile
            WHERE external_user_id = %s
            ORDER BY id ASC
            """,
            (external_user_id,),
        )

        rows = cur.fetchall()

        if not rows:
            logger.warning(
                "⚠️ user_profile missing for external_user_id=%s",
                external_user_id,
            )
            return []

        profiles = []
        for row in rows:
            profiles.append({
                "organization": row[0],
                "name": row[1],
                "email": row[2],
                "plan_name": row[3],
                "plan_status": row[4],
                "plan_expiry": row[5].isoformat() if row[5] else None,

                "credits_limit": float(row[6] or 0),
                "credits_used": float(row[7] or 0),
                "credits_remaining": float(row[8] or 0),

                "request_count": int(row[9] or 0),
                "graph_count": int(row[10] or 0),
                "audio_seconds": int(row[11] or 0),

                "graph_limit": int(row[12] or 0),
                "audio_limit": int(row[13] or 0),

                "has_graph": bool(row[14]),
                "has_audio": bool(row[15]),
                "has_file_upload": bool(row[16]),
            })
            
        return profiles
# =============================================================================
# USER LIMITS UPDATE
# =============================================================================

def update_user_limits(
    *,
    organization: str,
    user_name: str,
    credits_limit: float | None = None,
    request_limit: int | None = None,
    graph_limit: int | None = None,
    audio_limit: int | None = None,
) -> dict | None:

    if not organization:
        raise ValueError("organization is required")
    if not user_name:
        raise ValueError("user_name is required")

    updates = []
    params = {"organization": organization, "user_name": user_name}

    if credits_limit is not None:
        updates.append("credits_limit = %(credits_limit)s")
        params["credits_limit"] = credits_limit

        # Recalculate remaining credits from the new limit.
        updates.append(
            "credits_remaining = GREATEST("
            "CAST(%(credits_limit)s AS numeric) - credits_used, 0)"
        )

    if request_limit is not None:
        updates.append("request_limit = %(request_limit)s")
        params["request_limit"] = request_limit

    if graph_limit is not None:
        updates.append("graph_limit = %(graph_limit)s")
        params["graph_limit"] = graph_limit

    if audio_limit is not None:
        updates.append("audio_limit = %(audio_limit)s")
        params["audio_limit"] = audio_limit

    if not updates:
        raise ValueError("At least one limit must be provided")

    updates.append("updated_at = NOW()")

    with get_db_cursor() as cur:
        cur.execute(
            f"""
            UPDATE public.user_profile
            SET {", ".join(updates)}
            WHERE external_user_id = %(organization)s
                AND name = %(user_name)s
            RETURNING
                external_user_id,
                name,
                credits_limit,
                credits_used,
                credits_remaining,
                request_limit,
                graph_limit,
                audio_limit,
                updated_at
            """,
            params,
        )

        row = cur.fetchone()

        if not row:
            cur.connection.rollback()
            logger.warning(
                "⚠️ user_profile missing for organization=%s, user_name=%s",
                organization,
                user_name,
            )
            return None

        cur.connection.commit()

    return {
        "organization": row[0],
        "name": row[1],
        "credits_limit": float(row[2] or 0),
        "credits_used": float(row[3] or 0),
        "credits_remaining": float(row[4] or 0),
        "request_limit": int(row[5] or 0),
        "graph_limit": int(row[6] or 0),
        "audio_limit": int(row[7] or 0),
        "updated_at": row[8].isoformat() if row[8] else None,
    }
    


# =============================================================================
# SAVED MODEL SETTINGS (Advance ASK-AI)
# =============================================================================
# Three nullable columns on user_profile hold a user's default model and thinking setting:
#     default_model varchar, reasoning_budget integer, reasoning_level varchar
# They are only a default: a request can override them without changing what is saved.

_MODEL_SETTINGS_COLUMNS_HINT = (
    "user_profile has no model-settings columns yet. Run: ALTER TABLE public.user_profile "
    "ADD COLUMN IF NOT EXISTS default_model varchar(100), "
    "ADD COLUMN IF NOT EXISTS reasoning_budget integer, "
    "ADD COLUMN IF NOT EXISTS reasoning_level varchar(20);"
)


def get_model_settings(user_id: int) -> dict | None:
    """The user's saved {"model", "reasoning_budget", "reasoning_level"}, or None.

    None also covers "the columns have not been added yet", so Advance keeps working with the
    defaults until the ALTER TABLE has been run.
    """
    try:
        with get_db_cursor() as cur:
            cur.execute(
                """
                SELECT default_model, reasoning_budget, reasoning_level
                FROM public.user_profile
                WHERE user_id = %s
                LIMIT 1
                """,
                (user_id,),
            )
            row = cur.fetchone()
    except errors.UndefinedColumn:
        logger.warning("⚠️ %s", _MODEL_SETTINGS_COLUMNS_HINT)
        return None
    if not row or not row[0]:
        return None
    return {"model": row[0], "reasoning_budget": row[1], "reasoning_level": row[2]}


def save_model_settings(
    user_id: int,
    model: str,
    reasoning_budget: int | None,
    reasoning_level: str | None,
) -> bool:
    """Save the user's defaults (update-only, like the rest of this module).

    Returns False if the user has no profile row. Raises RuntimeError with the SQL to run if the
    columns have not been added yet.
    """
    try:
        with get_db_cursor(commit=True) as cur:
            cur.execute(
                """
                UPDATE public.user_profile
                SET default_model = %s,
                    reasoning_budget = %s,
                    reasoning_level = %s,
                    updated_at = NOW()
                WHERE user_id = %s
                """,
                (model, reasoning_budget, reasoning_level, user_id),
            )
            return cur.rowcount > 0
    except errors.UndefinedColumn:
        raise RuntimeError(_MODEL_SETTINGS_COLUMNS_HINT) from None
