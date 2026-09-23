import psycopg2.extras
import re
from .config import log


def parse_date(d):
    if not d: return None
    d = str(d).strip()
    m = re.match(r'(\d{2})-(\d{2})-(\d{4})(.*)', d)
    if m:
        return f"{m.group(3)}-{m.group(2)}-{m.group(1)}{m.group(4)}"
    return d


# ─────────────────────────────────────────────────────────────
# UPSERT — Floor
# Uses COUNT before/after to accurately split insert vs update
# ─────────────────────────────────────────────────────────────
def upsert_floor(cursor, records: list, user_id: int, user_name: str):
    inserted = updated = errors = 0
    try:
        # ── Deduplicate by FloorIDPK — keep last occurrence ──
        seen = {}
        for r in records:
            key = r.get("FloorIDPK")
            if key is not None:
                seen[key] = r
        records = list(seen.values())

        # ── COUNT before upsert ───────────────────────────────
        cursor.execute(
            'SELECT COUNT(*) FROM public.floor WHERE user_name = %s AND user_id = %s',
            (user_name, user_id)
        )
        before_count = cursor.fetchone()[0]
        log.info(f"    [Floor] Records in DB before upsert: {before_count}")

        def _s(v):
            return str(v) if v is not None else None

        rows = [
            (
                user_id, user_name,
                r.get("FloorIDPK"),
                r.get("FloorCode"),             r.get("FloorName"),
                r.get("IsNonContract"),         _s(r.get("FloorArea")),
                r.get("FloorLatitude"),         r.get("FloorLongitude"),
                r.get("IsDefault"),             r.get("IsDraft", False),
                r.get("Remarks"),               _s(r.get("LocalityID")),
                _s(r.get("BuildingID")),        r.get("IsActive", True),
                r.get("DeleStat", False),       _s(r.get("CreatedUserID")),
                parse_date(r.get("CreatedTtm")),parse_date(r.get("UpdatedTtm")),
                r.get("LocalityCode"),          r.get("LocalityName"),
                r.get("BuildingCode"),          r.get("BuildingName"),
            )
            for r in records
        ]

        psycopg2.extras.execute_values(cursor, """
            INSERT INTO public.floor (
                user_id, user_name,
                "FloorIDPK", "FloorCode", "FloorName",
                "IsNonContract", "FloorArea", "FloorLatitude", "FloorLongitude",
                "IsDefault", "IsDraft", "Remarks",
                "LocalityID", "BuildingID",
                "IsActive", "DeleStat", "CreatedUserID",
                "CreatedTtm", "UpdatedTtm",
                "LocalityCode", "LocalityName",
                "BuildingCode", "BuildingName"
            ) VALUES %s
            ON CONFLICT (user_id, user_name, "FloorIDPK") DO UPDATE SET
                user_id         = EXCLUDED.user_id,
                user_name       = EXCLUDED.user_name,
                "FloorCode"     = EXCLUDED."FloorCode",
                "FloorName"     = EXCLUDED."FloorName",
                "IsNonContract" = EXCLUDED."IsNonContract",
                "FloorArea"     = EXCLUDED."FloorArea",
                "FloorLatitude" = EXCLUDED."FloorLatitude",
                "FloorLongitude"= EXCLUDED."FloorLongitude",
                "IsDefault"     = EXCLUDED."IsDefault",
                "IsDraft"       = EXCLUDED."IsDraft",
                "Remarks"       = EXCLUDED."Remarks",
                "LocalityID"    = EXCLUDED."LocalityID",
                "BuildingID"    = EXCLUDED."BuildingID",
                "IsActive"      = EXCLUDED."IsActive",
                "DeleStat"      = EXCLUDED."DeleStat",
                "CreatedUserID" = EXCLUDED."CreatedUserID",
                "CreatedTtm"    = EXCLUDED."CreatedTtm",
                "UpdatedTtm"    = EXCLUDED."UpdatedTtm",
                "LocalityCode"  = EXCLUDED."LocalityCode",
                "LocalityName"  = EXCLUDED."LocalityName",
                "BuildingCode"  = EXCLUDED."BuildingCode",
                "BuildingName"  = EXCLUDED."BuildingName",
                updated_at      = NOW()
        """, rows, page_size=1000)

        # ── COUNT after upsert ────────────────────────────────
        cursor.execute(
            'SELECT COUNT(*) FROM public.floor WHERE user_name = %s AND user_id = %s',
            (user_name, user_id)
        )
        after_count = cursor.fetchone()[0]
        log.info(f"    [Floor] Records in DB after upsert: {after_count}")

        # ── Accurate split ────────────────────────────────────
        inserted = after_count - before_count
        updated  = len(records) - inserted

    except Exception as e:
        log.error(f"    ⚠️  Floor batch upsert failed: {e}")
        errors = len(records)

    log.info(
        f"    Floor → Sent={len(records)} | "
        f"Inserted={inserted} (new rows) | "
        f"Updated={updated} (existing rows) | "
        f"Errors={errors}"
    )
    return inserted, updated, errors