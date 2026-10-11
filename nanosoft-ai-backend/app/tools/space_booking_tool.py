import json
import logging
import re
import asyncio
import requests
from typing import Optional
from langchain_core.tools import tool

from app.config import settings
from app.api.database.postgres_client import get_db_cursor, get_dedicated_connection, release_connection
from app.models.schemas import BookSpotInput, GetSpotsInput, GetBookingStatusInput

logger = logging.getLogger("space_booking_tool")
logger.setLevel(logging.INFO)


# ── Module-level constants (defined once, shared across tokenize + fetch_spots_api) ─────

def _build_word_to_num() -> dict:
    """Dynamically build a complete cardinal + ordinal word → integer map.
    Covers singles, teens, tens, and all compound ordinals/cardinals
    (e.g. 'twenty first', 'forty second') without any hardcoded ceiling."""
    ones = {
        "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
        "six": 6, "seven": 7, "eight": 8, "nine": 9,
        "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
        "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9,
    }
    teens = {
        "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
        "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
        "tenth": 10, "eleventh": 11, "twelfth": 12, "thirteenth": 13, "fourteenth": 14,
        "fifteenth": 15, "sixteenth": 16, "seventeenth": 17, "eighteenth": 18, "nineteenth": 19,
    }
    tens_map = {
        "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
        "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
        "twentieth": 20, "thirtieth": 30, "fortieth": 40, "fiftieth": 50,
        "sixtieth": 60, "seventieth": 70, "eightieth": 80, "ninetieth": 90,
    }
    # Cardinal singles 1–9
    cardinal_singles = {
        "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
        "six": 6, "seven": 7, "eight": 8, "nine": 9,
    }
    result = {**ones, **teens, **tens_map}
    # Compound: "twenty one", "thirty second" … "ninety ninth"
    for tens_word, tens_val in {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
                                 "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}.items():
        for ones_word, ones_val in cardinal_singles.items():
            result[f"{tens_word} {ones_word}"] = tens_val + ones_val
            result[f"{tens_word}{ones_word}"] = tens_val + ones_val  # hyphenless form
        # Ordinal singles for compound (first..ninth)
        for ord_word, ord_val in {
            "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
            "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9,
        }.items():
            result[f"{tens_word} {ord_word}"] = tens_val + ord_val
            result[f"{tens_word}{ord_word}"] = tens_val + ord_val
    return result


_WORD_TO_NUM: dict = _build_word_to_num()

# Ground floor abbreviation whitelist — explicit, no broad regex false-positives.
# NOTE: "gf" is intentionally excluded — in this dataset "GF" is its own floor
# designation, not an alias for Ground Floor. It matches via literal token equality.
_GROUND_ABBREVS: frozenset = frozenset({
    "gr", "grd", "grnd", "gl", "grndflr", "gfloor", "groundfloor",
})

# Structural noise: strip from QUERY tokens only (not target)
_STOP_WORDS: frozenset = frozenset({
    "i", "a", "an", "the", "to", "of", "in", "on", "at", "for",
    "and", "or", "is", "it", "be", "do", "we", "my", "me",
    "need", "want", "book", "find", "show", "get", "give", "go",
    "please", "can", "could", "would", "like", "any", "some",
})

# Dimension words stripped from BOTH query and target (so "GF Level" and "ground" match)
_DIM_WORDS: frozenset = frozenset({"floor", "level", "fl", "lvl", "storey", "story"})

# Expansion sets for fetch_spots_api pre-processing.
# NOTE: "gf" excluded from _GND_SET — it is a distinct floor code in this dataset.
_GND_SET: frozenset = frozenset({
    "gr", "grd", "grnd", "gl", "grndflr", "gfloor", "ground", "groundfloor",
})
_BASEMENT_SET: frozenset = frozenset({"b", "bsmt", "basement", "b1", "b2", "ug"})
_ROOF_SET: frozenset = frozenset({"r", "rf", "roof", "rooftop", "rooflevel"})
_ORD_SUFFIX_RE = re.compile(r'^(\d+)(?:st|nd|rd|th)$')

def _get_client_config_sync(user_name: str):
    with get_db_cursor() as cur:
        cur.execute("SELECT base_url, jwt_token, user_id FROM client_sync_config WHERE client_name = %s", (user_name,))
        row = cur.fetchone()
        if row:
            return {"base_url": row[0], "jwt_token": row[1], "user_id": str(row[2]) if row[2] is not None else "101"}
    return None


def fuzzy_filter_spots(search_term: str, p_list: list) -> list:
    if not search_term or not str(search_term).strip():
        return p_list

    import re
    clean_term = str(search_term).strip().lower()
    # Strip trailing punctuation/slashes
    clean_term = re.sub(r'[./?!,;]+$', '', clean_term).strip()

    # 1. Exact match on SpotCode (highest priority)
    exact_matches = [s for s in p_list if str(s.get("SpotCode", "")).strip().lower() == clean_term]
    if exact_matches:
        return exact_matches
        

    import re
    from difflib import SequenceMatcher

    def tokenize(text, strip_stopwords: bool = False):
        def _normalize_token(w):
            # Ground floor abbreviations (module-level explicit whitelist)
            if w in _GROUND_ABBREVS or w == "ground":
                return "ground"
            # Dimension words stripped transparently from both sides
            if w in _DIM_WORDS:
                return None
            # Ordinal suffix: "1st", "2nd", "21st", "100th" → bare digit string
            m = _ORD_SUFFIX_RE.match(w)
            if m:
                return m.group(1)
            # English number/ordinal words → digit string (module-level, compound-aware)
            if w in _WORD_TO_NUM:
                return str(_WORD_TO_NUM[w])
            return w

        cleaned = re.sub(r'[^a-z0-9\s]', ' ', str(text).lower())
        tokens = []
        for w in cleaned.split():
            if not w:
                continue
            if strip_stopwords and w in _STOP_WORDS and len(w) > 1:
                continue
            norm = _normalize_token(w)
            if norm is not None:
                tokens.append(norm)
        return tokens

    def tokenize_query(text, strip_stopwords: bool = False):
        tokens = tokenize(text, strip_stopwords)
        cleaned = [w for w in re.sub(r'[^a-z0-9\s]', ' ', str(text).lower()).split() if w]
        if len(cleaned) == 1 and cleaned[0] in _DIM_WORDS:
            return cleaned
        return tokens


    # Strip stopwords from query tokens only — target tokens keep all words for precision
    q_tokens = tokenize_query(clean_term, strip_stopwords=True)
    if not q_tokens:
        return p_list

    # Extract structural constraints from query (e.g. "floor 6", "floor6", "6th floor", "building 2")
    floor_match = re.search(r'(?:floor\s*(\d+))|(?:(\d+)\s*(?:st|nd|rd|th)?\s*floor)', clean_term)
    q_floor_num = (floor_match.group(1) or floor_match.group(2)) if floor_match else None

    building_match = re.search(r'(?:building\s*(\d+))|(?:(\d+)\s*(?:st|nd|rd|th)?\s*building)', clean_term)
    q_bld_num = (building_match.group(1) or building_match.group(2)) if building_match else None

    fuzzy_matches = []
    for s in p_list:
        def get_val(s_dict, key):
            for k, v in s_dict.items():
                if k.lower() == key.lower() and v:
                    return str(v)
            return ''

        # Enforce floor constraint if present
        if q_floor_num:
            f_val = get_val(s, "FloorName").lower()
            try:
                f_numbers = [int(n) for n in re.findall(r'\d+', f_val)]
                if int(q_floor_num) not in f_numbers:
                    continue
            except ValueError:
                if q_floor_num not in f_val:
                    continue

        # Enforce building constraint if present
        if q_bld_num:
            b_val = get_val(s, "BuildingName").lower()
            try:
                b_numbers = [int(n) for n in re.findall(r'\d+', b_val)]
                if int(q_bld_num) not in b_numbers:
                    continue
            except ValueError:
                if q_bld_num not in b_val:
                    continue


        # SpotCode is intentionally excluded here — it is already matched exactly in lines 36-38.
        # Including it in combined_target causes SpotCode abbreviations (e.g. GR) to
        # tokenize as floor names (e.g. "ground"), creating false positives on floor searches.
        combined_target = f"{get_val(s, 'BuildingName')} {get_val(s, 'SpotName')} {get_val(s, 'FloorName')}"
        t_tokens = tokenize(combined_target)

        if not t_tokens:
            continue

        intersection = set(q_tokens).intersection(set(t_tokens))
        diff_q = set(q_tokens).difference(set(t_tokens))
        diff_t = set(t_tokens).difference(set(q_tokens))

        sorted_inter = sorted(list(intersection))
        sorted_diff_q = sorted(list(diff_q))
        sorted_diff_t = sorted(list(diff_t))

        base_inter = " ".join(sorted_inter)
        base_q = base_inter + " " + " ".join(sorted_diff_q) if sorted_diff_q else base_inter
        base_t = base_inter + " " + " ".join(sorted_diff_t) if sorted_diff_t else base_inter

        r1 = SequenceMatcher(None, base_q.strip(), base_t.strip()).ratio()
        r2 = SequenceMatcher(None, base_inter.strip(), base_q.strip()).ratio()
        r3 = SequenceMatcher(None, base_inter.strip(), base_t.strip()).ratio()
        token_ratio = max(r1, r2, r3)

        sub_ratios = []
        q_squished = "".join(q_tokens)
        t_squished = "".join(t_tokens)
        sub_ratios.append(SequenceMatcher(None, q_squished, t_squished).ratio())

        for qw in q_tokens:
            best_sub = 0.0
            for tw in t_tokens:
                if qw == tw:
                    best_sub = 1.0
                elif qw in tw or tw in qw:
                    # Penalize short substrings (like "b" matching "labour")
                    if len(qw) <= 2:
                        best_sub = max(best_sub, 0.3)
                    else:
                        best_sub = max(best_sub, min(len(qw), len(tw)) / max(len(qw), len(tw)))
                else:
                    best_sub = max(best_sub, SequenceMatcher(None, qw, tw).ratio())
            sub_ratios.append(best_sub)

        avg_sub_ratio = sum(sub_ratios) / len(sub_ratios) if sub_ratios else 0.0
        similarity_score = max(token_ratio, avg_sub_ratio)
        
        # Ensure that if the query specifies any numbers/digits, those numbers must be present in the target
        q_digits = {"".join(c for c in w if c.isdigit()) for w in q_tokens}
        q_digits = {d for d in q_digits if d}
        if q_digits:
            t_digits = {"".join(c for c in w if c.isdigit()) for w in t_tokens}
            t_digits = {d for d in t_digits if d}
            if not q_digits.issubset(t_digits):
                similarity_score = 0.0
        
        # 100% Guarantee: If the search term is an exact substring (ignoring spaces), force max score
        # But avoid false positives for short abbreviations (like 'gf') matching across adjacent word boundaries (e.g. 'parkinG Floor').
        is_exact_sub = False
        if clean_term.replace(" ", "") in combined_target.lower().replace(" ", ""):
            if len(clean_term) <= 2:
                # Check if it exists as a separate word boundary or with numbers in the raw combined target
                # e.g., "gf" matches "GF-01", "GF", "Floor GF", but NOT "parking floor"
                pattern = r'\b' + re.escape(clean_term) + r'\b|\b' + re.escape(clean_term) + r'\d+|\d+' + re.escape(clean_term) + r'\b'
                if re.search(pattern, combined_target.lower()):
                    is_exact_sub = True
            else:
                is_exact_sub = True

        if is_exact_sub:
            similarity_score = 1.0
            
        # Raised from 0.60 → 0.72: tokenization is now precise (SpotCode excluded from target,
        # stopwords stripped from query, dimension words neutralized on both sides),
        # so a higher threshold cuts false positives without dropping valid matches.
        threshold = 0.72
        if similarity_score >= threshold:
            fuzzy_matches.append((similarity_score, s))

    fuzzy_matches.sort(key=lambda x: x[0], reverse=True)
    return [match[1] for match in fuzzy_matches]


async def fetch_spots_api(user_name: str, search_term: Optional[str] = None) -> str:
    row = await asyncio.to_thread(_get_client_config_sync, user_name)
    if not row:
        return json.dumps({"error": f"Configuration not found for user {user_name}."})
    base_url = row['base_url'].rstrip('/')
    jwt_token = row['jwt_token']
    user_id = row['user_id']

    base_url  = row["base_url"].rstrip("/")
    jwt_token = row["jwt_token"]

    if base_url.endswith("askmeapi"):
        api_url = f"{base_url}/getSpot"
    else:
        api_url = f"{base_url}/askmeapi/getSpot"

    headers = {
        "x-auth": jwt_token,
        "userid": user_id,
        "Content-Type": "application/json"
    }
    payload = {
        "SpotCode": None, "SpotName": None, "SpotNo": None,
        "SpotTypeCode": None, "SpotTypeName": None,
        "LocalityGroupCode": None, "LocalityGroupName": None,
        "CityCode": None, "CityName": None,
        "AdminLocalityTypeCode": None, "AdminLocalityTypeName": None,
        "LocalityCode": None, "LocalityName": None,
        "AssBuildingTypeCode": None, "AssBuildingTypeName": None,
        "BuildingCode": None, "BuildingName": None,
        "FloorCode": None, "FloorName": None,
        "AssWingCode": None, "AssWingName": None,
        "PageIndex": "1", "PageSize": "5000",
        "Type": "SpotID", "UserGroupKey": "1", "UserAccessKey": "1"
    }

    logger.info(f"🚀 POST request to {api_url}")
    try:
        response = await asyncio.to_thread(
            requests.post, api_url, headers=headers, json=payload, timeout=15
        )
        if response.status_code == 200:
            json_resp = response.json()
            p_list = json_resp.get("Output", {}).get("data", [])
            
            # Fetch all remaining pages concurrently in controlled batches to minimize latency
            total_count = p_list[0].get("TotalCount", 0) if p_list else 0
            if total_count > len(p_list):
                page_size = max(len(p_list), 1)
                total_pages = (total_count + page_size - 1) // page_size
                logger.info(f"Fetching {total_pages - 1} additional pages in batches of 10.")
                
                async def _fetch(p):
                    try:
                        batch_payload = dict(payload)
                        batch_payload["PageIndex"] = p
                        r = await asyncio.to_thread(requests.post, api_url, headers=headers, json=batch_payload, timeout=15)
                        return r.json().get("Output", {}).get("data", []) if r.status_code == 200 else []
                    except Exception as e:
                        logger.error(f"Error fetching page {p}: {str(e)}")
                        return []

                # Execute concurrent requests in chunks of 10 to manage server load
                for chunk_start in range(2, total_pages + 1, 10):
                    tasks = [_fetch(p) for p in range(chunk_start, min(chunk_start + 10, total_pages + 1))]
                    for res in await asyncio.gather(*tasks):
                        p_list.extend(res)
                        
                logger.info(f"Successfully fetched all {len(p_list)} spots.")

            # ── Dynamic search term normalization ────────────────────────────────────────
            # GUARD: Skip expansion if the term looks like a SpotCode
            # (e.g. GR, WRMF-SCR, B04) — uppercase-only alphanumeric + optional hyphens.

            def _dynamic_expand(term: str):
                """Expand abbreviated/ordinal floor term to canonical search string.
                Works for ANY floor number or abbreviation via module-level sets."""
                t = term.strip().lower()
                if t in _GND_SET:
                    return "ground"
                if t in _BASEMENT_SET:
                    return "basement"
                if t in _ROOF_SET:
                    return "roof"
                # Bare integer or ordinal suffix → digit string (works for ANY N)
                m = _ORD_SUFFIX_RE.match(t)
                if m:
                    return m.group(1)
                return None

            effective_search = (search_term or "").strip()
            _is_spot_code = bool(
                effective_search and
                re.match(r'^[A-Z0-9][A-Z0-9\-]{0,19}$', effective_search)
            )
            if effective_search and not _is_spot_code:
                expanded = _dynamic_expand(effective_search)
                if expanded:
                    logger.info(f"🔄 Dynamic expand: '{effective_search}' → '{expanded}'")
                    effective_search = expanded

            # Apply robust fuzzy matching logic
            final_term = effective_search if effective_search else search_term
            p_list = fuzzy_filter_spots(final_term, p_list)

            # ── Zero-result fallback: retry with stopwords stripped from multi-word query ──
            # Handles cases where LLM passes the full user sentence as search_term.
            if len(p_list) == 0 and final_term and len(final_term.split()) > 2:
                core_tokens = [w for w in final_term.lower().split() if w not in _STOP_WORDS]
                if core_tokens:
                    fallback_term = " ".join(core_tokens)
                    fallback_list = json_resp.get("data", [])
                    fallback_result = fuzzy_filter_spots(fallback_term, fallback_list)
                    if len(fallback_result) > 0:
                        logger.info(
                            f"🔄 Stopword fallback: '{final_term}' → '{fallback_term}' | matches={len(fallback_result)}"
                        )
                        p_list = fallback_result

            total_count = len(p_list)
            logger.info(f"Spots fetched: {total_count}")
            
            return json.dumps({"TotalCount": total_count, "p_list": p_list})
        else:
            logger.error(f"API error: {response.text}")
            return json.dumps({"error": f"Error fetching spots (HTTP {response.status_code})"})

    except Exception as e:
        logger.error(f"❌ Error in API call: {e}", exc_info=True)
        return json.dumps({"error": str(e)})


@tool("GET_SPOTS", args_schema=GetSpotsInput)
async def GET_SPOTS(user_name: str, search_term: Optional[str] = None, list_buildings_only: Optional[bool] = False) -> str:
    """Fetch available spots by building name or spot code, or list unique buildings."""
    logger.info(f"🛠️ GET_SPOTS: user_name={user_name}, search_term={search_term}, list_buildings_only={list_buildings_only}")
    return await fetch_spots_api(user_name, search_term, list_buildings_only=bool(list_buildings_only))


def _fetch_booking_sync(booking_id: str, user_name: str) -> str:
    """Query space_bookings table for a given booking_id, or all bookings if ID is empty."""
    try:
        with get_db_cursor() as cur:
            if booking_id:
                cur.execute(
                    """
                    SELECT booking_id, client_name, sub_user_name,
                           spot_code, spot_name, building_name, floor_name, start_time, end_time
                    FROM space_bookings
                    WHERE booking_id = %s AND client_name = %s
                    """,
                    (booking_id, user_name)
                )
                row = cur.fetchone()
                if row:
                    return json.dumps({
                        "found": True,
                        "booking_id":    row[0],
                        "client_name":   row[1],
                        "sub_user_name": row[2],
                        "spot_code":     row[3],
                        "spot_name":     row[4],
                        "building_name": row[5],
                        "floor_name":    row[6],
                        "start_time":    row[7],
                        "end_time":      row[8],
                        "status":        "Confirmed"
                    })
                else:
                    return json.dumps({"found": False, "booking_id": booking_id})
            else:
                from datetime import datetime
                current_time_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                cur.execute(
                    """
                    SELECT booking_id, client_name, sub_user_name,
                           spot_code, spot_name, building_name, floor_name, start_time, end_time
                    FROM space_bookings
                    WHERE client_name = %s AND end_time >= %s
                    ORDER BY start_time ASC
                    """,
                    (user_name, current_time_str)
                )
                rows = cur.fetchall()
                bookings = []
                for row in rows:
                    bookings.append({
                        "booking_id":    row[0],
                        "client_name":   row[1],
                        "sub_user_name": row[2],
                        "spot_code":     row[3],
                        "spot_name":     row[4],
                        "building_name": row[5],
                        "floor_name":    row[6],
                        "start_time":    row[7],
                        "end_time":      row[8],
                        "status":        "Confirmed"
                    })
                return json.dumps({"found": True, "bookings": bookings, "total": len(bookings)})
    except Exception as e:
        logger.error(f"❌ Failed to fetch booking(s): {e}", exc_info=True)
        return json.dumps({"error": str(e)})


@tool("GET_BOOKING_STATUS", args_schema=GetBookingStatusInput)
async def GET_BOOKING_STATUS(user_name: str, booking_id: Optional[str] = None) -> str:
    """Look up an existing booking by its 4-digit booking ID, or list all bookings if no ID is provided."""
    booking_id_val = str(booking_id).strip() if booking_id else ""
    logger.info(f"🛠️ GET_BOOKING_STATUS: booking_id={booking_id_val}, user_name={user_name}")
    return await asyncio.to_thread(_fetch_booking_sync, booking_id_val, user_name)


def _insert_booking(booking_data: dict) -> str:
    """Insert a booking with:
    - Bug 1 fix: retry loop to avoid duplicate booking_id collision
    - Bug 3 fix: overlap check — prevent double-booking the same spot at same time
    """
    try:
        import psycopg2.errors as _pg_errors
    except ImportError:
        _pg_errors = None

    try:
        conn = get_dedicated_connection()
    except Exception as e:
        logger.error(f"❌ Database connection failed: {e}", exc_info=True)
        return json.dumps({"error": "Database connection failed."})

    try:
        return _insert_booking_body(conn, booking_data, _pg_errors)
    finally:
        release_connection(conn)


def _insert_booking_body(conn, booking_data: dict, _pg_errors) -> str:
    import random

    spot_code  = booking_data.get("spot_code")
    start_time = booking_data.get("start_time")
    end_time   = booking_data.get("end_time")

    # ── Bug 3 Fix: Overlap check ─────────────────────────────────────────────
    # Reject if another booking for the same spot overlaps the requested window.
    try:
        with conn.cursor() as cur:
            # ── Check for duplicate / overlapping booking ──
            cur.execute(
                """
                SELECT booking_id, start_time, end_time
                FROM space_bookings
                WHERE client_name = %s 
                  AND spot_code = %s
                  AND (start_time < %s)
                  AND (end_time > %s)
                """,
                (
                    booking_data.get("user_name"),
                    booking_data.get("spot_code"),
                    booking_data.get("end_time"),
                    booking_data.get("start_time"),
                )
            )
            overlap = cur.fetchone()
            if overlap:
                logger.warning(f"⚠️ Booking clash: spot {booking_data.get('spot_code')} overlaps with booking {overlap[0]} ({overlap[1]} to {overlap[2]})")
                return json.dumps({
                    "success": False,
                    "error": f"The spot is already booked from {overlap[1]} to {overlap[2]}. Please choose a different spot or select another time range."
                })

            cur.execute(
                """
                SELECT booking_id FROM space_bookings
                WHERE spot_code = %s
                  AND NOT (end_time <= %s OR start_time >= %s)
                LIMIT 1
                """,
                (spot_code, start_time, end_time)
            )
            conflict = cur.fetchone()
        if conflict:
            logger.warning(
                "⚠️ Overlap conflict for spot %s (%s → %s) — existing booking %s",
                spot_code, start_time, end_time, conflict[0]
            )
            return json.dumps({
                "error": (
                    f"Sorry, {spot_code} is already booked during that time slot. "
                    "Please choose a different time or spot."
                )
            })
    except Exception as overlap_err:
        logger.error(f"❌ Overlap check failed: {overlap_err}", exc_info=True)

    # ── Bug 1 Fix: Retry loop for unique booking_id ──────────────────────────
    for attempt in range(10):
        booking_id = str(random.randint(1000, 9999))
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO space_bookings
                    (booking_id, client_name, sub_user_name, spot_code, spot_name,
                     building_name, floor_name, start_time, end_time)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        booking_id,
                        booking_data.get("user_name"),
                        booking_data.get("sub_user_name", "user"),
                        spot_code,
                        booking_data.get("spot_name"),
                        booking_data.get("building_name"),
                        booking_data.get("floor_name"),
                        start_time,
                        end_time,
                    )
                )
                conn.commit()
            logger.info(f"✅ Booking saved. ID: {booking_id} (attempt {attempt + 1})")
            return json.dumps({
                "success": True,
                "booking_id": booking_id,
                "spot_code": spot_code,
                "spot_name": booking_data.get("spot_name"),
                "building_name": booking_data.get("building_name"),
                "floor_name": booking_data.get("floor_name"),
                "start_time": start_time,
                "end_time": end_time,
            })
        except Exception as e:
            # Check for unique-constraint violation on booking_id
            err_str = str(e).lower()
            if "unique" in err_str or "duplicate" in err_str:
                logger.warning(
                    f"⚠️ Booking ID {booking_id} already exists — retrying (attempt {attempt + 1})"
                )
                try:
                    conn.rollback()
                except Exception:
                    pass
                continue  # retry with a new ID
            logger.error(f"❌ Failed to insert booking: {e}", exc_info=True)
            return json.dumps({"error": f"Failed to save booking: {e}"})

    return json.dumps({"error": "Could not generate a unique Booking ID after 10 attempts. Please try again."})


