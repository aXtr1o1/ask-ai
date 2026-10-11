import psycopg2.extras
from .config import log
from .date_utils import normalize_date


# ─────────────────────────────────────────────────────────────
# UPSERT — AssetWarranty
# Table : public."AssetWarranty"
# Key   : (user_id, user_name, "AssetWarrantyIDPK")
# Uses COUNT before/after to accurately split insert vs update
# ─────────────────────────────────────────────────────────────
def upsert_asset_warranty(cursor, records: list, user_id: int, user_name: str):
    inserted = updated = errors = 0
    try:
        # ── Deduplicate by AssetWarrantyIDPK — keep last occurrence ──
        seen = {}
        for r in records:
            key = r.get("AssetWarrantyIDPK")
            if key is None:
                errors += 1          # no key -> cannot upsert, count as error
                continue
            seen[key] = r
        records = list(seen.values())

        if not records:
            log.info(f"    AssetWarranty → nothing to upsert | Errors={errors}")
            return 0, 0, errors

        # ── COUNT before upsert ───────────────────────────────
        cursor.execute(
            'SELECT COUNT(*) FROM public."AssetWarranty" WHERE user_name = %s AND user_id = %s',
            (user_name, user_id)
        )
        before_count = cursor.fetchone()[0]
        log.info(f"    [AssetWarranty] Records in DB before upsert: {before_count}")

        rows = [
            (
                user_id, user_name,
                r.get("AssetWarrantyIDPK"),            r.get("AssetWarrantyCode"),
                normalize_date(r.get("PurchaseDate")), normalize_date(r.get("ExpiryDate")),
                r.get("NoOfYrsWarr") or 0,             r.get("RemainingPeriod") or 0,
                r.get("WarrantyNotes"),                r.get("IsWarrantyStatus") or False,
                r.get("IsWarrantyP1") or False,        r.get("IsDefault") or False,
                r.get("IsDraft") or False,             r.get("Remarks"),
                r.get("AssetID"),                      r.get("SubComponentID"),
                r.get("IsActive") or False,            r.get("DeleStat") or False,
                r.get("CreatedUserID"),                r.get("EquipmentName"),
                r.get("EquipmentRefNo"),               r.get("AssetBarcode"),
                r.get("AssetTagNo"),                   r.get("SubComponentName"),
            )
            for r in records
        ]

        psycopg2.extras.execute_values(cursor, """
            INSERT INTO public."AssetWarranty" (
                user_id, user_name,
                "AssetWarrantyIDPK", "AssetWarrantyCode", "PurchaseDate", "ExpiryDate",
                "NoOfYrsWarr", "RemainingPeriod", "WarrantyNotes", "IsWarrantyStatus",
                "IsWarrantyP1", "IsDefault", "IsDraft", "Remarks",
                "AssetID", "SubComponentID", "IsActive", "DeleStat",
                "CreatedUserID", "EquipmentName", "EquipmentRefNo", "AssetBarcode",
                "AssetTagNo", "SubComponentName"
            ) VALUES %s
            ON CONFLICT (user_id, user_name, "AssetWarrantyIDPK") DO UPDATE SET
                "AssetWarrantyCode" = EXCLUDED."AssetWarrantyCode",
                "PurchaseDate"      = EXCLUDED."PurchaseDate",
                "ExpiryDate"        = EXCLUDED."ExpiryDate",
                "NoOfYrsWarr"       = EXCLUDED."NoOfYrsWarr",
                "RemainingPeriod"   = EXCLUDED."RemainingPeriod",
                "WarrantyNotes"     = EXCLUDED."WarrantyNotes",
                "IsWarrantyStatus"  = EXCLUDED."IsWarrantyStatus",
                "IsWarrantyP1"      = EXCLUDED."IsWarrantyP1",
                "IsDefault"         = EXCLUDED."IsDefault",
                "IsDraft"           = EXCLUDED."IsDraft",
                "Remarks"           = EXCLUDED."Remarks",
                "AssetID"           = EXCLUDED."AssetID",
                "SubComponentID"    = EXCLUDED."SubComponentID",
                "IsActive"          = EXCLUDED."IsActive",
                "DeleStat"          = EXCLUDED."DeleStat",
                "CreatedUserID"     = EXCLUDED."CreatedUserID",
                "EquipmentName"     = EXCLUDED."EquipmentName",
                "EquipmentRefNo"    = EXCLUDED."EquipmentRefNo",
                "AssetBarcode"      = EXCLUDED."AssetBarcode",
                "AssetTagNo"        = EXCLUDED."AssetTagNo",
                "SubComponentName"  = EXCLUDED."SubComponentName",
                updated_at = NOW()
        """, rows, page_size=1000)

        # ── COUNT after upsert ────────────────────────────────
        cursor.execute(
            'SELECT COUNT(*) FROM public."AssetWarranty" WHERE user_name = %s AND user_id = %s',
            (user_name, user_id)
        )
        after_count = cursor.fetchone()[0]
        log.info(f"    [AssetWarranty] Records in DB after upsert: {after_count}")

        # ── Accurate split ────────────────────────────────────
        inserted = after_count - before_count
        updated  = len(records) - inserted

    except Exception as e:
        log.error(f"    ⚠️  AssetWarranty batch upsert failed: {e}")
        errors += len(records)

    log.info(
        f"    AssetWarranty → Sent={len(records)} | "
        f"Inserted={inserted} (new rows) | "
        f"Updated={updated} (existing rows) | "
        f"Errors={errors}"
    )
    return inserted, updated, errors