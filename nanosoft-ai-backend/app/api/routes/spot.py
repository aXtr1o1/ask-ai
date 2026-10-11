"""
Spot Route — full field coverage, no p_id, named-param SQL calls.
"""
from fastapi import APIRouter, HTTPException
import logging
import json

from app.api.models.schemas import SpotRequest
from app.api.database.postgres_client import get_db_cursor
from .query_search_fallback import (
    SPOT_TEXT_FILTER_FIELDS,
    apply_limit_offset,
    enrich_with_search_fallback,
    merge_format_response,
)
from app.services.tool_payload_validator import validate_aggregate_request

router = APIRouter()
logger = logging.getLogger("spot_route")
logger.setLevel(logging.INFO)


def format_response(data):
    out = merge_format_response(data)
    logger.info(
        "📊 format_response | p_list_length=%s | p_count=%s",
        len(out.get("p_list", [])),
        out.get("p_count", 0),
    )
    return out


def _call_sp_spot_query(req: SpotRequest) -> dict:
    with get_db_cursor() as cursor:
        cursor.execute(
            """
            SELECT sp_spot_query(
                p_user_name       => %(user_name)s,
                p_user_id         => %(user_id)s,
                p_spot_id_pk      => %(spot_id_pk)s,
                p_spot_code       => %(spot_code)s,
                p_spot_name       => %(spot_name)s,
                p_spot_no         => %(spot_no)s,
                p_spot_latitude   => %(spot_latitude)s,
                p_spot_longitude  => %(spot_longitude)s,
                p_spot_area       => %(spot_area)s,
                p_spot_radius     => %(spot_radius)s,
                p_spot_ref_no     => %(spot_ref_no)s,
                p_spot_type_id    => %(spot_type_id)s,
                p_spot_type_code  => %(spot_type_code)s,
                p_spot_type_name  => %(spot_type_name)s,
                p_locality_id     => %(locality_id)s,
                p_locality_code   => %(locality_code)s,
                p_locality_name   => %(locality_name)s,
                p_building_id     => %(building_id)s,
                p_building_code   => %(building_code)s,
                p_building_name   => %(building_name)s,
                p_floor_id        => %(floor_id)s,
                p_floor_code      => %(floor_code)s,
                p_floor_name      => %(floor_name)s,
                p_ass_wing_id     => %(ass_wing_id)s,
                p_ass_wing_code   => %(ass_wing_code)s,
                p_ass_wing_name   => %(ass_wing_name)s,
                p_emp_grade_id    => %(emp_grade_id)s,
                p_created_user_id => %(created_user_id)s,
                p_created_ttm     => %(created_ttm)s,
                p_updated_ttm     => %(updated_ttm)s,
                p_is_occupany     => %(is_occupied)s,
                p_is_non_contract => %(is_non_contract)s,
                p_is_parking      => %(is_parking)s,
                p_is_allocated    => %(is_allocated)s,
                p_is_default      => %(is_default)s,
                p_is_draft        => %(is_draft)s,
                p_is_active       => %(is_active)s,
                p_dele_stat       => %(dele_stat)s,
                p_keyword         => %(keyword)s,
                p_date_from       => %(date_from)s,
                p_date_to         => %(date_to)s,
                p_limit           => %(limit)s,
                p_offset          => %(offset)s
            )
            """,
            req.model_dump(),
        )
        row = cursor.fetchone()
    raw = row[0] if row else {}
    if isinstance(raw, str):
        raw = json.loads(raw)
    return format_response(raw)


def _call_sp_spot_aggregate(req: SpotRequest) -> dict:
    with get_db_cursor() as cursor:
        group_by_str = ",".join(req.group_by_columns) if req.group_by_columns else None
        agg_function = req.aggregate_function or "COUNT"
        logger.info(
            "📊 [GET-SPOT] Aggregate | user_name=%s | group_by=%s | function=%s",
            req.user_name, group_by_str, agg_function,
        )
        cursor.execute(
            """
            SELECT sp_spot_aggregate(
                p_user_name          => %(user_name)s,
                p_user_id            => %(user_id)s,
                p_is_active          => %(is_active)s,
                p_is_occupany        => %(is_occupied)s,
                p_is_parking         => %(is_parking)s,
                p_is_allocated       => %(is_allocated)s,
                p_is_non_contract    => %(is_non_contract)s,
                p_date_from          => %(date_from)s,
                p_date_to            => %(date_to)s,
                p_group_by_columns   => %(group_by_columns)s,
                p_aggregate_function => %(aggregate_function)s
            )
            """,
            {
                "user_name":          req.user_name,
                "user_id":            req.user_id,
                "is_active":          req.is_active,
                "is_occupied":        req.is_occupied,
                "is_parking":         req.is_parking,
                "is_allocated":       req.is_allocated,
                "is_non_contract":    req.is_non_contract,
                "date_from":          req.date_from,
                "date_to":            req.date_to,
                "group_by_columns":   group_by_str,
                "aggregate_function": agg_function,
            },
        )
        row = cursor.fetchone()
    raw = row[0] if row else {}
    if isinstance(raw, str):
        raw = json.loads(raw)
    return format_response(raw)


@router.post("/get-spot")
def get_spot(req: SpotRequest):
    logger.info(
        "📦 [GET-SPOT] Incoming | user_name=%s | limit=%s | offset=%s | is_aggregate=%s",
        req.user_name, req.limit, req.offset, req.is_aggregate,
    )
    logger.debug("[GET-SPOT] Full payload: %s", req.model_dump())

    if req.is_aggregate:
        try:
            validate_aggregate_request(True, req.group_by_columns)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        logger.info("📊 [GET-SPOT] AGGREGATE MODE detected → calling sp_spot_aggregate")
        try:
            formatted = _call_sp_spot_aggregate(req)
            logger.info("✅ [GET-SPOT] Aggregate result | count=%s", formatted["p_count"])
            return formatted
        except Exception as e:
            err_msg = str(e)
            logger.error("[GET-SPOT] Aggregate RPC failed | error=%s", err_msg, exc_info=True)
            raise HTTPException(status_code=500, detail=err_msg)

    logger.info("[GET-SPOT] Calling sp_spot_query")
    try:
        formatted = enrich_with_search_fallback(
            req,
            _call_sp_spot_query(req),
            text_filter_fields=SPOT_TEXT_FILTER_FIELDS,
            call_query=_call_sp_spot_query,
            log_prefix="[GET-SPOT]",
            logger=logger,
            sp_label="sp_spot_query",
        )
        formatted = apply_limit_offset(formatted, req)
        p_list = formatted.get("p_list", [])
        if p_list:
            sample = [r.get("SpotIDPK") or r.get("SpotName") or str(r)[:50] for r in p_list[:3]]
            logger.info(
                "[GET-SPOT] Fetched | count=%s | sample=%s",
                formatted["p_count"], sample,
            )
        else:
            logger.info("[GET-SPOT] Success | count=0")
        return formatted
    except Exception as e:
        err_msg = str(e)
        logger.error("[GET-SPOT] RPC failed | error=%s", err_msg, exc_info=True)
        raise HTTPException(status_code=500, detail=err_msg)