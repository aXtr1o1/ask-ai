"""
migrate_user.py — On-demand single user data migration
Called manually when a new user is added to the system.
Handles all 11 endpoints:
Assets, PPM, BDM, FA, SB, Contract, Employee,
Location, Building, Floor, Spot
"""

import logging
import requests
from datetime import datetime, timezone

from app.api.database.postgres_client import get_pool
from .config import ENDPOINTS, LOGIN_USERNAME, LOGIN_PASSWORD
from .fetcher import fetch_single_page
from .upsert_assets import upsert_assets
from .upsert_ppm import upsert_ppm
from .upsert_bdm import upsert_bdm
from .upsert_fa import upsert_fa
from .upsert_sb import upsert_sb
from .upsert_contract import upsert_contract
from .upsert_employee import upsert_employee
from .upsert_location import upsert_location
from .upsert_building import upsert_building
from .upsert_floor import upsert_floor
from .upsert_spot import upsert_spot


log = logging.getLogger("migrate_user")
log.setLevel(logging.INFO)

_ch = logging.StreamHandler()
_ch.setFormatter(
    logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
)

if not log.handlers:
    log.addHandler(_ch)


# ─────────────────────────────────────────────────────────────
# Deduplicates a list of records by a given key field
# ─────────────────────────────────────────────────────────────
def _dedup(records: list, key: str) -> list:

    log.info(
        f"    🔍 _dedup START | key={key} | records={len(records)}"
    )

    seen = {}

    for index, r in enumerate(records):

        if index % 500 == 0:
            log.info(
                f"    🔍 _dedup progress | "
                f"key={key} | "
                f"processed={index}/{len(records)}"
            )

        seen[r.get(key) or ""] = r

    result = list(seen.values())

    log.info(
        f"    ✅ _dedup END | "
        f"key={key} | "
        f"input={len(records)} | "
        f"unique={len(result)}"
    )

    return result


