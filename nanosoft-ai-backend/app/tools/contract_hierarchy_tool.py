import json
from app.api.models.schemas import ContractHierarchyRequest
from app.tools.tool_utils import getTime, logger
from app.api.routes.contract_hierarchy import get_contract_hierarchy
from fastapi import HTTPException

# CONTRACT_HIERARCHY — menu/hierarchy structure linking a contract to localities, divisions, and buildings for navigation/grouping
# Called directly with a pre-built payload (see langchain_service._run_module);
# no LLM tool-selection or args_schema involved.
def CONTRACT_HIERARCHY(
    user_name=None,
    user_id=None,
    hierarchy_idpk=None,
    hier_code=None,
    hier_name=None,
    is_enable_value=None,
    is_draft=None,
    remarks=None,
    contract_id=None,
    locality_id=None,
    menu_id=None,
    division_id=None,
    building_id=None,
    is_active=None,
    dele_stat=None,
    created_user_id=None,
    contract_code=None,
    contract_name=None,
    locality_code=None,
    locality_name=None,
    import_ico_ref=None,
    menu_code=None,
    menu_display_name=None,
    menu_icon_font=None,
    menu_order=None,
    menu_ref=None,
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
        logger.error("❌ CONTRACT_HIERARCHY called without user_name")
        return "Error: user_name is required. It is set from the authenticated request."

    logger.info(f"📦 CONTRACT_HIERARCHY TOOL TRIGGERED for user_name: {user_name}")

    resolved_date_from, resolved_date_to = getTime(date_from, date_to)

    payload = {
        "user_name": user_name,
        "user_id": user_id,
        "hierarchy_idpk": hierarchy_idpk,
        "hier_code": hier_code,
        "hier_name": hier_name,
        "is_enable_value": is_enable_value,
        "is_draft": is_draft,
        "remarks": remarks,
        "contract_id": contract_id,
        "locality_id": locality_id,
        "menu_id": menu_id,
        "division_id": division_id,
        "building_id": building_id,
        "is_active": is_active,
        "dele_stat": dele_stat,
        "created_user_id": created_user_id,
        "contract_code": contract_code,
        "contract_name": contract_name,
        "locality_code": locality_code,
        "locality_name": locality_name,
        "import_ico_ref": import_ico_ref,
        "menu_code": menu_code,
        "menu_display_name": menu_display_name,
        "menu_icon_font": menu_icon_font,
        "menu_order": menu_order,
        "menu_ref": menu_ref,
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

    logger.info("📋 [CONTRACT_HIERARCHY PAYLOAD FROM AI]:\n%s", json.dumps(clean_payload, indent=2, default=str, ensure_ascii=False))

    try:
        logger.info("🚀 Calling get_contract_hierarchy directly")
        req = ContractHierarchyRequest(**clean_payload)
        result = get_contract_hierarchy(req)
        logger.info("✅ Contract Hierarchy data successfully processed")
        return json.dumps(result)
    except HTTPException as e:
        logger.error("❌ Contract Hierarchy API error: %s", e.detail)
        return f"❌ API Error: {e.detail}"
    except Exception as e:
        logger.error(f"❌ Contract Hierarchy tool error: {e}", exc_info=True)
        return f"Error calling contract_hierarchy: {str(e)}"
