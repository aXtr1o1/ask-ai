import psycopg2.extras
from .config import log
from .date_utils import normalize_date


# ─────────────────────────────────────────────────────────────
# UPSERT — BDM
# Uses COUNT before/after to accurately split insert vs update
# ─────────────────────────────────────────────────────────────
def upsert_bdm(cursor, records: list, user_id: int, user_name: str):
    inserted = updated = errors = 0
    try:
        # ── Deduplicate by ComplaintNo — keep last occurrence ─
        seen = {}
        for r in records:
            key = r.get("ComplaintNo") or ""
            seen[key] = r
        records = list(seen.values())

        # ── COUNT before upsert ───────────────────────────────
        cursor.execute(
            'SELECT COUNT(*) FROM public.bdm WHERE user_name = %s AND user_id = %s',
            (user_name, user_id)
        )
        before_count = cursor.fetchone()[0]
        log.info(f"    [BDM] Records in DB before upsert: {before_count}")

        rows = [
            (
                user_id, user_name,
                r.get("ComplaintNo") or "",       r.get("AssetTagNo"),
                r.get("AssetBarcode"),            r.get("ClientWoNo"),
                r.get("WoStatus") or "",          r.get("PriorityName") or "",
                r.get("StageName"),               normalize_date(r.get("ComplainedDateTime")),
                normalize_date(r.get("BDMWOCompletedDate")), r.get("LocalityName") or "",
                r.get("LocalityCode") or "",      r.get("BuildingName") or "",
                r.get("FloorName"),               r.get("SpotName"),
                r.get("ComplaintTypeName") or "", r.get("ComplaintHeaderName"),
                r.get("ComplaintModeName") or "", r.get("ComplaintNatureName"),
                r.get("WoTypeName") or "",        r.get("ServiceTypeName") or "",
                r.get("DivisionName"),            r.get("DisciplineName"),
                r.get("ContractName") or "",      r.get("Description"),
                r.get("ComplainerName"),          r.get("RegisterBy"),
                r.get("AnalysisTechName"),        r.get("ExecutionTechName"),
                r.get("ResponseTAT"),             r.get("ResolutionTAT"),
                normalize_date(r.get("SLACCMStartDateTime")), normalize_date(r.get("SLACCMEndDateTime")),
                normalize_date(r.get("SLABDMStartDateTime")), normalize_date(r.get("SLABDMEndDateTime")),
                normalize_date(r.get("AnalysisStartTime")), normalize_date(r.get("AnalysisEndTime")),
                normalize_date(r.get("ExecutionStartTime")), normalize_date(r.get("ExecutionEndTime")),
                r.get("StandByRemarks"),
            )
            for r in records
        ]

        psycopg2.extras.execute_values(cursor, """
            INSERT INTO public.bdm (
                user_id, user_name,
                "ComplaintNo", "AssetTagNo", "AssetBarcode", "ClientWoNo",
                "WoStatus", "PriorityName", "StageName",
                "ComplainedDateTime", "BDMWOCompletedDate",
                "LocalityName", "LocalityCode", "BuildingName", "FloorName", "SpotName",
                "ComplaintTypeName", "ComplaintHeaderName",
                "ComplaintModeName", "ComplaintNatureName",
                "WoTypeName", "ServiceTypeName", "DivisionName", "DisciplineName", "ContractName",
                "Description", "ComplainerName", "RegisterBy",
                "AnalysisTechName", "ExecutionTechName",
                "ResponseTAT", "ResolutionTAT",
                "SLACCMStartDateTime", "SLACCMEndDateTime",
                "SLABDMStartDateTime", "SLABDMEndDateTime",
                "AnalysisStartTime", "AnalysisEndTime",
                "ExecutionStartTime", "ExecutionEndTime",
                "StandByRemarks"
            ) VALUES %s
            ON CONFLICT (user_id, user_name, "ComplaintNo") DO UPDATE SET
                "AssetTagNo"           = EXCLUDED."AssetTagNo",
                "AssetBarcode"         = EXCLUDED."AssetBarcode",
                "ClientWoNo"           = EXCLUDED."ClientWoNo",
                "WoStatus"             = EXCLUDED."WoStatus",
                "PriorityName"         = EXCLUDED."PriorityName",
                "StageName"            = EXCLUDED."StageName",
                "ComplainedDateTime"   = EXCLUDED."ComplainedDateTime",
                "BDMWOCompletedDate"   = EXCLUDED."BDMWOCompletedDate",
                "LocalityName"         = EXCLUDED."LocalityName",
                "LocalityCode"         = EXCLUDED."LocalityCode",
                "BuildingName"         = EXCLUDED."BuildingName",
                "FloorName"            = EXCLUDED."FloorName",
                "SpotName"             = EXCLUDED."SpotName",
                "ComplaintTypeName"    = EXCLUDED."ComplaintTypeName",
                "ComplaintHeaderName"  = EXCLUDED."ComplaintHeaderName",
                "ComplaintModeName"    = EXCLUDED."ComplaintModeName",
                "ComplaintNatureName"  = EXCLUDED."ComplaintNatureName",
                "WoTypeName"           = EXCLUDED."WoTypeName",
                "ServiceTypeName"      = EXCLUDED."ServiceTypeName",
                "DivisionName"         = EXCLUDED."DivisionName",
                "DisciplineName"       = EXCLUDED."DisciplineName",
                "ContractName"         = EXCLUDED."ContractName",
                "Description"          = EXCLUDED."Description",
                "ComplainerName"       = EXCLUDED."ComplainerName",
                "RegisterBy"           = EXCLUDED."RegisterBy",
                "AnalysisTechName"     = EXCLUDED."AnalysisTechName",
                "ExecutionTechName"    = EXCLUDED."ExecutionTechName",
                "ResponseTAT"          = EXCLUDED."ResponseTAT",
                "ResolutionTAT"        = EXCLUDED."ResolutionTAT",
                "SLACCMStartDateTime"  = EXCLUDED."SLACCMStartDateTime",
                "SLACCMEndDateTime"    = EXCLUDED."SLACCMEndDateTime",
                "SLABDMStartDateTime"  = EXCLUDED."SLABDMStartDateTime",
                "SLABDMEndDateTime"    = EXCLUDED."SLABDMEndDateTime",
                "AnalysisStartTime"    = EXCLUDED."AnalysisStartTime",
                "AnalysisEndTime"      = EXCLUDED."AnalysisEndTime",
                "ExecutionStartTime"   = EXCLUDED."ExecutionStartTime",
                "ExecutionEndTime"     = EXCLUDED."ExecutionEndTime",
                "StandByRemarks"       = EXCLUDED."StandByRemarks",
                updated_at             = NOW()
        """, rows, page_size=1000)

        # ── COUNT after upsert ────────────────────────────────
        cursor.execute(
            'SELECT COUNT(*) FROM public.bdm WHERE user_name = %s AND user_id = %s',
            (user_name, user_id)
        )
        after_count = cursor.fetchone()[0]
        log.info(f"    [BDM] Records in DB after upsert: {after_count}")

        # ── Accurate split ────────────────────────────────────
        inserted = after_count - before_count
        updated  = len(records) - inserted

    except Exception as e:
        log.error(f"    ⚠️  BDM batch upsert failed: {e}")
        errors = len(records)

    log.info(
        f"    BDM → Sent={len(records)} | "
        f"Inserted={inserted} (new rows) | "
        f"Updated={updated} (existing rows) | "
        f"Errors={errors}"
    )
    return inserted, updated, errors
