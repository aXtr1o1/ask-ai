"""
Location Route — full field coverage, no p_id, named-param SQL calls.
"""
from fastapi import APIRouter, HTTPException
import logging
import json

from app.api.models.schemas import LocationRequest
from app.api.database.postgres_client import get_db_cursor
from .query_search_fallback import (
    LOCATION_TEXT_FILTER_FIELDS,
    apply_limit_offset,
    enrich_with_search_fallback,
    merge_format_response,
)
from app.services.tool_payload_validator import validate_aggregate_request

router = APIRouter()
logger = logging.getLogger("location_route")
logger.setLevel(logging.INFO)


def format_response(data):
    out = merge_format_response(data)
    logger.info(
        "📊 format_response | p_list_length=%s | p_count=%s",
        len(out.get("p_list", [])),
        out.get("p_count", 0),
    )
    return out


def _call_sp_location_query(req: LocationRequest) -> dict:
    with get_db_cursor() as cursor:
        cursor.execute(
            """
            SELECT sp_location_query(
                p_user_name                => %(user_name)s,
                p_user_id                  => %(user_id)s,
                p_locality_id_pk           => %(locality_id_pk)s,
                p_locality_code            => %(locality_code)s,
                p_locality_name            => %(locality_name)s,
                p_loc_address1             => %(loc_address1)s,
                p_loc_address2             => %(loc_address2)s,
                p_loc_address3             => %(loc_address3)s,
                p_locality_latitude        => %(locality_latitude)s,
                p_locality_longitude       => %(locality_longitude)s,
                p_field_radius             => %(field_radius)s,
                p_locality_group_id        => %(locality_group_id)s,
                p_locality_group_code      => %(locality_group_code)s,
                p_locality_group_name      => %(locality_group_name)s,
                p_city_id                  => %(city_id)s,
                p_city_code                => %(city_code)s,
                p_city_name                => %(city_name)s,
                p_admin_locality_type_id   => %(admin_locality_type_id)s,
                p_admin_locality_type_code => %(admin_locality_type_code)s,
                p_admin_locality_type_name => %(admin_locality_type_name)s,
                p_created_user_id          => %(created_user_id)s,
                p_created_ttm              => %(created_ttm)s,
                p_updated_ttm              => %(updated_ttm)s,
                p_is_portal_display        => %(is_portal_display)s,
                p_is_non_contract          => %(is_non_contract)s,
                p_is_default               => %(is_default)s,
                p_is_draft                 => %(is_draft)s,
                p_is_active                => %(is_active)s,
                p_dele_stat                => %(dele_stat)s,
                p_keyword                  => %(keyword)s,
                p_date_from                => %(date_from)s,
                p_date_to                  => %(date_to)s,
                p_limit                    => %(limit)s,
                p_offset                   => %(offset)s
            )
            """,
            req.model_dump(),
        )
        row = cursor.fetchone()
    raw = row[0] if row else {}
    if isinstance(raw, str):
        raw = json.loads(raw)
    return format_response(raw)


def _call_sp_location_aggregate(req: LocationRequest) -> dict:
    with get_db_cursor() as cursor:
        group_by_str = ",".join(req.group_by_columns) if req.group_by_columns else None
        agg_function = req.aggregate_function or "COUNT"
        logger.info(
            "📊 [GET-LOCATION] Aggregate | user_name=%s | group_by=%s | function=%s",
            req.user_name, group_by_str, agg_function,
        )
        cursor.execute(
            """
            SELECT sp_location_aggregate(
                p_user_name          => %(user_name)s,
                p_user_id            => %(user_id)s,
                p_is_active          => %(is_active)s,
                p_is_non_contract    => %(is_non_contract)s,
                p_is_portal_display  => %(is_portal_display)s,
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
                "is_non_contract":    req.is_non_contract,
                "is_portal_display":  req.is_portal_display,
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


@router.post("/get-location")
def get_location(req: LocationRequest):
    logger.info(
        "📦 [GET-LOCATION] Incoming | user_name=%s | limit=%s | offset=%s | is_aggregate=%s",
        req.user_name, req.limit, req.offset, req.is_aggregate,
    )
    logger.debug("[GET-LOCATION] Full payload: %s", req.model_dump())

    if req.is_aggregate:
        try:
            validate_aggregate_request(True, req.group_by_columns)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        logger.info("📊 [GET-LOCATION] AGGREGATE MODE detected → calling sp_location_aggregate")
        try:
            formatted = _call_sp_location_aggregate(req)
            logger.info("✅ [GET-LOCATION] Aggregate result | count=%s", formatted["p_count"])
            return formatted
        except Exception as e:
            err_msg = str(e)
            logger.error("[GET-LOCATION] Aggregate RPC failed | error=%s", err_msg, exc_info=True)
            raise HTTPException(status_code=500, detail=err_msg)

    logger.info("[GET-LOCATION] Calling sp_location_query")
    try:
        formatted = enrich_with_search_fallback(
            req,
            _call_sp_location_query(req),
            text_filter_fields=LOCATION_TEXT_FILTER_FIELDS,
            call_query=_call_sp_location_query,
            log_prefix="[GET-LOCATION]",
            logger=logger,
            sp_label="sp_location_query",
        )
        formatted = apply_limit_offset(formatted, req)
        p_list = formatted.get("p_list", [])
        if p_list:
            sample = [r.get("LocalityIDPK") or r.get("LocalityName") or str(r)[:50] for r in p_list[:3]]
            logger.info(
                "[GET-LOCATION] Fetched | count=%s | sample=%s",
                formatted["p_count"], sample,
            )
        else:
            logger.info("[GET-LOCATION] Success | count=0")
        return formatted
    except Exception as e:
        err_msg = str(e)
        logger.error("[GET-LOCATION] RPC failed | error=%s", err_msg, exc_info=True)
        raise HTTPException(status_code=500, detail=err_msg)