import json
from fastapi import HTTPException
from app.api.models.schemas import FloorRequest
from app.tools.tool_utils import getTime, logger, signature_from_model
from app.api.routes.floor import get_floor

_ALLOWED_FILTERS = set(FloorRequest.model_fields)


def FLOOR(
    user_name=None,
    user_id=None,
    keyword=None,
    date_from=None,
    date_to=None,
    limit=None,
    offset=None,
    is_aggregate=False,
    group_by_columns=None,
    aggregate_function=None,
    **filters,
) -> str:
    if not user_name:
        logger.error("❌ FLOOR called without user_name")
        return "Error: user_name is required. It is set from the authenticated request."

    logger.info(f"📦 FLOOR TOOL TRIGGERED for user_name: {user_name}")

    resolved_date_from, resolved_date_to = getTime(date_from, date_to)

    unknown = {k for k in filters if k not in _ALLOWED_FILTERS}
    if unknown:
        logger.warning("⚠️ [FLOOR] Ignoring keys not on FloorRequest: %s", unknown)
    payload = {k: v for k, v in filters.items() if k in _ALLOWED_FILTERS and v is not None}

    payload.update({
        "user_name": user_name,
        "user_id": user_id,
        "keyword": keyword,
        "date_from": resolved_date_from,
        "date_to": resolved_date_to,
        "limit": limit,
        "offset": 0,
        "is_aggregate": is_aggregate,
        "group_by_columns": group_by_columns,
        "aggregate_function": aggregate_function,
    })

    clean_payload = {k: v for k, v in payload.items() if v is not None}
    clean_payload.setdefault("offset", 0)
    if is_aggregate:
        logger.info("📊 AGGREGATE MODE | group_by=%s | function=%s", group_by_columns, aggregate_function)

    logger.info("📋 [FLOOR PAYLOAD FROM AI]:\n%s", json.dumps(clean_payload, indent=2, default=str, ensure_ascii=False))

    try:
        logger.info("🚀 Calling get_floor directly")
        req = FloorRequest(**clean_payload)
        result = get_floor(req)
        logger.info("✅ Floor data successfully processed")
        return json.dumps(result)
    except HTTPException as e:
        logger.error("❌ Floor API error: %s", e.detail)
        return f"❌ API Error: {e.detail}"
    except Exception as e:
        logger.error(f"❌ Floor tool error: {e}", exc_info=True)
        return f"Error calling floor: {str(e)}"


FLOOR.__signature__ = signature_from_model(FloorRequest)
