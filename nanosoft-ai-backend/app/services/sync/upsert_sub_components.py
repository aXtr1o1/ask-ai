import psycopg2.extras
from .config import log
from .date_utils import normalize_date


# ─────────────────────────────────────────────────────────────
# UPSERT — SubComponent
# Table : public."SubComponent"
# Key   : (user_id, user_name, "SubComponentIDPK")
# Uses COUNT before/after to accurately split insert vs update
# ─────────────────────────────────────────────────────────────
def upsert_sub_components(cursor, records: list, user_id: int, user_name: str):
    inserted = updated = errors = 0
    try:
        # ── Deduplicate by SubComponentIDPK — keep last occurrence ──
        seen = {}
        for r in records:
            key = r.get("SubComponentIDPK")
            if key is None:
                errors += 1          # no key -> cannot upsert, count as error
                continue
            seen[key] = r
        records = list(seen.values())

        if not records:
            log.info(f"    SubComponent → nothing to upsert | Errors={errors}")
            return 0, 0, errors

        # ── COUNT before upsert ───────────────────────────────
        cursor.execute(
            'SELECT COUNT(*) FROM public."SubComponent" WHERE user_name = %s AND user_id = %s',
            (user_name, user_id)
        )
        before_count = cursor.fetchone()[0]
        log.info(f"    [SubComponent] Records in DB before upsert: {before_count}")

        rows = [
            (
                user_id, user_name,
                r.get("SubComponentIDPK"),
                r.get("SubComponentCode"),
                r.get("SubTagNo"),
                r.get("SubComponentName"),
                r.get("SubAssetBarCode"),
                r.get("SerialNo"),
                r.get("TechSpechName"),
                r.get("IsEnablePPM") or False,
                r.get("IsEnableBDM") or False,
                r.get("IsEnableBMS") or False,
                r.get("IsEnableDSM") or False,
                r.get("IsHouseKeeping") or False,
                r.get("BarcodeStat") or False,
                r.get("AssetSubSerialNo") or 0,
                normalize_date(r.get("InstalledDate")),
                normalize_date(r.get("SubComponentPurchaseDate")),
                r.get("LifeInYear") or 0,
                r.get("IsScraped") or False,
                normalize_date(r.get("ScrapDate")),
                r.get("ScrapValue"),
                r.get("Longitude"),
                r.get("Latitude"),
                r.get("IsSnagged") or False,
                r.get("SnaggedRemarks"),
                r.get("GRNNo") or 0,
                r.get("OrderKey") or 0,
                r.get("IsDraft") or False,
                r.get("BMSKey") or 0,
                r.get("Remarks"),
                r.get("AssetID"),
                r.get("LocalityID"),
                r.get("DisciplineID"),
                r.get("DivisionID"),
                r.get("BuildingID"),
                r.get("SpotID"),
                r.get("FloorID"),
                r.get("ServiceAreaID"),
                r.get("MakeID"),
                r.get("ModelID"),
                r.get("TradeGroupID"),
                r.get("IsActive") or False,
                r.get("DeleStat") or False,
                r.get("CreatedUserID"),
                r.get("EquipmentName"),
                r.get("EquipmentRefNo"),
                r.get("AssetBarcode"),
                r.get("AssetTagNo"),
                r.get("LocalityCode"),
                r.get("LocalityName"),
                r.get("DisciplineCode"),
                r.get("DisciplineName"),
                r.get("DivisionCode"),
                r.get("DivisionName"),
                r.get("BuildingCode"),
                r.get("BuildingName"),
                r.get("SpotCode"),
                r.get("SpotName"),
                r.get("FloorCode"),
                r.get("FloorName"),
                r.get("ServiceAreaCode"),
                r.get("ServiceAreaName"),
                r.get("MakeCode"),
                r.get("MakeName"),
                r.get("ModelCode"),
                r.get("ModelName"),
                r.get("TradeGroupCode"),
                r.get("TradeGroupName"),
            )
            for r in records
        ]

        psycopg2.extras.execute_values(cursor, """
            INSERT INTO public."SubComponent" (
                user_id, user_name,
                "SubComponentIDPK", "SubComponentCode", "SubTagNo", "SubComponentName",
                "SubAssetBarCode", "SerialNo", "TechSpechName", "IsEnablePPM",
                "IsEnableBDM", "IsEnableBMS", "IsEnableDSM", "IsHouseKeeping",
                "BarcodeStat", "AssetSubSerialNo", "InstalledDate", "SubComponentPurchaseDate",
                "LifeInYear", "IsScraped", "ScrapDate", "ScrapValue",
                "Longitude", "Latitude", "IsSnagged", "SnaggedRemarks",
                "GRNNo", "OrderKey", "IsDraft", "BMSKey",
                "Remarks", "AssetID", "LocalityID", "DisciplineID",
                "DivisionID", "BuildingID", "SpotID", "FloorID",
                "ServiceAreaID", "MakeID", "ModelID", "TradeGroupID",
                "IsActive", "DeleStat", "CreatedUserID", "EquipmentName",
                "EquipmentRefNo", "AssetBarcode", "AssetTagNo", "LocalityCode",
                "LocalityName", "DisciplineCode", "DisciplineName", "DivisionCode",
                "DivisionName", "BuildingCode", "BuildingName", "SpotCode",
                "SpotName", "FloorCode", "FloorName", "ServiceAreaCode",
                "ServiceAreaName", "MakeCode", "MakeName", "ModelCode",
                "ModelName", "TradeGroupCode", "TradeGroupName"
            ) VALUES %s
            ON CONFLICT (user_id, user_name, "SubComponentIDPK") DO UPDATE SET
                "SubComponentCode"         = EXCLUDED."SubComponentCode",
                "SubTagNo"                 = EXCLUDED."SubTagNo",
                "SubComponentName"         = EXCLUDED."SubComponentName",
                "SubAssetBarCode"          = EXCLUDED."SubAssetBarCode",
                "SerialNo"                 = EXCLUDED."SerialNo",
                "TechSpechName"            = EXCLUDED."TechSpechName",
                "IsEnablePPM"              = EXCLUDED."IsEnablePPM",
                "IsEnableBDM"              = EXCLUDED."IsEnableBDM",
                "IsEnableBMS"              = EXCLUDED."IsEnableBMS",
                "IsEnableDSM"              = EXCLUDED."IsEnableDSM",
                "IsHouseKeeping"           = EXCLUDED."IsHouseKeeping",
                "BarcodeStat"              = EXCLUDED."BarcodeStat",
                "AssetSubSerialNo"         = EXCLUDED."AssetSubSerialNo",
                "InstalledDate"            = EXCLUDED."InstalledDate",
                "SubComponentPurchaseDate" = EXCLUDED."SubComponentPurchaseDate",
                "LifeInYear"               = EXCLUDED."LifeInYear",
                "IsScraped"                = EXCLUDED."IsScraped",
                "ScrapDate"                = EXCLUDED."ScrapDate",
                "ScrapValue"               = EXCLUDED."ScrapValue",
                "Longitude"                = EXCLUDED."Longitude",
                "Latitude"                 = EXCLUDED."Latitude",
                "IsSnagged"                = EXCLUDED."IsSnagged",
                "SnaggedRemarks"           = EXCLUDED."SnaggedRemarks",
                "GRNNo"                    = EXCLUDED."GRNNo",
                "OrderKey"                 = EXCLUDED."OrderKey",
                "IsDraft"                  = EXCLUDED."IsDraft",
                "BMSKey"                   = EXCLUDED."BMSKey",
                "Remarks"                  = EXCLUDED."Remarks",
                "AssetID"                  = EXCLUDED."AssetID",
                "LocalityID"               = EXCLUDED."LocalityID",
                "DisciplineID"             = EXCLUDED."DisciplineID",
                "DivisionID"               = EXCLUDED."DivisionID",
                "BuildingID"               = EXCLUDED."BuildingID",
                "SpotID"                   = EXCLUDED."SpotID",
                "FloorID"                  = EXCLUDED."FloorID",
                "ServiceAreaID"            = EXCLUDED."ServiceAreaID",
                "MakeID"                   = EXCLUDED."MakeID",
                "ModelID"                  = EXCLUDED."ModelID",
                "TradeGroupID"             = EXCLUDED."TradeGroupID",
                "IsActive"                 = EXCLUDED."IsActive",
                "DeleStat"                 = EXCLUDED."DeleStat",
                "CreatedUserID"            = EXCLUDED."CreatedUserID",
                "EquipmentName"            = EXCLUDED."EquipmentName",
                "EquipmentRefNo"           = EXCLUDED."EquipmentRefNo",
                "AssetBarcode"             = EXCLUDED."AssetBarcode",
                "AssetTagNo"               = EXCLUDED."AssetTagNo",
                "LocalityCode"             = EXCLUDED."LocalityCode",
                "LocalityName"             = EXCLUDED."LocalityName",
                "DisciplineCode"           = EXCLUDED."DisciplineCode",
                "DisciplineName"           = EXCLUDED."DisciplineName",
                "DivisionCode"             = EXCLUDED."DivisionCode",
                "DivisionName"             = EXCLUDED."DivisionName",
                "BuildingCode"             = EXCLUDED."BuildingCode",
                "BuildingName"             = EXCLUDED."BuildingName",
                "SpotCode"                 = EXCLUDED."SpotCode",
                "SpotName"                 = EXCLUDED."SpotName",
                "FloorCode"                = EXCLUDED."FloorCode",
                "FloorName"                = EXCLUDED."FloorName",
                "ServiceAreaCode"          = EXCLUDED."ServiceAreaCode",
                "ServiceAreaName"          = EXCLUDED."ServiceAreaName",
                "MakeCode"                 = EXCLUDED."MakeCode",
                "MakeName"                 = EXCLUDED."MakeName",
                "ModelCode"                = EXCLUDED."ModelCode",
                "ModelName"                = EXCLUDED."ModelName",
                "TradeGroupCode"           = EXCLUDED."TradeGroupCode",
                "TradeGroupName"           = EXCLUDED."TradeGroupName",
                updated_at = NOW()
        """, rows, page_size=1000)

        # ── COUNT after upsert ────────────────────────────────
        cursor.execute(
            'SELECT COUNT(*) FROM public."SubComponent" WHERE user_name = %s AND user_id = %s',
            (user_name, user_id)
        )
        after_count = cursor.fetchone()[0]
        log.info(f"    [SubComponent] Records in DB after upsert: {after_count}")

        # ── Accurate split ────────────────────────────────────
        inserted = after_count - before_count
        updated  = len(records) - inserted

    except Exception as e:
        log.error(f"    ⚠️  SubComponent batch upsert failed: {e}")
        errors += len(records)

    log.info(
        f"    SubComponent → Sent={len(records)} | "
        f"Inserted={inserted} (new rows) | "
        f"Updated={updated} (existing rows) | "
        f"Errors={errors}"
    )
    return inserted, updated, errors