# ─────────────────────────────────────────────────────────────
# LOGIN
# ─────────────────────────────────────────────────────────────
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

        logging.info(
            "SmartFM login response | status=%s",
            response.status_code
        )

        logging.info(
            "SmartFM login response body: %s",
            response.text
        )

        response.raise_for_status()

        data = response.json()

        logging.info(
            "SmartFM login JSON parsed | keys=%s",
            list(data.keys()) if isinstance(data, dict) else type(data)
        )

        token = data.get("token")
        user_id = data.get("userId")

        logging.info(
            "SmartFM login result | "
            "token_exists=%s | "
            "token_length=%s | "
            "userId=%s",
            bool(token),
            len(token) if token else 0,
            user_id
        )

        if not token:
            logging.error(
                "❌ SmartFM login succeeded but token is missing"
            )

        if not user_id:
            logging.warning(
                "⚠️ SmartFM login succeeded but userId is missing"
            )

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
# MIGRATE USER
#
# 1. Fetch + Upsert all endpoint data
# 2. If ALL endpoints succeed:
#       → insert client_sync_config
#       → commit
# 3. If ANY endpoint fails:
#       → rollback
#       → do NOT insert client_sync_config
#
# User insertion is handled by the caller after status == "ok"
# ─────────────────────────────────────────────────────────────
def migrate_user(
    client_name: str,
    base_url:    str,
    user_id:     int,
    user_name:   str,
    jwt_token:   str,
) -> dict:

    log.info(
        "Migrating user: %s -> %s",
        user_name,
        user_id
    )

    if not jwt_token:

        auth = get_tokens(
            base_url=base_url,
            username=LOGIN_USERNAME,
            password=LOGIN_PASSWORD
        )

        token = auth["token"]
        smfm_user_id = auth["userId"]

        logging.info(
            "token: %s",
            token
        )

        jwt_token = "Bearer " + token # Ensure the token is prefixed with "Bearer "

        # NOTE:
        # Do NOT overwrite user_id here.
        #
        # user_id = real application/database user identifier
        # smfm_user_id = SmartFM internal userId used by API fetch
        #
        # Existing fetcher.py design receives user_id here.
        logging.info(
            "SmartFM userId=%s (fetch only) | "
            "keeping real user_id=%s",
            smfm_user_id,
            user_id
        )

    if jwt_token:

        logging.info(
            "got jwt token %s",
            jwt_token
        )

    migrate_start = datetime.now(timezone.utc)

    log.info("=" * 60)

    log.info(
        f"🚀 MIGRATE USER STARTED | "
        f"client={client_name} | "
        f"user_id={user_id} | "
        f"user_name={user_name}"
    )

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

        conn = get_pool()
        cursor = conn.cursor()

    except Exception as e:

        log.critical(
            f"❌ DB connection failed: {e}"
        )

        return {
            "error": str(e)
        }

    # ── STEP 1: Fetch + Upsert for all endpoints ──────────────
    #
    # last_synced_at = None
    # → fetches ALL records
    #
    # client_sync_config is NOT inserted yet.
    #
    # It will only be inserted after ALL endpoints succeed.

    last_synced_at = None
    all_endpoints_ok = True

    for endpoint in ENDPOINTS:

        log.info(
            f"\n  🔄 Endpoint: {endpoint}"
        )

        page_index = 1
        all_records = []
        endpoint_ok = True

        # ── Collect ALL pages ─────────────────────────────────

        while True:

            try:

                records = fetch_single_page(
                    base_url,
                    jwt_token,
                    user_id,
                    endpoint,
                    last_synced_at,
                    page_index
                )

            except Exception as e:

                log.error(
                    f"  ❌ fetch page {page_index} "
                    f"crashed for {endpoint}: {e}"
                )

                endpoint_ok = False
                all_endpoints_ok = False

                break

            if not records:

                if page_index == 1:

                    log.info(
                        f"  ℹ️  {endpoint} returned 0 records "
                        f"— nothing to upsert."
                    )

                else:

                    log.info(
                        f"  [{endpoint}] Pagination complete "
                        f"at page {page_index}."
                    )

                break

            log.info(
                f"  [{endpoint}] Page {page_index} → "
                f"{len(records)} records "
                f"(total so far: "
                f"{len(all_records) + len(records)})"
            )

            all_records.extend(records)

            page_index += 1

        # ── Fetch failed ───────────────────────────────────────

        if not endpoint_ok:

            summary["endpoints"][endpoint] = {
                "records_fetched": len(all_records),
                "inserted":        0,
                "updated":         0,
                "errors":          len(all_records),
                "status":          "error",
            }

            continue

        # ── Nothing fetched → skip upsert ─────────────────────

        if not all_records:

            summary["endpoints"][endpoint] = {
                "records_fetched": 0,
                "inserted":        0,
                "updated":         0,
                "errors":          0,
                "status":          "ok",
            }

            continue

        # ── Global dedup across ALL pages ──────────────────────

        log.info(
            f"  [{endpoint}] BEFORE DEDUP | "
            f"records={len(all_records)}"
        )

        raw_count = len(all_records)

        # This tells us exactly when each dedup function starts.

        if endpoint == "/getAssets":

            log.info(
                "  [/getAssets] Calling _dedup..."
            )

            all_records = _dedup(
                all_records,
                "AssetTagNo"
            )

            log.info(
                "  [/getAssets] _dedup returned."
            )

        elif endpoint == "/getPPM":

            log.info(
                "  [/getPPM] Calling _dedup..."
            )

            all_records = _dedup(
                all_records,
                "WorkOrder"
            )

            log.info(
                "  [/getPPM] _dedup returned."
            )

        elif endpoint == "/getBDM":

            log.info(
                "  [/getBDM] Calling _dedup..."
            )

            all_records = _dedup(
                all_records,
                "ComplaintNo"
            )

            log.info(
                "  [/getBDM] _dedup returned."
            )

        elif endpoint == "/getFA":

            log.info(
                "  [/getFA] Calling _dedup..."
            )

            all_records = _dedup(
                all_records,
                "RMComplaintNo"
            )

            log.info(
                "  [/getFA] _dedup returned."
            )

        elif endpoint == "/getSB":

            log.info(
                "  [/getSB] Calling _dedup..."
            )

            all_records = _dedup(
                all_records,
                "SBCreWorkOrder"
            )

            log.info(
                "  [/getSB] _dedup returned."
            )

        elif endpoint == "/getContract":

            log.info(
                "  [/getContract] Calling _dedup..."
            )

            all_records = _dedup(
                all_records,
                "ContractIDPK"
            )

            log.info(
                "  [/getContract] _dedup returned."
            )

        elif endpoint == "/getEmployee":

            log.info(
                "  [/getEmployee] Calling _dedup..."
            )

            all_records = _dedup(
                all_records,
                "EmployeeIDPK"
            )

            log.info(
                "  [/getEmployee] _dedup returned."
            )

        elif endpoint == "/getLocation":

            log.info(
                "  [/getLocation] Calling _dedup..."
            )

            all_records = _dedup(
                all_records,
                "LocationIDPK"
            )

            log.info(
                "  [/getLocation] _dedup returned."
            )

        elif endpoint == "/getBuilding":

            log.info(
                "  [/getBuilding] Calling _dedup..."
            )

            all_records = _dedup(
                all_records,
                "BuildingIDPK"
            )

            log.info(
                "  [/getBuilding] _dedup returned."
            )

        elif endpoint == "/getFloor":

            log.info(
                "  [/getFloor] Calling _dedup..."
            )

            all_records = _dedup(
                all_records,
                "FloorIDPK"
            )

            log.info(
                "  [/getFloor] _dedup returned."
            )

        elif endpoint == "/getSpot":

            log.info(
                "  [/getSpot] Calling _dedup..."
            )

            all_records = _dedup(
                all_records,
                "SpotIDPK"
            )

            log.info(
                "  [/getSpot] _dedup returned."
            )

        else:

            log.warning(
                f"  ⚠️ No dedup key defined for {endpoint}"
            )

        dedup_count = len(all_records)

        dupes_removed = raw_count - dedup_count

        log.info(
            f"  [{endpoint}] AFTER DEDUP | "
            f"raw={raw_count} | "
            f"unique={dedup_count}"
        )

        if dupes_removed > 0:

            log.info(
                f"  [{endpoint}] ⚠️ Removed "
                f"{dupes_removed} duplicate(s) — "
                f"{dedup_count} unique records remain."
            )

        # ── Single upsert with clean unique records ─────────────

        ins = upd = err = 0

        try:

            log.info(
                f"  [{endpoint}] Starting upsert | "
                f"records={dedup_count}"
            )

            if endpoint == "/getAssets":

                ins, upd, err = upsert_assets(
                    cursor,
                    all_records,
                    user_id,
                    client_name
                )

            elif endpoint == "/getPPM":

                ins, upd, err = upsert_ppm(
                    cursor,
                    all_records,
                    user_id,
                    client_name
                )

            elif endpoint == "/getBDM":

                ins, upd, err = upsert_bdm(
                    cursor,
                    all_records,
                    user_id,
                    client_name
                )

            elif endpoint == "/getFA":

                ins, upd, err = upsert_fa(
                    cursor,
                    all_records,
                    user_id,
                    client_name
                )

            elif endpoint == "/getSB":

                ins, upd, err = upsert_sb(
                    cursor,
                    all_records,
                    user_id,
                    client_name
                )

            elif endpoint == "/getContract":

                ins, upd, err = upsert_contract(
                    cursor,
                    all_records,
                    user_id,
                    client_name
                )

            elif endpoint == "/getEmployee":

                ins, upd, err = upsert_employee(
                    cursor,
                    all_records,
                    user_id,
                    client_name
                )

            elif endpoint == "/getLocation":

                ins, upd, err = upsert_location(
                    cursor,
                    all_records,
                    user_id,
                    client_name
                )

            elif endpoint == "/getBuilding":

                ins, upd, err = upsert_building(
                    cursor,
                    all_records,
                    user_id,
                    client_name
                )

            elif endpoint == "/getFloor":

                ins, upd, err = upsert_floor(
                    cursor,
                    all_records,
                    user_id,
                    client_name
                )

            elif endpoint == "/getSpot":

                ins, upd, err = upsert_spot(
                    cursor,
                    all_records,
                    user_id,
                    client_name
                )

            else:

                log.warning(
                    f"  Unknown endpoint {endpoint} — skipping."
                )

                endpoint_ok = False
                all_endpoints_ok = False

                del all_records

                continue

            # ── IMPORTANT ─────────────────────────────────────
            #
            # If even one upsert error occurs,
            # entire user migration is considered failed.
            #
            # ──────────────────────────────────────────────────

            if err > 0:

                endpoint_ok = False
                all_endpoints_ok = False

                log.error(
                    f"  ❌ [{endpoint}] "
                    f"upsert completed with {err} error(s)."
                )

                conn.rollback()

            else:
                conn.commit()

                log.info(
                    f"  [{endpoint}] ✅ Upsert returned | "
                    f"inserted={ins} | "
                    f"updated={upd} | "
                    f"errors={err}"
                )

        except Exception as e:

            log.error(
                f"  ❌ Upsert crashed for {endpoint}: {e}"
            )

            conn.rollback()

            endpoint_ok = False
            all_endpoints_ok = False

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
            f"inserted={ins} (new) | "
            f"updated={upd} (existing) | "
            f"errors={err}"
        )

    # ─────────────────────────────────────────────────────────
    # STEP 2:
    # Insert client_sync_config ONLY AFTER
    # ALL endpoint migrations succeed.
    # ─────────────────────────────────────────────────────────

    log.info(
        f"\n  🔄 STEP 2: Insert client_sync_config "
        f"for [{client_name}]: "
        f"[{user_id}] -> [{user_name}]"
    )

    if not all_endpoints_ok:

        log.error(
            f"  ❌ Migration failed for [{client_name}]"
        )

        log.error(
            f"  ❌ client_sync_config will NOT be inserted."
        )

        conn.rollback()

        summary["status"] = "migration_failed"

    else:

        try:

            # ── Check if client already exists ────────────────

            cursor.execute(
                """
                SELECT id
                FROM client_sync_config
                WHERE client_name = %s
                  AND user_id = %s
                """,
                (
                    client_name,
                    user_id
                )
            )

            existing = cursor.fetchone()

            if existing:

                log.warning(
                    f"  ⚠️  [{client_name}] already exists "
                    f"in client_sync_config — skipping INSERT."
                )

            else:

                cursor.execute(
                    """
                    INSERT INTO client_sync_config
                        (
                            client_name,
                            base_url,
                            user_id,
                            user_name,
                            jwt_token,
                            last_synced_at
                        )
                    VALUES
                        (
                            %s,
                            %s,
                            %s,
                            %s,
                            %s,
                            NOW()
                        )
                    """,
                    (
                        client_name,
                        base_url,
                        user_id,
                        user_name,
                        jwt_token
                    )
                )

                log.info(
                    f"  ✅ New row inserted into "
                    f"client_sync_config for [{client_name}]"
                )

            # ── Commit migration + client_sync_config ─────────

            conn.commit()

            summary["synced_at"] = (
                datetime.now(timezone.utc).isoformat()
            )

            summary["status"] = "ok"

            log.info(
                f"\n  ✅ ALL endpoint migrations succeeded "
                f"for [{client_name}]"
            )

            log.info(
                f"  ✅ client_sync_config handled successfully "
                f"for [{client_name}]"
            )

            log.info(
                f"  ✅ Migration complete for [{client_name}]"
            )

        except Exception as e:

            log.error(
                f"  ❌ Failed to insert/check "
                f"client_sync_config for [{client_name}]: {e}"
            )

            conn.rollback()

            summary["status"] = "insert_failed"

            return summary

    elapsed = (
        datetime.now(timezone.utc) - migrate_start
    ).total_seconds()

    log.info(
        f"\n{'=' * 60}"
    )

    log.info(
        f"✅ MIGRATE USER COMPLETED in "
        f"{round(elapsed, 2)}s | "
        f"client={client_name}"
    )

    log.info(
        f"{'=' * 60}\n"
    )

    summary["elapsed_seconds"] = round(
        elapsed,
        2
    )

    cursor.close()
    conn.close()

    return summary


