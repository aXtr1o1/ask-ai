import psycopg2.extras
from .config import log
from .date_utils import normalize_date


# ─────────────────────────────────────────────────────────────
# UPSERT — ScheduleBased (SB)
# Uses COUNT before/after to accurately split insert vs update
# Unique key: (user_name, SBCreWorkOrder)
# ─────────────────────────────────────────────────────────────
def upsert_sb(cursor, records: list, user_id: int, user_name: str):
    inserted = updated = errors = 0
    try:
        # ── Deduplicate by SBCreWorkOrder — keep last occurrence
        seen = {}
        for r in records:
            key = r.get("SBCreWorkOrder") or ""
            seen[key] = r
        records = list(seen.values())

        # ── COUNT before upsert ───────────────────────────────
        cursor.execute(
            'SELECT COUNT(*) FROM public."ScheduleBased" WHERE user_name = %s AND user_id = %s',
            (user_name, user_id)
        )
        before_count = cursor.fetchone()[0]
        log.info(f"    [SB] Records in DB before upsert: {before_count}")

        rows = [
            (
                user_id, user_name,

                # Core Work Order Fields
                r.get("SBCreMRNo"),
                r.get("SBCreWorkOrder") or "",
                normalize_date(r.get("SBCreWoDateTime")),
                normalize_date(r.get("SBCreGeneratedTtm")),
                normalize_date(r.get("SBCreActualDate")),
                normalize_date(r.get("SBCreWoCompletedDate")),
                r.get("SBCreParentCreationKey"),
                r.get("SBCreSLAHours"),
                r.get("SBCreMaintenanceHours"),

                # Flags
                r.get("IsSBCreWithDraw") or False,
                r.get("IsSbCreReschedule") or False,
                r.get("IsSBCreRework") or False,
                r.get("IsSBCreTechManual"),
                r.get("IsSBCreSupManual"),
                r.get("IsSBCreMaterial"),
                r.get("IsDraft") or False,
                r.get("IsActive") if r.get("IsActive") is not None else True,
                r.get("DeleStat") or False,

                # Remarks
                r.get("SBCreWithDrawRemarks"),
                r.get("SBCreRescheduleRemarks"),
                r.get("SBCreReworkRemarks"),

                # Technician
                r.get("SBTechName"),
                r.get("PMTechRemarks"),
                r.get("PMSBLastSBRemarks"),
                normalize_date(r.get("PMSBLastSBDateTime")),
                r.get("PMSBStaffAssignBy"),
                normalize_date(r.get("SBTechStartDateTime")),
                normalize_date(r.get("SBTechEndDateTime")),

                # Location
                r.get("SBCrePPMLattitude"),
                r.get("SBCrePPMLongitude"),
                r.get("LocalityCode"),
                r.get("LocalityName"),
                r.get("BuildingName"),
                r.get("FloorName"),
                r.get("SpotName"),

                # Contract & Division
                r.get("ContractCode"),
                r.get("ContractName"),
                r.get("DivisionCode"),
                r.get("DivisionName"),
                r.get("DisciplineCode"),
                r.get("DisciplineName"),

                # Stage & Frequency
                r.get("PPMStageName"),
                r.get("StageSeqNo"),
                r.get("FrequencyCode"),
                r.get("FrequencyName"),

                # Service
                r.get("ServiceTypCode"),
                r.get("ServiceTypeName"),

                # Ledger
                r.get("SBCreChargeLedgerKey"),
                r.get("SBCreCostLedgerKey"),

                # Misc
                r.get("Remarks"),
                r.get("FilePath"),
                r.get("CreatedUserID"),
                r.get("CreatedTtm"),
                r.get("UpdatedTtm"),
            )
            for r in records
        ]

        psycopg2.extras.execute_values(cursor, """
            INSERT INTO public."ScheduleBased" (
                user_id, user_name,
                "SBCreMRNo", "SBCreWorkOrder", "SBCreWoDateTime",
                "SBCreGeneratedTtm", "SBCreActualDate", "SBCreWoCompletedDate",
                "SBCreParentCreationKey", "SBCreSLAHours", "SBCreMaintenanceHours",
                "IsSBCreWithDraw", "IsSbCreReschedule", "IsSBCreRework",
                "IsSBCreTechManual", "IsSBCreSupManual", "IsSBCreMaterial",
                "IsDraft", "IsActive", "DeleStat",
                "SBCreWithDrawRemarks", "SBCreRescheduleRemarks", "SBCreReworkRemarks",
                "SBTechName", "PMTechRemarks", "PMSBLastSBRemarks",
                "PMSBLastSBDateTime", "PMSBStaffAssignBy",
                "SBTechStartDateTime", "SBTechEndDateTime",
                "SBCrePPMLattitude", "SBCrePPMLongitude",
                "LocalityCode", "LocalityName",
                "BuildingName", "FloorName", "SpotName",
                "ContractCode", "ContractName",
                "DivisionCode", "DivisionName",
                "DisciplineCode", "DisciplineName",
                "PPMStageName", "StageSeqNo",
                "FrequencyCode", "FrequencyName",
                "ServiceTypCode", "ServiceTypeName",
                "SBCreChargeLedgerKey", "SBCreCostLedgerKey",
                "Remarks", "FilePath",
                "CreatedUserID", "CreatedTtm", "UpdatedTtm"
            ) VALUES %s
            ON CONFLICT (user_id, user_name, "SBCreWorkOrder") DO UPDATE SET
                "SBCreMRNo"            = EXCLUDED."SBCreMRNo",
                "SBCreWoDateTime"      = EXCLUDED."SBCreWoDateTime",
                "SBCreGeneratedTtm"    = EXCLUDED."SBCreGeneratedTtm",
                "SBCreActualDate"      = EXCLUDED."SBCreActualDate",
                "SBCreWoCompletedDate" = EXCLUDED."SBCreWoCompletedDate",
                "SBCreParentCreationKey" = EXCLUDED."SBCreParentCreationKey",
                "SBCreSLAHours"        = EXCLUDED."SBCreSLAHours",
                "SBCreMaintenanceHours" = EXCLUDED."SBCreMaintenanceHours",
                "IsSBCreWithDraw"      = EXCLUDED."IsSBCreWithDraw",
                "IsSbCreReschedule"    = EXCLUDED."IsSbCreReschedule",
                "IsSBCreRework"        = EXCLUDED."IsSBCreRework",
                "IsSBCreTechManual"    = EXCLUDED."IsSBCreTechManual",
                "IsSBCreSupManual"     = EXCLUDED."IsSBCreSupManual",
                "IsSBCreMaterial"      = EXCLUDED."IsSBCreMaterial",
                "IsDraft"              = EXCLUDED."IsDraft",
                "IsActive"             = EXCLUDED."IsActive",
                "DeleStat"             = EXCLUDED."DeleStat",
                "SBCreWithDrawRemarks" = EXCLUDED."SBCreWithDrawRemarks",
                "SBCreRescheduleRemarks" = EXCLUDED."SBCreRescheduleRemarks",
                "SBCreReworkRemarks"   = EXCLUDED."SBCreReworkRemarks",
                "SBTechName"           = EXCLUDED."SBTechName",
                "PMTechRemarks"        = EXCLUDED."PMTechRemarks",
                "PMSBLastSBRemarks"    = EXCLUDED."PMSBLastSBRemarks",
                "PMSBLastSBDateTime"   = EXCLUDED."PMSBLastSBDateTime",
                "PMSBStaffAssignBy"    = EXCLUDED."PMSBStaffAssignBy",
                "SBTechStartDateTime"  = EXCLUDED."SBTechStartDateTime",
                "SBTechEndDateTime"    = EXCLUDED."SBTechEndDateTime",
                "SBCrePPMLattitude"    = EXCLUDED."SBCrePPMLattitude",
                "SBCrePPMLongitude"    = EXCLUDED."SBCrePPMLongitude",
                "LocalityCode"         = EXCLUDED."LocalityCode",
                "LocalityName"         = EXCLUDED."LocalityName",
                "BuildingName"         = EXCLUDED."BuildingName",
                "FloorName"            = EXCLUDED."FloorName",
                "SpotName"             = EXCLUDED."SpotName",
                "ContractCode"         = EXCLUDED."ContractCode",
                "ContractName"         = EXCLUDED."ContractName",
                "DivisionCode"         = EXCLUDED."DivisionCode",
                "DivisionName"         = EXCLUDED."DivisionName",
                "DisciplineCode"       = EXCLUDED."DisciplineCode",
                "DisciplineName"       = EXCLUDED."DisciplineName",
                "PPMStageName"         = EXCLUDED."PPMStageName",
                "StageSeqNo"           = EXCLUDED."StageSeqNo",
                "FrequencyCode"        = EXCLUDED."FrequencyCode",
                "FrequencyName"        = EXCLUDED."FrequencyName",
                "ServiceTypCode"       = EXCLUDED."ServiceTypCode",
                "ServiceTypeName"      = EXCLUDED."ServiceTypeName",
                "SBCreChargeLedgerKey" = EXCLUDED."SBCreChargeLedgerKey",
                "SBCreCostLedgerKey"   = EXCLUDED."SBCreCostLedgerKey",
                "Remarks"              = EXCLUDED."Remarks",
                "FilePath"             = EXCLUDED."FilePath",
                "CreatedUserID"        = EXCLUDED."CreatedUserID",
                "CreatedTtm"           = EXCLUDED."CreatedTtm",
                "UpdatedTtm"           = EXCLUDED."UpdatedTtm",
                updated_at             = NOW()
        """, rows, page_size=1000)

        # ── COUNT after upsert ────────────────────────────────
        cursor.execute(
            'SELECT COUNT(*) FROM public."ScheduleBased" WHERE user_name = %s AND user_id = %s',
            (user_name, user_id)
        )
        after_count = cursor.fetchone()[0]
        log.info(f"    [SB] Records in DB after upsert: {after_count}")

        # ── Accurate split ────────────────────────────────────
        inserted = after_count - before_count
        updated  = len(records) - inserted

    except Exception as e:
        log.error(f"    ⚠️  SB batch upsert failed: {e}")
        errors = len(records)

    log.info(
        f"    SB → Sent={len(records)} | "
        f"Inserted={inserted} (new rows) | "
        f"Updated={updated} (existing rows) | "
        f"Errors={errors}"
    )
    return inserted, updated, errors
