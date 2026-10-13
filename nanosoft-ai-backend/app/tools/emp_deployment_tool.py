import json
from app.api.models.schemas import EmpDeploymentRequest
from app.tools.tool_utils import getTime, logger
from app.api.routes.emp_deployment import get_emp_deployment
from fastapi import HTTPException

# EMP_DEPLOYMENT — which employee is deployed to which contract/locality/building, for what duration, and at what rate
# Called directly with a pre-built payload (see langchain_service._run_module);
# no LLM tool-selection or args_schema involved.
def EMP_DEPLOYMENT(
    user_name=None,
    user_id=None,
    emp_deployment_details_idpk=None,
    emp_deployment_details_code=None,
    emp_dep_start_date=None,
    emp_dep_end_date=None,
    no_of_days=None,
    is_default=None,
    is_ppm=None,
    is_bdm=None,
    emp_rate=None,
    is_draft=None,
    remarks=None,
    contract_id=None,
    locality_id=None,
    employee_id=None,
    emp_deployment_typ_id=None,
    building_id=None,
    is_active=None,
    dele_stat=None,
    created_user_id=None,
    contract_code=None,
    contract_name=None,
    locality_code=None,
    locality_name=None,
    employee_code=None,
    first_name=None,
    emp_contact_no1=None,
    emp_email_official=None,
    emp_deploy_typ_code=None,
    emp_deploy_typ_name=None,
    building_code=None,
    building_name=None,
    locality_group_name=None,
    designation_name=None,
    keyword=None,
    date_from=None,
    date_to=None,
    limit=None,
    offset=None,
    is_aggregate=False,
    group_by_columns=None,
    aggregate_function=None,
) -> str:
    if not user_name:
        logger.error("❌ EMP_DEPLOYMENT called without user_name")
        return "Error: user_name is required. It is set from the authenticated request."

    logger.info(f"📦 EMP_DEPLOYMENT TOOL TRIGGERED for user_name: {user_name}")

    resolved_date_from, resolved_date_to = getTime(date_from, date_to)

    payload = {
        "user_name": user_name,
        "user_id": user_id,
        "emp_deployment_details_idpk": emp_deployment_details_idpk,
        "emp_deployment_details_code": emp_deployment_details_code,
        "emp_dep_start_date": emp_dep_start_date,
        "emp_dep_end_date": emp_dep_end_date,
        "no_of_days": no_of_days,
        "is_default": is_default,
        "is_ppm": is_ppm,
        "is_bdm": is_bdm,
        "emp_rate": emp_rate,
        "is_draft": is_draft,
        "remarks": remarks,
        "contract_id": contract_id,
        "locality_id": locality_id,
        "employee_id": employee_id,
        "emp_deployment_typ_id": emp_deployment_typ_id,
        "building_id": building_id,
        "is_active": is_active,
        "dele_stat": dele_stat,
        "created_user_id": created_user_id,
        "contract_code": contract_code,
        "contract_name": contract_name,
        "locality_code": locality_code,
        "locality_name": locality_name,
        "employee_code": employee_code,
        "first_name": first_name,
        "emp_contact_no1": emp_contact_no1,
        "emp_email_official": emp_email_official,
        "emp_deploy_typ_code": emp_deploy_typ_code,
        "emp_deploy_typ_name": emp_deploy_typ_name,
        "building_code": building_code,
        "building_name": building_name,
        "locality_group_name": locality_group_name,
        "designation_name": designation_name,
        "keyword": keyword,
        "date_from": resolved_date_from,
        "date_to": resolved_date_to,
        "limit": limit,
        "offset": 0,
        "is_aggregate": is_aggregate,
        "group_by_columns": group_by_columns,
        "aggregate_function": aggregate_function,
    }

    clean_payload = {k: v for k, v in payload.items() if v is not None}
    if "offset" not in clean_payload:
        clean_payload["offset"] = 0
    if is_aggregate:
        logger.info("📊 AGGREGATE MODE | group_by=%s | function=%s", group_by_columns, aggregate_function)

    logger.info("📋 [EMP_DEPLOYMENT PAYLOAD FROM AI]:\n%s", json.dumps(clean_payload, indent=2, default=str, ensure_ascii=False))

    try:
        logger.info("🚀 Calling get_emp_deployment directly")
        req = EmpDeploymentRequest(**clean_payload)
        result = get_emp_deployment(req)
        logger.info("✅ Employee Deployment data successfully processed")
        return json.dumps(result)
    except HTTPException as e:
        logger.error("❌ Employee Deployment API error: %s", e.detail)
        return f"❌ API Error: {e.detail}"
    except Exception as e:
        logger.error(f"❌ Employee Deployment tool error: {e}", exc_info=True)
        return f"Error calling emp_deployment: {str(e)}"