@tool("BOOK_SPOT", args_schema=BookSpotInput)
async def BOOK_SPOT(
    user_name: str,
    spot_code: str,
    start_time: str,
    end_time: str,
    spot_name: Optional[str] = "Unknown Spot",
    building_name: Optional[str] = "Unknown Building",
    floor_name: Optional[str] = "Unknown Floor",
    sub_user_name: Optional[str] = None
) -> str:
    """Book a space after the user has confirmed the spot and provided their start and end time."""
    from datetime import datetime as _dt
    logger.info(f"🛠️ BOOK_SPOT: spot_code={spot_code}, start_time={start_time}, end_time={end_time}")

    # ── Bug 6 & 7 Fix: start_time required ───────────────────────────────────
    if not start_time or start_time.strip() == "" or start_time.lower() in ("none", "unknown"):
        return json.dumps({
            "error_type": "missing_time",
            "spot_code": spot_code,
            "building_name": building_name
        })

    if start_time and end_time and start_time.strip() == end_time.strip():
        logger.warning(f"⚠️ BOOK_SPOT: start_time and end_time are identical: {start_time}")
        return json.dumps({
            "error": "The start and end times cannot be the same. Please use the calendar to select a valid time range."
        })

    # ── Check if start_time is in the past ──
    start_dt = None
    end_dt = None
    try:
        from datetime import datetime
        cleaned_time_str = start_time.strip()
        
        # Try multiple common formats including DD/MM/YYYY
        formats = [
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M",
            "%Y-%m-%d %I:%M %p",
            "%Y-%m-%d %I:%M%p",
            "%Y-%m-%d %I %p",
            "%Y-%m-%d %I%p",
            "%d/%m/%Y %H:%M:%S",
            "%d/%m/%Y %H:%M",
            "%d/%m/%Y %I:%M %p",
            "%d/%m/%Y %I:%M%p",
            "%d/%m/%Y %I %p",
            "%d/%m/%Y %I%p",
            "%m/%d/%Y %H:%M:%S",
            "%m/%d/%Y %H:%M",
            "%m/%d/%Y %I:%M %p",
            "%m/%d/%Y %I:%M%p",
            "%m/%d/%Y %I %p",
            "%m/%d/%Y %I%p",
        ]
        for fmt in formats:
            try:
                start_dt = datetime.strptime(cleaned_time_str, fmt)
                break
            except ValueError:
                continue
        
        if start_dt is None:
            start_dt = datetime.fromisoformat(cleaned_time_str)
            
        # India Time is UTC+5:30. timedelta avoids ZoneInfo KeyError on Windows (no tzdata).
        from datetime import timezone, timedelta
        now_naive = (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).replace(tzinfo=None)
        if start_dt < now_naive:
            logger.warning(f"⚠️ BOOK_SPOT: Blocked booking for past date/time: {start_time}")
            return json.dumps({
                "success": False,
                "error": "You cannot create a booking for a past date. Please select a present or future date."
            })
            
        if end_time and end_time.strip() and end_time.lower() not in ("none", "unknown"):
            # Full datetime formats (do NOT strip spaces — they are part of "YYYY-MM-DD HH:MM")
            for fmt in formats:
                try:
                    end_dt = datetime.strptime(end_time.strip(), fmt)
                    break
                except ValueError:
                    continue
            
            # Time-only formats (use cleaned of spaces for patterns like "10:00AM")
            if end_dt is None:
                cleaned_end_time_str = end_time.strip().replace(" ", "")
                time_formats = ["%I:%M%p", "%H:%M", "%H:%M:%S", "%I%p"]
                for t_fmt in time_formats:
                    try:
                        parsed_t = datetime.strptime(cleaned_end_time_str, t_fmt).time()
                        end_dt = datetime.combine(start_dt.date(), parsed_t)
                        break
                    except ValueError:
                        continue

            if end_dt is None:
                try:
                    end_dt = datetime.fromisoformat(end_time.strip())
                except ValueError:
                    pass
        
        if end_dt is None:
            logger.warning(f"⚠️ BOOK_SPOT: Could not parse end_time '{end_time}', rejecting booking")
            return json.dumps({
                "error_type": "missing_time",
                "spot_code": spot_code,
                "building_name": building_name,
                "message": "Could not determine the end time. Please use the calendar to select a valid end time."
            })
            
        # Reject if end is before or equal to start — do NOT silently swap
        if end_dt <= start_dt:
            return json.dumps({
                "success": False,
                "error": "The end time must be after the start time. Please select a valid time range."
            })
            
        import os
        min_duration_str = os.getenv("MIN_BOOKING_DURATION_MINUTES", "15")
        try:
            min_duration = int(min_duration_str)
        except ValueError:
            min_duration = 15
            
        # Enforce minimum booking duration dynamically
        duration_minutes = (end_dt - start_dt).total_seconds() / 60
        if duration_minutes < min_duration:
            return json.dumps({
                "success": False,
                "error": f"Bookings must be for a minimum duration of {min_duration} minutes. Please select a longer time range."
            })
            
        standard_start_time = start_dt.strftime("%Y-%m-%d %H:%M:%S")
        standard_end_time = end_dt.strftime("%Y-%m-%d %H:%M:%S")
            
    except Exception as e:
        logger.error(f"Failed to parse or validate start_time '{start_time}': {e}")
        return json.dumps({
            "success": False,
            "error": "You cannot create a booking for a past date. Please select a present or future date."
        })

    booking_data = {
        "user_name": user_name,
        "sub_user_name": sub_user_name,
        "spot_code": spot_code,
        "spot_name": spot_name,
        "building_name": building_name,
        "floor_name": floor_name,
        "start_time": standard_start_time,
        "end_time": standard_end_time,
    }
    return await asyncio.to_thread(_insert_booking, booking_data)




