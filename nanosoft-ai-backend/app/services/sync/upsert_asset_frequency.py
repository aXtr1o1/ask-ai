import psycopg2.extras
from .config import log
from .date_utils import normalize_date


# ─────────────────────────────────────────────────────────────
# UPSERT — AssetFrequency
# Table : public."AssetFrequency"
# Key   : (user_id, user_name, "AssetFreqIDPK")
# Uses COUNT before/after to accurately split insert vs update
# ─────────────────────────────────────────────────────────────
def upsert_asset_frequency(cursor, records: list, user_id: int, user_name: str):
    inserted = updated = errors = 0
    try:
        # ── Deduplicate by AssetFreqIDPK — keep last occurrence ──
        seen = {}
        for r in records:
            key = r.get("AssetFreqIDPK")
            if key is None:
                errors += 1          # no key -> cannot upsert, count as error
                continue
            seen[key] = r
        records = list(seen.values())

        if not records:
            log.info(f"    AssetFrequency → nothing to upsert | Errors={errors}")
            return 0, 0, errors

        # ── COUNT before upsert ───────────────────────────────
        cursor.execute(
            'SELECT COUNT(*) FROM public."AssetFrequency" WHERE user_name = %s AND user_id = %s',
            (user_name, user_id)
        )
        before_count = cursor.fetchone()[0]
        log.info(f"    [AssetFrequency] Records in DB before upsert: {before_count}")

        rows = [
            (
                user_id, user_name,
                r.get("AssetFreqIDPK"),
                r.get("AssetFreqCode"),
                r.get("AssetFreqNarration"),
                r.get("IsDraft") or False,
                r.get("Remarks"),
                r.get("AssetID"),
                int(r["FMFrequencyID"]) if r.get("FMFrequencyID") not in (None, "") else None,
                r.get("IsActive") or False,
                r.get("DeleStat") or False,
                r.get("CreatedUserID"),
                r.get("EquipmentName"),
                r.get("EquipmentRefNo"),
                r.get("AssetBarcode"),
                r.get("AssetTagNo"),
                r.get("FMFrequencyCode"),
                r.get("FMFrequencyName"),
            )
            for r in records
        ]

        psycopg2.extras.execute_values(cursor, """
            INSERT INTO public."AssetFrequency" (
                user_id, user_name,
                "AssetFreqIDPK", "AssetFreqCode", "AssetFreqNarration", "IsDraft",
                "Remarks", "AssetID", "FMFrequencyID", "IsActive",
                "DeleStat", "CreatedUserID", "EquipmentName", "EquipmentRefNo",
                "AssetBarcode", "AssetTagNo", "FMFrequencyCode", "FMFrequencyName"
            ) VALUES %s
            ON CONFLICT (user_id, user_name, "AssetFreqIDPK") DO UPDATE SET
                "AssetFreqCode"      = EXCLUDED."AssetFreqCode",
                "AssetFreqNarration" = EXCLUDED."AssetFreqNarration",
                "IsDraft"            = EXCLUDED."IsDraft",
                "Remarks"            = EXCLUDED."Remarks",
                "AssetID"            = EXCLUDED."AssetID",
                "FMFrequencyID"      = EXCLUDED."FMFrequencyID",
                "IsActive"           = EXCLUDED."IsActive",
                "DeleStat"           = EXCLUDED."DeleStat",
                "CreatedUserID"      = EXCLUDED."CreatedUserID",
                "EquipmentName"      = EXCLUDED."EquipmentName",
                "EquipmentRefNo"     = EXCLUDED."EquipmentRefNo",
                "AssetBarcode"       = EXCLUDED."AssetBarcode",
                "AssetTagNo"         = EXCLUDED."AssetTagNo",
                "FMFrequencyCode"    = EXCLUDED."FMFrequencyCode",
                "FMFrequencyName"    = EXCLUDED."FMFrequencyName",
                updated_at = NOW()
        """, rows, page_size=1000)

        # ── COUNT after upsert ────────────────────────────────
        cursor.execute(
            'SELECT COUNT(*) FROM public."AssetFrequency" WHERE user_name = %s AND user_id = %s',
            (user_name, user_id)
        )
        after_count = cursor.fetchone()[0]
        log.info(f"    [AssetFrequency] Records in DB after upsert: {after_count}")

        # ── Accurate split ────────────────────────────────────
        inserted = after_count - before_count
        updated  = len(records) - inserted

    except Exception as e:
        log.error(f"    ⚠️  AssetFrequency batch upsert failed: {e}")
        errors += len(records)

    log.info(
        f"    AssetFrequency → Sent={len(records)} | "
        f"Inserted={inserted} (new rows) | "
        f"Updated={updated} (existing rows) | "
        f"Errors={errors}"
    )
    return inserted, updated, errors