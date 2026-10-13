import json
from app.api.models.schemas import AssetSparePartsRequest
from app.tools.tool_utils import getTime, logger
from app.api.routes.asset_spare_parts import get_asset_spare_parts
from fastapi import HTTPException

# ASSET_SPARE_PARTS — spare parts/materials associated with an asset, with quantities and grouping
# Called directly with a pre-built payload (see langchain_service._run_module);
# no LLM tool-selection or args_schema involved.
def ASSET_SPARE_PARTS(
    user_name=None,
    user_id=None,
    ass_spare_parts_idpk=None,
    ass_spare_parts_code=None,
    ass_material_code=None,
    ass_material_name=None,
    ass_qty=None,
    ass_split_qty=None,
    is_default=None,
    is_draft=None,
    remarks=None,
    asset_id=None,
    ass_spare_parts_group_id=None,
    material_id=None,
    is_active=None,
    dele_stat=None,
    created_user_id=None,
    equipment_name=None,
    equipment_ref_no=None,
    asset_barcode=None,
    asset_tag_no=None,
    ass_spare_parts_group_code=None,
    spare_part_group_name=None,
    uom_name=None,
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
        logger.error("❌ ASSET_SPARE_PARTS called without user_name")
        return "Error: user_name is required. It is set from the authenticated request."

    logger.info(f"📦 ASSET_SPARE_PARTS TOOL TRIGGERED for user_name: {user_name}")

    resolved_date_from, resolved_date_to = getTime(date_from, date_to)

    payload = {
        "user_name": user_name,
        "user_id": user_id,
        "ass_spare_parts_idpk": ass_spare_parts_idpk,
        "ass_spare_parts_code": ass_spare_parts_code,
        "ass_material_code": ass_material_code,
        "ass_material_name": ass_material_name,
        "ass_qty": ass_qty,
        "ass_split_qty": ass_split_qty,
        "is_default": is_default,
        "is_draft": is_draft,
        "remarks": remarks,
        "asset_id": asset_id,
        "ass_spare_parts_group_id": ass_spare_parts_group_id,
        "material_id": material_id,
        "is_active": is_active,
        "dele_stat": dele_stat,
        "created_user_id": created_user_id,
        "equipment_name": equipment_name,
        "equipment_ref_no": equipment_ref_no,
        "asset_barcode": asset_barcode,
        "asset_tag_no": asset_tag_no,
        "ass_spare_parts_group_code": ass_spare_parts_group_code,
        "spare_part_group_name": spare_part_group_name,
        "uom_name": uom_name,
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

    logger.info("📋 [ASSET_SPARE_PARTS PAYLOAD FROM AI]:\n%s", json.dumps(clean_payload, indent=2, default=str, ensure_ascii=False))

    try:
        logger.info("🚀 Calling get_asset_spare_parts directly")
        req = AssetSparePartsRequest(**clean_payload)
        result = get_asset_spare_parts(req)
        logger.info("✅ Asset Spare Parts data successfully processed")
        return json.dumps(result)
    except HTTPException as e:
        logger.error("❌ Asset Spare Parts API error: %s", e.detail)
        return f"❌ API Error: {e.detail}"
    except Exception as e:
        logger.error(f"❌ Asset Spare Parts tool error: {e}", exc_info=True)
        return f"Error calling asset_spare_parts: {str(e)}"
