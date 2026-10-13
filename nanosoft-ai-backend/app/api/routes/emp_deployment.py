"""
Employee Deployment Route
"""
from fastapi import APIRouter, HTTPException
import logging
import json

from app.api.models.schemas import EmpDeploymentRequest
from app.api.database.postgres_client import get_db_cursor
from .query_search_fallback import (
    EMP_DEPLOYMENT_TEXT_FILTER_FIELDS,
    apply_limit_offset,
    enrich_with_search_fallback,
    merge_format_response,
)
from app.services.tool_payload_validator import validate_aggregate_request

router = APIRouter()

logger = logging.getLogger("emp_deployment_route")
logger.setLevel(logging.INFO)


def format_response(data):
    out = merge_format_response(data)
    logger.info(
        "📊 format_response | p_list_length=%s | p_count=%s",
        len(out.get("p_list", [])),
        out.get("p_count", 0),
    )
    return out


def _call_sp_emp_deployment_query(req: EmpDeploymentRequest) -> dict:
    with get_db_cursor() as cursor:
        cursor.callproc("sp_empdeployment_query", [
            req.user_name,
            req.user_id,
            req.emp_deployment_details_idpk,
            req.emp_deployment_details_code,
            req.emp_dep_start_date,
            req.emp_dep_end_date,
            req.no_of_days,
            req.is_default,
            req.is_ppm,
            req.is_bdm,
            req.emp_rate,
            req.is_draft,
            req.remarks,
            req.contract_id,
            req.locality_id,
            req.employee_id,
            req.emp_deployment_typ_id,
            req.building_id,
            req.is_active,
            req.dele_stat,
            req.created_user_id,
            req.contract_code,
            req.contract_name,
            req.locality_code,
            req.locality_name,
            req.employee_code,
            req.first_name,
            req.emp_contact_no1,
            req.emp_email_official,
            req.emp_deploy_typ_code,
            req.emp_deploy_typ_name,
            req.building_code,
            req.building_name,
            req.locality_group_name,
            req.designation_name,
            req.keyword,
            req.date_from,
            req.date_to,
            req.limit,
            req.offset,
        ])
        row = cursor.fetchone()
    raw = row[0] if row else {}
    if isinstance(raw, str):
        raw = json.loads(raw)
    return format_response(raw)


@router.post("/get-emp-deployment")
def get_emp_deployment(req: EmpDeploymentRequest):
    logger.info(
        "📦 [GET-EMP-DEPLOYMENT] Incoming | user_name=%s | limit=%s | offset=%s",
        req.user_name, req.limit, req.offset
    )

    if getattr(req, "is_aggregate", False):
        try:
            validate_aggregate_request(True, req.group_by_columns)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        logger.info("📊 [GET-EMP-DEPLOYMENT] AGGREGATE MODE → calling sp_empdeployment_aggregate")
        try:
            with get_db_cursor() as cursor:
                group_by_str = ",".join(req.group_by_columns) if req.group_by_columns else None
                agg_function = req.aggregate_function or "COUNT"
                cursor.callproc("sp_empdeployment_aggregate", [
                    req.user_name,
                    req.user_id,
                    req.emp_deployment_details_idpk,
                    req.emp_deployment_details_code,
                    req.emp_dep_start_date,
                    req.emp_dep_end_date,
                    req.no_of_days,
                    req.is_default,
                    req.is_ppm,
                    req.is_bdm,
                    req.emp_rate,
                    req.is_draft,
                    req.remarks,
                    req.contract_id,
                    req.locality_id,
                    req.employee_id,
                    req.emp_deployment_typ_id,
                    req.building_id,
                    req.is_active,
                    req.dele_stat,
                    req.created_user_id,
                    req.contract_code,
                    req.contract_name,
                    req.locality_code,
                    req.locality_name,
                    req.employee_code,
                    req.first_name,
                    req.emp_contact_no1,
                    req.emp_email_official,
                    req.emp_deploy_typ_code,
                    req.emp_deploy_typ_name,
                    req.building_code,
                    req.building_name,
                    req.locality_group_name,
                    req.designation_name,
                    req.date_from,
                    req.date_to,
                    group_by_str,
                    agg_function,
                ])
                row = cursor.fetchone()
            raw = row[0] if row else {}
            if isinstance(raw, str):
                raw = json.loads(raw)
            formatted = format_response(raw)
            logger.info("✅ [GET-EMP-DEPLOYMENT] Aggregate result | count=%s", formatted["p_count"])
            return formatted
        except Exception as e:
            err_msg = str(e)
            logger.error("[GET-EMP-DEPLOYMENT] Aggregate RPC failed | error=%s", err_msg, exc_info=True)
            raise HTTPException(status_code=500, detail=err_msg)

    logger.info("[GET-EMP-DEPLOYMENT] Calling sp_empdeployment_query")
    try:
        formatted = enrich_with_search_fallback(
            req,
            _call_sp_emp_deployment_query(req),
            text_filter_fields=EMP_DEPLOYMENT_TEXT_FILTER_FIELDS,
            call_query=_call_sp_emp_deployment_query,
            log_prefix="[GET-EMP-DEPLOYMENT]",
            logger=logger,
            sp_label="sp_empdeployment_query",
        )
        formatted = apply_limit_offset(formatted, req)
        logger.info("[GET-EMP-DEPLOYMENT] Fetched | count=%s", formatted["p_count"])
        return formatted

    except Exception as e:
        err_msg = str(e)
        logger.error("[GET-EMP-DEPLOYMENT] RPC failed | error=%s", err_msg, exc_info=True)
        raise HTTPException(status_code=500, detail=err_msg)