# you can use this function directly for checking. direct file call.
#
# if __name__ == "__main__":
#
#     import sys
#     import logging
#
#     logging.basicConfig(
#         level=logging.INFO,
#         format="%(asctime)s | %(levelname)-8s | %(message)s",
#         datefmt="%Y-%m-%d %H:%M:%S",
#         handlers=[
#             logging.StreamHandler(),
#             logging.FileHandler(
#                 "migrate_user.log",
#                 mode="a",
#                 encoding="utf-8"
#             ),
#         ],
#     )
#
#     result = migrate_user(
#         client_name = "poc",
#         base_url    = "",
#         user_id     = 1,
#         user_name   = "poc",
#         jwt_token   = "",
#     )
#
#     print("\n" + "=" * 60)
#     print("MIGRATION RESULT SUMMARY")
#     print("=" * 60)
#
#     print(f"Client     : {result.get('client_name')}")
#     print(f"Status     : {result.get('status')}")
#     print(f"Synced At  : {result.get('synced_at')}")
#     print(f"Elapsed    : {result.get('elapsed_seconds')}s")
#
#     print("\nEndpoint Breakdown:")
#
#     for endpoint, stats in result.get("endpoints", {}).items():
#
#         print(f"  {endpoint}")
#         print(f"    fetched  : {stats.get('records_fetched')}")
#         print(f"    inserted : {stats.get('inserted')}")
#         print(f"    updated  : {stats.get('updated')}")
#         print(f"    errors   : {stats.get('errors')}")
#         print(f"    status   : {stats.get('status')}")
#
#     print("=" * 60)