"""
migrate_user.py — On-demand single user data migration
Called manually when a new user is added to the system.
Handles all 11 endpoints concurrently using a worker pool and dedicated DB connections:
Assets, PPM, BDM, FA, SB, Contract, Employee,
Location, Building, Floor, Spot
"""

import concurrent.futures
import logging
import requests
from datetime import datetime, timezone
from requests.adapters import HTTPAdapter

from app.api.database.postgres_client import get_dedicated_connection, release_connection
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
from .upsert_contract_hierarchy import upsert_contract_hierarchy
from .upsert_emp_deployment import upsert_emp_deployment
from .upsert_sub_components import upsert_sub_components
from .upsert_asset_warranty import upsert_asset_warranty
from .upsert_asset_spare_parts import upsert_asset_spare_parts
from .upsert_asset_frequency import upsert_asset_frequency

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
# Endpoint Configuration: Dedup Key & Upsert Function Mapping
# ─────────────────────────────────────────────────────────────
ENDPOINT_CONFIG = {
    "/getAssets": {
        "dedup_key": "AssetTagNo",
        "upsert_fn": upsert_assets,
    },
    "/getPPM": {
        "dedup_key": "WorkOrder",
        "upsert_fn": upsert_ppm,
    },
    "/getBDM": {
        "dedup_key": "ComplaintNo",
        "upsert_fn": upsert_bdm,
    },
    "/getFA": {
        "dedup_key": "RMComplaintNo",
        "upsert_fn": upsert_fa,
    },
    "/getSB": {
        "dedup_key": "SBCreWorkOrder",
        "upsert_fn": upsert_sb,
    },
    "/getContract": {
        "dedup_key": "ContractIDPK",
        "upsert_fn": upsert_contract,
    },
    "/getEmployee": {
        "dedup_key": "EmployeeIDPK",
        "upsert_fn": upsert_employee,
    },
    "/getLocation": {
        "dedup_key": "LocationIDPK",
        "upsert_fn": upsert_location,
    },
    "/getBuilding": {
        "dedup_key": "BuildingIDPK",
        "upsert_fn": upsert_building,
    },
    "/getFloor": {
        "dedup_key": "FloorIDPK",
        "upsert_fn": upsert_floor,
    },
    "/getSpot": {
        "dedup_key": "SpotIDPK",
        "upsert_fn": upsert_spot,
    },
    "/getHierarchy": {
        "dedup_key": "HierarchyIDPK",
        "upsert_fn": upsert_contract_hierarchy,
    },
    "/EmpDeployment": {
        "dedup_key": "EmpDeploymentDetailsIDPK",
        "upsert_fn": upsert_emp_deployment,
    },
    "/getAssetSubComponent": {
        "dedup_key": "SubComponentIDPK",
        "upsert_fn": upsert_sub_components,
    },
    "/AssetWarranty": {
        "dedup_key": "AssetWarrantyIDPK",
        "upsert_fn": upsert_asset_warranty,
    },
    "/AssetSpareParts": {
        "dedup_key": "AssSparePartsIDPK",
        "upsert_fn": upsert_asset_spare_parts,
    },
    "/AssetFrequency": {
        "dedup_key": "AssetFreqIDPK",
        "upsert_fn": upsert_asset_frequency,
    },
}

# ─────────────────────────────────────────────────────────────
# Deduplicates a list of records by a given key field
# ─────────────────────────────────────────────────────────────
def _dedup(records: list, key: str) -> list:
    seen = {}
    for r in records:
        seen[r.get(key) or ""] = r
    return list(seen.values())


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

        response.raise_for_status()

        data = response.json()
        token = data.get("token")
        user_id = data.get("userId")

        logging.info(
            "SmartFM login result | token_exists=%s | token_length=%s | userId=%s",
            bool(token),
            len(token) if token else 0,
            user_id
        )

        if not token:
            logging.error("❌ SmartFM login succeeded but token is missing")

        if not user_id:
            logging.warning("⚠️ SmartFM login succeeded but userId is missing")

        return {
            "token": token,
            "userId": user_id,
        }

    except requests.RequestException as e:
        logging.error("❌ SmartFM authentication request failed: %s", e, exc_info=True)
        raise RuntimeError(f"Failed to authenticate with SmartFM API: {e}") from e

    except (ValueError, KeyError) as e:
        logging.error("❌ Failed to parse SmartFM login response: %s", e, exc_info=True)
        raise RuntimeError(f"Invalid SmartFM login response: {e}") from e


