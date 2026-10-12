import psycopg2.extras
from .config import log
from .date_utils import normalize_date


# ─────────────────────────────────────────────────────────────
# UPSERT — ContractHierarchy
# Table : public."ContractHierarchy"
# Key   : (user_id, user_name, "HierarchyIDPK")
# Uses COUNT before/after to accurately split insert vs update
# ─────────────────────────────────────────────────────────────
def upsert_contract_hierarchy(cursor, records: list, user_id: int, user_name: str):
    inserted = updated = errors = 0
    try:
        # ── Deduplicate by HierarchyIDPK — keep last occurrence ──
        seen = {}
        for r in records:
            key = r.get("HierarchyIDPK")
            if key is None:
                errors += 1          # no key -> cannot upsert, count as error
                continue
            seen[key] = r
        records = list(seen.values())

        if not records:
            log.info(f"    ContractHierarchy → nothing to upsert | Errors={errors}")
            return 0, 0, errors

        # ── COUNT before upsert ───────────────────────────────
        cursor.execute(
            'SELECT COUNT(*) FROM public."ContractHierarchy" WHERE user_name = %s AND user_id = %s',
            (user_name, user_id)
        )
        before_count = cursor.fetchone()[0]
        log.info(f"    [ContractHierarchy] Records in DB before upsert: {before_count}")

        rows = [
            (
                user_id, user_name,
                r.get("HierarchyIDPK"),          r.get("HierCode"),
                r.get("HierName"),               r.get("IsEnableValue") or False,
                r.get("IsDraft") or False,       r.get("Remarks"),
                r.get("ContractID"),             r.get("LocalityID"),
                r.get("MenuID"),                 r.get("DivisionID"),
                r.get("BuildingID"),             r.get("IsActive") or False,
                r.get("DeleStat") or False,      r.get("CreatedUserID"),
                r.get("ContractCode"),           r.get("ContractName"),
                r.get("LocalityCode"),           r.get("LocalityName"),
                r.get("ImportIcoRef"),           r.get("MenuCode"),
                r.get("MenuDisplayName"),        r.get("MenuIconFont"),
                r.get("MenuOrder"),              r.get("MenuRef"),
            )
            for r in records
        ]

        psycopg2.extras.execute_values(cursor, """
            INSERT INTO public."ContractHierarchy" (
                user_id, user_name,
                "HierarchyIDPK", "HierCode", "HierName", "IsEnableValue",
                "IsDraft", "Remarks", "ContractID", "LocalityID",
                "MenuID", "DivisionID", "BuildingID", "IsActive",
                "DeleStat", "CreatedUserID", "ContractCode", "ContractName",
                "LocalityCode", "LocalityName", "ImportIcoRef", "MenuCode",
                "MenuDisplayName", "MenuIconFont", "MenuOrder", "MenuRef"
            ) VALUES %s
            ON CONFLICT (user_id, user_name, "HierarchyIDPK") DO UPDATE SET
                "HierCode"        = EXCLUDED."HierCode",
                "HierName"        = EXCLUDED."HierName",
                "IsEnableValue"   = EXCLUDED."IsEnableValue",
                "IsDraft"         = EXCLUDED."IsDraft",
                "Remarks"         = EXCLUDED."Remarks",
                "ContractID"      = EXCLUDED."ContractID",
                "LocalityID"      = EXCLUDED."LocalityID",
                "MenuID"          = EXCLUDED."MenuID",
                "DivisionID"      = EXCLUDED."DivisionID",
                "BuildingID"      = EXCLUDED."BuildingID",
                "IsActive"        = EXCLUDED."IsActive",
                "DeleStat"        = EXCLUDED."DeleStat",
                "CreatedUserID"   = EXCLUDED."CreatedUserID",
                "ContractCode"    = EXCLUDED."ContractCode",
                "ContractName"    = EXCLUDED."ContractName",
                "LocalityCode"    = EXCLUDED."LocalityCode",
                "LocalityName"    = EXCLUDED."LocalityName",
                "ImportIcoRef"    = EXCLUDED."ImportIcoRef",
                "MenuCode"        = EXCLUDED."MenuCode",
                "MenuDisplayName" = EXCLUDED."MenuDisplayName",
                "MenuIconFont"    = EXCLUDED."MenuIconFont",
                "MenuOrder"       = EXCLUDED."MenuOrder",
                "MenuRef"         = EXCLUDED."MenuRef",
                updated_at = NOW()
        """, rows, page_size=1000)

        # ── COUNT after upsert ────────────────────────────────
        cursor.execute(
            'SELECT COUNT(*) FROM public."ContractHierarchy" WHERE user_name = %s AND user_id = %s',
            (user_name, user_id)
        )
        after_count = cursor.fetchone()[0]
        log.info(f"    [ContractHierarchy] Records in DB after upsert: {after_count}")

        # ── Accurate split ────────────────────────────────────
        inserted = after_count - before_count
        updated  = len(records) - inserted

    except Exception as e:
        log.error(f"    ⚠️  ContractHierarchy batch upsert failed: {e}")
        errors += len(records)

    log.info(
        f"    ContractHierarchy → Sent={len(records)} | "
        f"Inserted={inserted} (new rows) | "
        f"Updated={updated} (existing rows) | "
        f"Errors={errors}"
    )
    return inserted, updated, errors