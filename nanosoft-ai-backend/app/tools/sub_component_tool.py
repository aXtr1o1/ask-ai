import json
from app.api.models.schemas import SubComponentRequest
from app.tools.tool_utils import getTime, logger
from app.api.routes.sub_component import get_sub_component
from fastapi import HTTPException

# SUB_COMPONENT — sub-components/parts attached to a parent asset, with their own
# lifecycle (install/purchase/scrap dates, life-in-years), location breakdown, and
# classification (make/model/trade group).
# Called directly with a pre-built payload (see langchain_service._run_module);
# no LLM tool-selection or args_schema involved.
def SUB_COMPONENT(
    user_name=None,
    user_id=None,
    sub_component_idpk=None,
    sub_component_code=None,
    sub_tag_no=None,
    sub_component_name=None,
    sub_asset_bar_code=None,
    serial_no=None,
    tech_spech_name=None,
    is_enable_ppm=None,
    is_enable_bdm=None,
    is_enable_bms=None,
    is_enable_dsm=None,
    is_house_keeping=None,
    barcode_stat=None,
    asset_sub_serial_no=None,
    installed_date=None,
    sub_component_purchase_date=None,
    life_in_year=None,
    is_scraped=None,
    scrap_date=None,
    scrap_value=None,
    longitude=None,
    latitude=None,
    is_snagged=None,
    snagged_remarks=None,
    grn_no=None,
    order_key=None,
    is_draft=None,
    bms_key=None,
    remarks=None,
    asset_id=None,
    locality_id=None,
    discipline_id=None,
    division_id=None,
    building_id=None,
    spot_id=None,
    floor_id=None,
    service_area_id=None,
    make_id=None,
    model_id=None,
    trade_group_id=None,
    is_active=None,
    dele_stat=None,
    created_user_id=None,
    equipment_name=None,
    equipment_ref_no=None,
    asset_barcode=None,
    asset_tag_no=None,
    locality_code=None,
    locality_name=None,
    discipline_code=None,
    discipline_name=None,
    division_code=None,
    division_name=None,
    building_code=None,
    building_name=None,
    spot_code=None,
    spot_name=None,
    floor_code=None,
    floor_name=None,
    service_area_code=None,
    service_area_name=None,
    make_code=None,
    make_name=None,
    model_code=None,
    model_name=None,
    trade_group_code=None,
    trade_group_name=None,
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
        logger.error("❌ SUB_COMPONENT called without user_name")
        return "Error: user_name is required. It is set from the authenticated request."

    logger.info(f"📦 SUB_COMPONENT TOOL TRIGGERED for user_name: {user_name}")

    resolved_date_from, resolved_date_to = getTime(date_from, date_to)

    payload = {
        "user_name": user_name,
        "user_id": user_id,
        "sub_component_idpk": sub_component_idpk,
        "sub_component_code": sub_component_code,
        "sub_tag_no": sub_tag_no,
        "sub_component_name": sub_component_name,
        "sub_asset_bar_code": sub_asset_bar_code,
        "serial_no": serial_no,
        "tech_spech_name": tech_spech_name,
        "is_enable_ppm": is_enable_ppm,
        "is_enable_bdm": is_enable_bdm,
        "is_enable_bms": is_enable_bms,
        "is_enable_dsm": is_enable_dsm,
        "is_house_keeping": is_house_keeping,
        "barcode_stat": barcode_stat,
        "asset_sub_serial_no": asset_sub_serial_no,
        "installed_date": installed_date,
        "sub_component_purchase_date": sub_component_purchase_date,
        "life_in_year": life_in_year,
        "is_scraped": is_scraped,
        "scrap_date": scrap_date,
        "scrap_value": scrap_value,
        "longitude": longitude,
        "latitude": latitude,
        "is_snagged": is_snagged,
        "snagged_remarks": snagged_remarks,
        "grn_no": grn_no,
        "order_key": order_key,
        "is_draft": is_draft,
        "bms_key": bms_key,
        "remarks": remarks,
        "asset_id": asset_id,
        "locality_id": locality_id,
        "discipline_id": discipline_id,
        "division_id": division_id,
        "building_id": building_id,
        "spot_id": spot_id,
        "floor_id": floor_id,
        "service_area_id": service_area_id,
        "make_id": make_id,
        "model_id": model_id,
        "trade_group_id": trade_group_id,
        "is_active": is_active,
        "dele_stat": dele_stat,
        "created_user_id": created_user_id,
        "equipment_name": equipment_name,
        "equipment_ref_no": equipment_ref_no,
        "asset_barcode": asset_barcode,
        "asset_tag_no": asset_tag_no,
        "locality_code": locality_code,
        "locality_name": locality_name,
        "discipline_code": discipline_code,
        "discipline_name": discipline_name,
        "division_code": division_code,
        "division_name": division_name,
        "building_code": building_code,
        "building_name": building_name,
        "spot_code": spot_code,
        "spot_name": spot_name,
        "floor_code": floor_code,
        "floor_name": floor_name,
        "service_area_code": service_area_code,
        "service_area_name": service_area_name,
        "make_code": make_code,
        "make_name": make_name,
        "model_code": model_code,
        "model_name": model_name,
        "trade_group_code": trade_group_code,
        "trade_group_name": trade_group_name,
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

    logger.info("📋 [SUB_COMPONENT PAYLOAD FROM AI]:\n%s", json.dumps(clean_payload, indent=2, default=str, ensure_ascii=False))

    try:
        logger.info("🚀 Calling get_sub_component directly")
        req = SubComponentRequest(**clean_payload)
        result = get_sub_component(req)
        logger.info("✅ Sub Component data successfully processed")
        return json.dumps(result)
    except HTTPException as e:
        logger.error("❌ Sub Component API error: %s", e.detail)
        return f"❌ API Error: {e.detail}"
    except Exception as e:
        logger.error(f"❌ Sub Component tool error: {e}", exc_info=True)
        return f"Error calling sub_component: {str(e)}"
