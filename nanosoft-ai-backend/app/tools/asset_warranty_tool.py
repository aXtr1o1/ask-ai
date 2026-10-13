import json
from app.api.models.schemas import AssetWarrantyRequest
from app.tools.tool_utils import getTime, logger
from app.api.routes.asset_warranty import get_asset_warranty
from fastapi import HTTPException

# ASSET_WARRANTY — warranty coverage records for assets/sub-components.
# Called directly with a pre-built payload (see langchain_service._run_module);
# no LLM tool-selection or args_schema involved.
def ASSET_WARRANTY(
    user_name=None,
    user_id=None,
    asset_warranty_idpk=None,
    asset_warranty_code=None,
    asset_tag_no=None,
    asset_barcode=None,
    equipment_name=None,
    equipment_ref_no=None,
    sub_component_name=None,
    purchase_date=None,
    expiry_date=None,
    no_of_yrs_warr=None,
    remaining_period=None,
    warranty_notes=None,
    remarks=None,
    asset_id=None,
    sub_component_id=None,
    created_user_id=None,
    is_warranty_status=None,
    is_warranty_p1=None,
    is_default=None,
    is_draft=None,
    is_active=None,
    dele_stat=None,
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
        logger.error("❌ ASSET_WARRANTY called without user_name")
        return "Error: user_name is required. It is set from the authenticated request."

    logger.info(f"📦 ASSET_WARRANTY TOOL TRIGGERED for user_name: {user_name}")

    resolved_date_from, resolved_date_to = getTime(date_from, date_to)

    payload = {
        "user_name": user_name,
        "user_id": user_id,
        "asset_warranty_idpk": asset_warranty_idpk,
        "asset_warranty_code": asset_warranty_code,
        "asset_tag_no": asset_tag_no,
        "asset_barcode": asset_barcode,
        "equipment_name": equipment_name,
        "equipment_ref_no": equipment_ref_no,
        "sub_component_name": sub_component_name,
        "purchase_date": purchase_date,
        "expiry_date": expiry_date,
        "no_of_yrs_warr": no_of_yrs_warr,
        "remaining_period": remaining_period,
        "warranty_notes": warranty_notes,
        "remarks": remarks,
        "asset_id": asset_id,
        "sub_component_id": sub_component_id,
        "created_user_id": created_user_id,
        "is_warranty_status": is_warranty_status,
        "is_warranty_p1": is_warranty_p1,
        "is_default": is_default,
        "is_draft": is_draft,
        "is_active": is_active,
        "dele_stat": dele_stat,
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

    logger.info("📋 [ASSET_WARRANTY PAYLOAD FROM AI]:\n%s", json.dumps(clean_payload, indent=2, default=str, ensure_ascii=False))

    try:
        logger.info("🚀 Calling get_asset_warranty directly")
        req = AssetWarrantyRequest(**clean_payload)
        result = get_asset_warranty(req)
        logger.info("✅ Asset warranty data successfully processed")
        return json.dumps(result)
    except HTTPException as e:
        logger.error("❌ Asset warranty API error: %s", e.detail)
        return f"❌ API Error: {e.detail}"
    except Exception as e:
        logger.error(f"❌ Asset warranty tool error: {e}", exc_info=True)
        return f"Error calling asset_warranty: {str(e)}"
