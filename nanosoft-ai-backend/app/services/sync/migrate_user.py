"""
migrate_user.py — On-demand single user data migration
Called manually when a new user is added to the system.
Handles all 5 endpoints: Assets, PPM, BDM, FA, SB
"""

import logging
from datetime import datetime, timezone

from app.api.database.postgres_client import get_pool
from .config import ENDPOINTS,LOGIN_USERNAME,LOGIN_PASSWORD
from .fetcher import fetch_single_page
from .upsert_assets import upsert_assets
from .upsert_ppm import upsert_ppm
from .upsert_bdm import upsert_bdm
from .upsert_fa import upsert_fa
from .upsert_sb import upsert_sb

log = logging.getLogger("migrate_user")
log.setLevel(logging.INFO)
_ch = logging.StreamHandler()
_ch.setFormatter(logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s"))
if not log.handlers:
    log.addHandler(_ch)


# ─────────────────────────────────────────────────────────────
# Deduplicates a list of records by a given key field
# ─────────────────────────────────────────────────────────────
def _dedup(records: list, key: str) -> list:
    seen = {}
    for r in records:
        seen[r.get(key) or ""] = r
    return list(seen.values())

import requests

def get_tokens(base_url, username, password):

    login_url = f"{base_url.rstrip('/')}/login"

    payload = {
        "username": username,
        "password": password,
    }
    logging.info("Login URL: %s", login_url)

    try:
        response = requests.post(
            login_url,
            json=payload,
            timeout=30,
        )

        logging.info("SmartFM login response | status=%s",response.status_code)
        logging.info("SmartFM login response body: %s",response.text)

        response.raise_for_status()
        data = response.json()

        logging.info("SmartFM login JSON parsed | keys=%s", list(data.keys()) if isinstance(data, dict) else type(data))

        token = data.get("token")
        user_id = data.get("userId")

        logging.info("SmartFM login result | token_exists=%s | token_length=%s | userId=%s",bool(token),len(token) if token else 0,user_id)

        if not token:
            logging.error("❌ SmartFM login succeeded but token is missing")

        if not user_id:
            logging.warning("⚠️ SmartFM login succeeded but userId is missing")

        return {
            "token": token,
            "userId": user_id,
        }

    except requests.RequestException as e:
        logging.error(
            "❌ SmartFM authentication request failed: %s",
            e,
            exc_info=True
        )

        raise RuntimeError(
            f"Failed to authenticate with SmartFM API: {e}"
        ) from e

    except (ValueError, KeyError) as e:
        logging.error(
            "❌ Failed to parse SmartFM login response: %s",
            e,
            exc_info=True
        )

        raise RuntimeError(
            f"Invalid SmartFM login response: {e}"
        ) from e
# ─────────────────────────────────────────────────────────────
# MIGRATE USER — 5 endpoints: Assets, PPM, BDM, FA, SB
# 1. Insert new row into client_sync_config (last_synced_at = NULL)
#    → If client_name already exists → skip insert, log warning
# 2. Fetch ALL data from all 5 endpoints using provided jwt + user_id
# 3. Upsert records into respective tables
# 4. Update last_synced_at = NOW() only after all migrations succeed
# ─────────────────────────────────────────────────────────────
def migrate_user(
    client_name: str,
    base_url:    str,
    user_id:     int,
    user_name:   str,
    jwt_token:   str,
) -> dict:

    if not jwt_token:
        logging.info("Bro jwt empty bro")
        token,userId = get_tokens(base_url=base_url, username=LOGIN_USERNAME, password=LOGIN_PASSWORD)
        logging.info("got the token broo: %s", token)
        jwt_token=token

    if jwt_token:
        logging.info("got the jwt token from the header gng",jwt_token)

    migrate_start = datetime.now(timezone.utc)
    log.info("=" * 60)
    log.info(f"🚀 MIGRATE USER STARTED | client={client_name} | user_id={user_id} | user_name={user_name}")
    log.info("=" * 60)

    summary = {
        "client_name": client_name,
        "user_id":     user_id,
        "user_name":   user_name,
        "status":      "ok",
        "endpoints":   {},
        "synced_at":   None,
    }

    # ── Connect to DB ─────────────────────────────────────────
    try:
        conn   = get_pool()
        cursor = conn.cursor()
    except Exception as e:
        log.critical(f"❌ DB connection failed: {e}")
        return {"error": str(e)}

    # ── STEP 1: Insert new row if client_name does not exist ──
    try:
        cursor.execute("""
            SELECT id FROM client_sync_config WHERE client_name = %s
        """, (client_name,))
        existing = cursor.fetchone()

        if existing:
            log.warning(f"  ⚠️  [{client_name}] already exists in client_sync_config — skipping INSERT.")
        else:
            cursor.execute("""
                INSERT INTO client_sync_config
                    (client_name, base_url, user_id, user_name, jwt_token, last_synced_at)
                VALUES
                    (%s, %s, %s, %s, %s, NULL)
            """, (client_name, base_url, user_id, user_name, jwt_token))
            conn.commit()
            log.info(f"  ✅ New row inserted into client_sync_config for [{client_name}] — last_synced_at=NULL")

    except Exception as e:
        log.error(f"  ❌ Failed to insert/check client_sync_config for [{client_name}]: {e}")
        conn.rollback()
        cursor.close()
        conn.close()
        summary["status"] = "insert_failed"
        return summary

    # ── STEP 2 + 3: Fetch + Upsert for all 5 endpoints ───────
    # last_synced_at = None → fetches ALL records (full initial load)
    last_synced_at = None
    synced_any     = False

    for endpoint in ENDPOINTS:
        log.info(f"\n  🔄 Endpoint: {endpoint}")

        page_index  = 1
        all_records = []
        endpoint_ok = True

        # ── Collect ALL pages ─────────────────────────────────
        while True:
            try:
                records = fetch_single_page(
                    base_url, jwt_token, user_id,
                    endpoint, last_synced_at, page_index
                )
            except Exception as e:
                log.error(f"  ❌ fetch page {page_index} crashed for {endpoint}: {e}")
                endpoint_ok = False
                break

            if not records:
                if page_index == 1:
                    log.info(f"  ℹ️  {endpoint} returned 0 records — nothing to upsert.")
                else:
                    log.info(f"  [{endpoint}] Pagination complete at page {page_index}.")
                break

            log.info(f"  [{endpoint}] Page {page_index} → {len(records)} records (total so far: {len(all_records) + len(records)})")
            all_records.extend(records)
            page_index += 1

        # ── nothing fetched → skip upsert ─────────────────────
        if not all_records:
            summary["endpoints"][endpoint] = {
                "records_fetched": 0,
                "inserted":        0,
                "updated":         0,
                "errors":          0,
                "status":          "ok" if endpoint_ok else "error",
            }
            continue

        # ── Global dedup across ALL pages ──────────────────────
        raw_count = len(all_records)

        if endpoint == "/getAssets":
            all_records = _dedup(all_records, "AssetTagNo")
        elif endpoint == "/getPPM":
            all_records = _dedup(all_records, "WorkOrder")
        elif endpoint == "/getBDM":
            all_records = _dedup(all_records, "ComplaintNo")
        elif endpoint == "/getFA":
            all_records = _dedup(all_records, "RMComplaintNo")
        elif endpoint == "/getSB":
            all_records = _dedup(all_records, "SBCreWorkOrder")

        dedup_count   = len(all_records)
        dupes_removed = raw_count - dedup_count

        if dupes_removed > 0:
            log.info(f"  [{endpoint}] ⚠️  Removed {dupes_removed} duplicate(s) — {dedup_count} unique records remain.")

        # ── Single upsert with clean unique records ─────────────
        ins = upd = err = 0
        try:
            if endpoint == "/getAssets":
                ins, upd, err = upsert_assets(cursor, all_records, user_id, user_name)
            elif endpoint == "/getPPM":
                ins, upd, err = upsert_ppm(cursor, all_records, user_id, user_name)
            elif endpoint == "/getBDM":
                ins, upd, err = upsert_bdm(cursor, all_records, user_id, user_name)
            elif endpoint == "/getFA":
                ins, upd, err = upsert_fa(cursor, all_records, user_id, user_name)
            elif endpoint == "/getSB":
                ins, upd, err = upsert_sb(cursor, all_records, user_id, user_name)
            else:
                log.warning(f"  Unknown endpoint {endpoint} — skipping.")
                del all_records
                continue

            if err > 0:
                conn.rollback()
            else:
                synced_any = True

        except Exception as e:
            log.error(f"  ❌ Upsert crashed for {endpoint}: {e}")
            conn.rollback()
            endpoint_ok = False
            err = dedup_count

        # ── free memory ────────────────────────────────────────
        del all_records

        summary["endpoints"][endpoint] = {
            "records_fetched": dedup_count,
            "inserted":        ins,
            "updated":         upd,
            "errors":          err,
            "status":          "ok" if endpoint_ok else "error",
        }
        log.info(
            f"  [{endpoint}] ✅ fetched={dedup_count} | "
            f"inserted={ins} (new) | updated={upd} (existing) | errors={err}"
        )

    # ── STEP 4: Update last_synced_at only if all succeeded ───
    if synced_any:
        try:
            cursor.execute("""
                UPDATE client_sync_config
                SET last_synced_at = now()
                WHERE client_name = %s
            """, (client_name,))
            conn.commit()
            summary["synced_at"] = datetime.now(timezone.utc).isoformat()
            log.info(f"\n  ✅ last_synced_at updated for [{client_name}] — migration complete.")
            summary["status"] = "ok"
        except Exception as e:
            log.error(f"  ❌ Failed to update last_synced_at for [{client_name}]: {e}")
            conn.rollback()
            summary["status"] = "timestamp_update_failed"
    else:
        log.info(f"  ℹ️  No data migrated for [{client_name}] — last_synced_at left as NULL for retry.")
        summary["status"] = "no_data_migrated"

    elapsed = (datetime.now(timezone.utc) - migrate_start).total_seconds()
    log.info(f"\n{'='*60}")
    log.info(f"✅ MIGRATE USER COMPLETED in {round(elapsed, 2)}s | client={client_name}")
    log.info(f"{'='*60}\n")

    summary["elapsed_seconds"] = round(elapsed, 2)

    cursor.close()
    conn.close()
    return summary

#you can use this function directly  for checking. direct file call .
# if __name__ == "__main__":
#     import sys
#     import logging

#     logging.basicConfig(
#         level=logging.INFO,
#         format="%(asctime)s | %(levelname)-8s | %(message)s",
#         datefmt="%Y-%m-%d %H:%M:%S",
#         handlers=[
#             logging.StreamHandler(),
#             logging.FileHandler("migrate_user.log", mode="a", encoding="utf-8"),
#         ],
#     )

#     result = migrate_user(
#         client_name = "poc",
#         base_url    = "",
#         user_id     = 1,
#         user_name   = "poc",
#         jwt_token   = "",
        
#     )

#     print("\n" + "=" * 60)
#     print("MIGRATION RESULT SUMMARY")
#     print("=" * 60)
#     print(f"Client     : {result.get('client_name')}")
#     print(f"Status     : {result.get('status')}")
#     print(f"Synced At  : {result.get('synced_at')}")
#     print(f"Elapsed    : {result.get('elapsed_seconds')}s")
#     print("\nEndpoint Breakdown:")
#     for endpoint, stats in result.get("endpoints", {}).items():
#         print(f"  {endpoint}")
#         print(f"    fetched  : {stats.get('records_fetched')}")
#         print(f"    inserted : {stats.get('inserted')}")
#         print(f"    updated  : {stats.get('updated')}")
#         print(f"    errors   : {stats.get('errors')}")
#         print(f"    status   : {stats.get('status')}")
#     print("=" * 60)