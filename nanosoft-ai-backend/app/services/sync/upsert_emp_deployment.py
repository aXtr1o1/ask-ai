import psycopg2.extras
from .config import log
from .date_utils import normalize_date


# ─────────────────────────────────────────────────────────────
# UPSERT — EmpDeployment
# Table : public."EmpDeployment"
# Key   : (user_id, user_name, "EmpDeploymentDetailsIDPK")
# Uses COUNT before/after to accurately split insert vs update
# ─────────────────────────────────────────────────────────────
def upsert_emp_deployment(cursor, records: list, user_id: int, user_name: str):
    inserted = updated = errors = 0
    try:
        # ── Deduplicate by EmpDeploymentDetailsIDPK — keep last occurrence ──
        seen = {}
        for r in records:
            key = r.get("EmpDeploymentDetailsIDPK")
            if key is None:
                errors += 1          # no key -> cannot upsert, count as error
                continue
            seen[key] = r
        records = list(seen.values())

        if not records:
            log.info(f"    EmpDeployment → nothing to upsert | Errors={errors}")
            return 0, 0, errors

        # ── COUNT before upsert ───────────────────────────────
        cursor.execute(
            'SELECT COUNT(*) FROM public."EmpDeployment" WHERE user_name = %s AND user_id = %s',
            (user_name, user_id)
        )
        before_count = cursor.fetchone()[0]
        log.info(f"    [EmpDeployment] Records in DB before upsert: {before_count}")

        rows = [
            (
                user_id, user_name,
                r.get("EmpDeploymentDetailsIDPK"),        r.get("EmpDeploymentDetailsCode"),
                normalize_date(r.get("EmpDepStartDate")), normalize_date(r.get("EmpDepEndDate")),
                r.get("NoOfDays") or 0,                   r.get("IsDefault") or False,
                r.get("IsPPM") or False,                  r.get("IsBDM") or False,
                r.get("EmpRate") or 0,                    r.get("IsDraft") or False,
                r.get("Remarks"),                         r.get("ContractID"),
                r.get("LocalityID"),                      r.get("EmployeeID"),
                r.get("EmpDeploymentTypID"),              r.get("BuildingID"),
                r.get("IsActive") or False,               r.get("DeleStat") or False,
                r.get("CreatedUserID"),                   r.get("ContractCode"),
                r.get("ContractName"),                    r.get("LocalityCode"),
                r.get("LocalityName"),                    r.get("EmployeeCode"),
                r.get("FirstName"),                       r.get("EmpContactNo1"),
                r.get("EmpEmailOfficial"),                r.get("EmpDeployTypCode"),
                r.get("EmpDeployTypName"),                r.get("BuildingCode"),
                r.get("BuildingName"),                    r.get("LocalityGroupName"),
                r.get("DesignationName"),
            )
            for r in records
        ]

        psycopg2.extras.execute_values(cursor, """
            INSERT INTO public."EmpDeployment" (
                user_id, user_name,
                "EmpDeploymentDetailsIDPK", "EmpDeploymentDetailsCode", "EmpDepStartDate", "EmpDepEndDate",
                "NoOfDays", "IsDefault", "IsPPM", "IsBDM",
                "EmpRate", "IsDraft", "Remarks", "ContractID",
                "LocalityID", "EmployeeID", "EmpDeploymentTypID", "BuildingID",
                "IsActive", "DeleStat", "CreatedUserID", "ContractCode",
                "ContractName", "LocalityCode", "LocalityName", "EmployeeCode",
                "FirstName", "EmpContactNo1", "EmpEmailOfficial", "EmpDeployTypCode",
                "EmpDeployTypName", "BuildingCode", "BuildingName", "LocalityGroupName",
                "DesignationName"
            ) VALUES %s
            ON CONFLICT (user_id, user_name, "EmpDeploymentDetailsIDPK") DO UPDATE SET
                "EmpDeploymentDetailsCode" = EXCLUDED."EmpDeploymentDetailsCode",
                "EmpDepStartDate"          = EXCLUDED."EmpDepStartDate",
                "EmpDepEndDate"            = EXCLUDED."EmpDepEndDate",
                "NoOfDays"                 = EXCLUDED."NoOfDays",
                "IsDefault"                = EXCLUDED."IsDefault",
                "IsPPM"                    = EXCLUDED."IsPPM",
                "IsBDM"                    = EXCLUDED."IsBDM",
                "EmpRate"                  = EXCLUDED."EmpRate",
                "IsDraft"                  = EXCLUDED."IsDraft",
                "Remarks"                  = EXCLUDED."Remarks",
                "ContractID"               = EXCLUDED."ContractID",
                "LocalityID"               = EXCLUDED."LocalityID",
                "EmployeeID"               = EXCLUDED."EmployeeID",
                "EmpDeploymentTypID"       = EXCLUDED."EmpDeploymentTypID",
                "BuildingID"               = EXCLUDED."BuildingID",
                "IsActive"                 = EXCLUDED."IsActive",
                "DeleStat"                 = EXCLUDED."DeleStat",
                "CreatedUserID"            = EXCLUDED."CreatedUserID",
                "ContractCode"             = EXCLUDED."ContractCode",
                "ContractName"             = EXCLUDED."ContractName",
                "LocalityCode"             = EXCLUDED."LocalityCode",
                "LocalityName"             = EXCLUDED."LocalityName",
                "EmployeeCode"             = EXCLUDED."EmployeeCode",
                "FirstName"                = EXCLUDED."FirstName",
                "EmpContactNo1"            = EXCLUDED."EmpContactNo1",
                "EmpEmailOfficial"         = EXCLUDED."EmpEmailOfficial",
                "EmpDeployTypCode"         = EXCLUDED."EmpDeployTypCode",
                "EmpDeployTypName"         = EXCLUDED."EmpDeployTypName",
                "BuildingCode"             = EXCLUDED."BuildingCode",
                "BuildingName"             = EXCLUDED."BuildingName",
                "LocalityGroupName"        = EXCLUDED."LocalityGroupName",
                "DesignationName"          = EXCLUDED."DesignationName",
                updated_at = NOW()
        """, rows, page_size=1000)

        # ── COUNT after upsert ────────────────────────────────
        cursor.execute(
            'SELECT COUNT(*) FROM public."EmpDeployment" WHERE user_name = %s AND user_id = %s',
            (user_name, user_id)
        )
        after_count = cursor.fetchone()[0]
        log.info(f"    [EmpDeployment] Records in DB after upsert: {after_count}")

        # ── Accurate split ────────────────────────────────────
        inserted = after_count - before_count
        updated  = len(records) - inserted

    except Exception as e:
        log.error(f"    ⚠️  EmpDeployment batch upsert failed: {e}")
        errors += len(records)

    log.info(
        f"    EmpDeployment → Sent={len(records)} | "
        f"Inserted={inserted} (new rows) | "
        f"Updated={updated} (existing rows) | "
        f"Errors={errors}"
    )
    return inserted, updated, errors