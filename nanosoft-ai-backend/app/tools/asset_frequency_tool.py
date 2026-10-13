import json
from app.api.models.schemas import AssetFrequencyRequest
from app.tools.tool_utils import getTime, logger
from app.api.routes.asset_frequency import get_asset_frequency
from fastapi import HTTPException

# ASSET_FREQUENCY — which maintenance frequency schedule (e.g. monthly, quarterly) applies to which asset
# Called directly with a pre-built payload (see langchain_service._run_module);
# no LLM tool-selection or args_schema involved.
def ASSET_FREQUENCY(
    user_name=None,
    user_id=None,
    asset_freq_idpk=None,
    asset_freq_code=None,
    asset_freq_narration=None,
    is_draft=None,
    remarks=None,
    asset_id=None,
    fm_frequency_id=None,
    is_active=None,
    dele_stat=None,
    created_user_id=None,
    equipment_name=None,
    equipment_ref_no=None,
    asset_barcode=None,
    asset_tag_no=None,
    fm_frequency_code=None,
    fm_frequency_name=None,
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
        logger.error("❌ ASSET_FREQUENCY called without user_name")
        return "Error: user_name is required. It is set from the authenticated request."

    logger.info(f"📦 ASSET_FREQUENCY TOOL TRIGGERED for user_name: {user_name}")

    resolved_date_from, resolved_date_to = getTime(date_from, date_to)

    payload = {
        "user_name": user_name,
        "user_id": user_id,
        "asset_freq_idpk": asset_freq_idpk,
        "asset_freq_code": asset_freq_code,
        "asset_freq_narration": asset_freq_narration,
        "is_draft": is_draft,
        "remarks": remarks,
        "asset_id": asset_id,
        "fm_frequency_id": fm_frequency_id,
        "is_active": is_active,
        "dele_stat": dele_stat,
        "created_user_id": created_user_id,
        "equipment_name": equipment_name,
        "equipment_ref_no": equipment_ref_no,
        "asset_barcode": asset_barcode,
        "asset_tag_no": asset_tag_no,
        "fm_frequency_code": fm_frequency_code,
        "fm_frequency_name": fm_frequency_name,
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

    logger.info("📋 [ASSET_FREQUENCY PAYLOAD FROM AI]:\n%s", json.dumps(clean_payload, indent=2, default=str, ensure_ascii=False))

    try:
        logger.info("🚀 Calling get_asset_frequency directly")
        req = AssetFrequencyRequest(**clean_payload)
        result = get_asset_frequency(req)
        logger.info("✅ Asset Frequency data successfully processed")
        return json.dumps(result)
    except HTTPException as e:
        logger.error("❌ Asset Frequency API error: %s", e.detail)
        return f"❌ API Error: {e.detail}"
    except Exception as e:
        logger.error(f"❌ Asset Frequency tool error: {e}", exc_info=True)
        return f"Error calling asset_frequency: {str(e)}"
