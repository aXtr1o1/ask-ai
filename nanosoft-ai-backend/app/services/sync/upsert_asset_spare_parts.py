import psycopg2.extras
from .config import log
from .date_utils import normalize_date


# ─────────────────────────────────────────────────────────────
# UPSERT — AssetSpareParts
# Table : public."AssetSpareParts"
# Key   : (user_id, user_name, "AssSparePartsIDPK")
# Uses COUNT before/after to accurately split insert vs update
# ─────────────────────────────────────────────────────────────
def upsert_asset_spare_parts(cursor, records: list, user_id: int, user_name: str):
    inserted = updated = errors = 0
    try:
        # ── Deduplicate by AssSparePartsIDPK — keep last occurrence ──
        seen = {}
        for r in records:
            key = r.get("AssSparePartsIDPK")
            if key is None:
                errors += 1          # no key -> cannot upsert, count as error
                continue
            seen[key] = r
        records = list(seen.values())

        if not records:
            log.info(f"    AssetSpareParts → nothing to upsert | Errors={errors}")
            return 0, 0, errors

        # ── COUNT before upsert ───────────────────────────────
        cursor.execute(
            'SELECT COUNT(*) FROM public."AssetSpareParts" WHERE user_name = %s AND user_id = %s',
            (user_name, user_id)
        )
        before_count = cursor.fetchone()[0]
        log.info(f"    [AssetSpareParts] Records in DB before upsert: {before_count}")

        rows = [
            (
                user_id, user_name,
                r.get("AssSparePartsIDPK"),      r.get("AssSparePartsCode"),
                r.get("AssMaterialCode"),        r.get("AssMaterialName"),
                r.get("AssQty") or 0,            r.get("AssSplitQty") or 0,
                r.get("IsDefault") or False,     r.get("IsDraft") or False,
                r.get("Remarks"),                r.get("AssetID"),
                r.get("AssSparePartsGroupID"),   r.get("MaterialID"),
                r.get("IsActive") or False,      r.get("DeleStat") or False,
                r.get("CreatedUserID"),          r.get("EquipmentName"),
                r.get("EquipmentRefNo"),         r.get("AssetBarcode"),
                r.get("AssetTagNo"),             r.get("AssSparePartsGroupCode"),
                r.get("SparePartGroupName"),     r.get("UOMName"),
            )
            for r in records
        ]

        psycopg2.extras.execute_values(cursor, """
            INSERT INTO public."AssetSpareParts" (
                user_id, user_name,
                "AssSparePartsIDPK", "AssSparePartsCode", "AssMaterialCode", "AssMaterialName",
                "AssQty", "AssSplitQty", "IsDefault", "IsDraft",
                "Remarks", "AssetID", "AssSparePartsGroupID", "MaterialID",
                "IsActive", "DeleStat", "CreatedUserID", "EquipmentName",
                "EquipmentRefNo", "AssetBarcode", "AssetTagNo", "AssSparePartsGroupCode",
                "SparePartGroupName", "UOMName"
            ) VALUES %s
            ON CONFLICT (user_id, user_name, "AssSparePartsIDPK") DO UPDATE SET
                "AssSparePartsCode"      = EXCLUDED."AssSparePartsCode",
                "AssMaterialCode"        = EXCLUDED."AssMaterialCode",
                "AssMaterialName"        = EXCLUDED."AssMaterialName",
                "AssQty"                 = EXCLUDED."AssQty",
                "AssSplitQty"            = EXCLUDED."AssSplitQty",
                "IsDefault"              = EXCLUDED."IsDefault",
                "IsDraft"                = EXCLUDED."IsDraft",
                "Remarks"                = EXCLUDED."Remarks",
                "AssetID"                = EXCLUDED."AssetID",
                "AssSparePartsGroupID"   = EXCLUDED."AssSparePartsGroupID",
                "MaterialID"             = EXCLUDED."MaterialID",
                "IsActive"               = EXCLUDED."IsActive",
                "DeleStat"               = EXCLUDED."DeleStat",
                "CreatedUserID"          = EXCLUDED."CreatedUserID",
                "EquipmentName"          = EXCLUDED."EquipmentName",
                "EquipmentRefNo"         = EXCLUDED."EquipmentRefNo",
                "AssetBarcode"           = EXCLUDED."AssetBarcode",
                "AssetTagNo"             = EXCLUDED."AssetTagNo",
                "AssSparePartsGroupCode" = EXCLUDED."AssSparePartsGroupCode",
                "SparePartGroupName"     = EXCLUDED."SparePartGroupName",
                "UOMName"                = EXCLUDED."UOMName",
                updated_at = NOW()
        """, rows, page_size=1000)

        # ── COUNT after upsert ────────────────────────────────
        cursor.execute(
            'SELECT COUNT(*) FROM public."AssetSpareParts" WHERE user_name = %s AND user_id = %s',
            (user_name, user_id)
        )
        after_count = cursor.fetchone()[0]
        log.info(f"    [AssetSpareParts] Records in DB after upsert: {after_count}")

        # ── Accurate split ────────────────────────────────────
        inserted = after_count - before_count
        updated  = len(records) - inserted

    except Exception as e:
        log.error(f"    ⚠️  AssetSpareParts batch upsert failed: {e}")
        errors += len(records)

    log.info(
        f"    AssetSpareParts → Sent={len(records)} | "
        f"Inserted={inserted} (new rows) | "
        f"Updated={updated} (existing rows) | "
        f"Errors={errors}"
    )
    return inserted, updated, errors