# ─────────────────────────────────────────────────────────────
# WORKER: Process a single endpoint (fetch all pages + upsert)
# ─────────────────────────────────────────────────────────────
def _process_single_endpoint(
    endpoint: str,
    base_url: str,
    jwt_token: str,
    user_id: int,
    client_name: str,
    last_synced_at,
    session: requests.Session | None = None,
) -> dict:
    log.info(f"\n  🔄 Endpoint: {endpoint} (worker started)")

    cfg = ENDPOINT_CONFIG.get(endpoint)
    if not cfg:
        log.warning(f"  Unknown endpoint {endpoint} — skipping.")
        return {
            "endpoint": endpoint,
            "records_fetched": 0,
            "inserted": 0,
            "updated": 0,
            "errors": 1,
            "status": "error",
        }

    dedup_key = cfg["dedup_key"]
    upsert_fn = cfg["upsert_fn"]

    conn = get_dedicated_connection()
    try:
        cursor = conn.cursor()
        page_index = 1
        total_records_fetched = 0
        total_inserted = 0
        total_updated = 0
        total_errors = 0
        endpoint_ok = True

        while True:
            try:
                records = fetch_single_page(
                    base_url=base_url,
                    jwt_token=jwt_token,
                    user_id=user_id,
                    endpoint=endpoint,
                    last_synced_at=last_synced_at,
                    page_index=page_index,
                    session=session,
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

            log.info(
                f"  [{endpoint}] Page {page_index} → {len(records)} records "
                f"(total so far: {total_records_fetched + len(records)})"
            )

            raw_count = len(records)
            records = _dedup(records, dedup_key)
            dedup_count = len(records)
            dupes_removed = raw_count - dedup_count
            if dupes_removed > 0:
                log.info(
                    f"  [{endpoint}] ⚠️ Removed {dupes_removed} duplicate(s) — "
                    f"{dedup_count} unique records remain."
                )

            ins = upd = err = 0
            try:
                log.info(f"  [{endpoint}] Starting upsert | records={dedup_count}")
                ins, upd, err = upsert_fn(cursor, records, user_id, client_name)

                if err > 0:
                    endpoint_ok = False
                    log.error(f"  ❌ [{endpoint}] upsert completed with {err} error(s).")
                    conn.rollback()
                    break
                else:
                    conn.commit()
                    log.info(
                        f"  [{endpoint}] ✅ Upsert returned | "
                        f"inserted={ins} | updated={upd} | errors={err}"
                    )
            except Exception as e:
                log.error(f"  ❌ Upsert crashed for {endpoint}: {e}", exc_info=True)
                conn.rollback()
                endpoint_ok = False
                err = dedup_count
                break

            total_records_fetched += dedup_count
            total_inserted += ins
            total_updated += upd
            total_errors += err
            page_index += 1

        cursor.close()

        status_str = "ok" if endpoint_ok else "error"
        if endpoint_ok:
            log.info(
                f"  [{endpoint}] ✅ fetched={total_records_fetched} | "
                f"inserted={total_inserted} (new) | updated={total_updated} (existing) | "
                f"errors={total_errors}"
            )

        return {
            "endpoint": endpoint,
            "records_fetched": total_records_fetched,
            "inserted": total_inserted,
            "updated": total_updated,
            "errors": total_errors if (not endpoint_ok and total_errors == 0) else total_errors,
            "status": status_str,
        }
    finally:
        try:
            conn.rollback()
        except Exception:
            pass
        release_connection(conn)


# ─────────────────────────────────────────────────────────────
# MIGRATE USER
#
# 1. Fetch + Upsert all endpoint data concurrently
# 2. If ALL endpoints succeed:
#       → insert client_sync_config
#       → commit
# 3. If ANY endpoint fails:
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

    log.info("Migrating user: %s -> %s", user_name, user_id)

    if not jwt_token:
        auth = get_tokens(
            base_url=base_url,
            username=LOGIN_USERNAME,
            password=LOGIN_PASSWORD
        )

        token = auth["token"]
        smfm_user_id = auth["userId"]
        jwt_token = "Bearer " + token if token and not token.startswith("Bearer ") else token

        logging.info(
            "SmartFM userId=%s (fetch only) | keeping real user_id=%s",
            smfm_user_id,
            user_id
        )

    logging.info(
        "jwt_token initialized | token_length=%s",
        len(jwt_token) if jwt_token else 0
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

    last_synced_at = None
    all_endpoints_ok = True

    # ── Reusable pooled HTTP Session for keep-alive connections ─
    session = requests.Session()
    adapter = HTTPAdapter(
        pool_connections=15,
        pool_maxsize=15,
        max_retries=0,
    )
    session.mount("https://", adapter)
    session.mount("http://", adapter)

    # ── STEP 1: Fetch + Upsert all endpoints concurrently ─────
    max_workers = min(len(ENDPOINTS), 5)
    log.info(
        f"⚡ Running {len(ENDPOINTS)} endpoints concurrently with {max_workers} worker threads..."
    )

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_ep = {
                executor.submit(
                    _process_single_endpoint,
                    endpoint=ep,
                    base_url=base_url,
                    jwt_token=jwt_token,
                    user_id=user_id,
                    client_name=client_name,
                    last_synced_at=last_synced_at,
                    session=session,
                ): ep
                for ep in ENDPOINTS
            }

            for future in concurrent.futures.as_completed(future_to_ep):
                ep = future_to_ep[future]
                try:
                    res = future.result()
                    summary["endpoints"][ep] = {
                        "records_fetched": res["records_fetched"],
                        "inserted":        res["inserted"],
                        "updated":         res["updated"],
                        "errors":          res["errors"],
                        "status":          res["status"],
                    }
                    if res["status"] != "ok":
                        all_endpoints_ok = False
                except Exception as exc:
                    log.error(f"  ❌ Endpoint {ep} generated an exception: {exc}", exc_info=True)
                    all_endpoints_ok = False
                    summary["endpoints"][ep] = {
                        "records_fetched": 0,
                        "inserted":        0,
                        "updated":         0,
                        "errors":          1,
                        "status":          "error",
                    }
    finally:
        session.close()

    # ─────────────────────────────────────────────────────────
    # STEP 2:
    # Insert client_sync_config ONLY AFTER ALL endpoint migrations succeed.
    # ─────────────────────────────────────────────────────────
    log.info(
        f"\n  🔄 STEP 2: Insert client_sync_config "
        f"for [{client_name}]: [{user_id}] -> [{user_name}]"
    )

    if not all_endpoints_ok:
        log.error(f"  ❌ Migration failed for [{client_name}]")
        log.error(f"  ❌ client_sync_config will NOT be inserted.")
        summary["status"] = "migration_failed"
    else:
        conn = get_dedicated_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id
                FROM client_sync_config
                WHERE client_name = %s
                  AND user_id = %s
                """,
                (client_name, user_id)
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
                            %s, %s, %s, %s, %s, NOW()
                        )
                    """,
                    (
                        client_name,
                        base_url,
                        user_id,
                        user_name,
                        jwt_token,
                    )
                )
                log.info(
                    f"  ✅ New row inserted into client_sync_config for [{client_name}]"
                )

            conn.commit()
            cursor.close()

            summary["synced_at"] = (
                datetime.now(timezone.utc).isoformat()
            )
            summary["status"] = "ok"

            log.info(f"\n  ✅ ALL endpoint migrations succeeded for [{client_name}]")
            log.info(f"  ✅ client_sync_config handled successfully for [{client_name}]")
            log.info(f"  ✅ Migration complete for [{client_name}]")

        except Exception as e:
            log.error(
                f"  ❌ Failed to insert/check client_sync_config for [{client_name}]: {e}",
                exc_info=True
            )
            conn.rollback()
            summary["status"] = "insert_failed"
            return summary
        finally:
            try:
                conn.rollback()
            except Exception:
                pass
            release_connection(conn)

    elapsed = (
        datetime.now(timezone.utc) - migrate_start
    ).total_seconds()

    log.info(f"\n{'=' * 60}")
    log.info(
        f"✅ MIGRATE USER COMPLETED in {round(elapsed, 2)}s | client={client_name}"
    )
    log.info(f"{'=' * 60}\n")

    summary["elapsed_seconds"] = round(elapsed, 2)
    return summary


# if __name__ == "__main__":
#     logging.basicConfig(
#         level=logging.INFO,
#         format="%(asctime)s | %(levelname)-8s | %(message)s",
#         datefmt="%Y-%m-%d %H:%M:%S",
#     )
#     result = migrate_user(
#         client_name="poc",
#         base_url="",
#         user_id=1,
#         user_name="poc",
#         jwt_token="",
#     )
#     print(result)