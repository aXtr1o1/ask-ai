"""
Building Route — full field coverage, no p_id, named-param SQL calls.
"""
from fastapi import APIRouter, HTTPException
import logging
import json

from app.api.models.schemas import BuildingRequest
from app.api.database.postgres_client import get_db_cursor
from .query_search_fallback import (
    BUILDING_TEXT_FILTER_FIELDS,
    apply_limit_offset,
    enrich_with_search_fallback,
    merge_format_response,
)
from app.services.tool_payload_validator import validate_aggregate_request

router = APIRouter()
logger = logging.getLogger("building_route")
logger.setLevel(logging.INFO)


def format_response(data):
    out = merge_format_response(data)
    logger.info(
        "📊 format_response | p_list_length=%s | p_count=%s",
        len(out.get("p_list", [])),
        out.get("p_count", 0),
    )
    return out


def _call_sp_building_query(req: BuildingRequest) -> dict:
    with get_db_cursor() as cursor:
        cursor.execute(
            """
            SELECT sp_building_query(
                p_user_name               => %(user_name)s,
                p_user_id                 => %(user_id)s,
                p_building_id_pk          => %(building_id_pk)s,
                p_building_code           => %(building_code)s,
                p_building_name           => %(building_name)s,
                p_building_no             => %(building_no)s,
                p_building_latitude       => %(building_latitude)s,
                p_buliding_longitude      => %(buliding_longitude)s,
                p_permit_no               => %(permit_no)s,
                p_makani_no               => %(makani_no)s,
                p_bup_area                => %(bup_area)s,
                p_leaseable_area          => %(leaseable_area)s,
                p_field_radius            => %(field_radius)s,
                p_building_area           => %(building_area)s,
                p_no_of_floors            => %(no_of_floors)s,
                p_no_of_spots             => %(no_of_spots)s,
                p_no_of_units             => %(no_of_units)s,
                p_no_of_parkings          => %(no_of_parkings)s,
                p_bui_plot_no             => %(bui_plot_no)s,
                p_locality_id             => %(locality_id)s,
                p_locality_code           => %(locality_code)s,
                p_locality_name           => %(locality_name)s,
                p_ass_building_type_id    => %(ass_building_type_id)s,
                p_ass_building_type_code  => %(ass_building_type_code)s,
                p_ass_building_type_name  => %(ass_building_type_name)s,
                p_fin_ledger_id           => %(fin_ledger_id)s,
                p_ledger_code             => %(ledger_code)s,
                p_ledger_name             => %(ledger_name)s,
                p_employee_id             => %(employee_id)s,
                p_employee_code           => %(employee_code)s,
                p_first_name              => %(first_name)s,
                p_last_name               => %(last_name)s,
                p_emp_contact_no1         => %(emp_contact_no1)s,
                p_emp_email_official      => %(emp_email_official)s,
                p_employee_id1            => %(employee_id1)s,
                p_employee_code1          => %(employee_code1)s,
                p_first_name1             => %(first_name1)s,
                p_last_name1              => %(last_name1)s,
                p_emp_contact_no11        => %(emp_contact_no11)s,
                p_emp_email_official1     => %(emp_email_official1)s,
                p_created_user_id         => %(created_user_id)s,
                p_created_ttm             => %(created_ttm)s,
                p_updated_ttm             => %(updated_ttm)s,
                p_is_non_contract         => %(is_non_contract)s,
                p_is_draft                => %(is_draft)s,
                p_is_default              => %(is_default)s,
                p_is_active               => %(is_active)s,
                p_dele_stat               => %(dele_stat)s,
                p_keyword                 => %(keyword)s,
                p_date_from               => %(date_from)s,
                p_date_to                 => %(date_to)s,
                p_limit                   => %(limit)s,
                p_offset                  => %(offset)s
            )
            """,
            req.model_dump(),
        )
        row = cursor.fetchone()
    raw = row[0] if row else {}
    if isinstance(raw, str):
        raw = json.loads(raw)
    return format_response(raw)


def _call_sp_building_aggregate(req: BuildingRequest) -> dict:
    with get_db_cursor() as cursor:
        group_by_str = ",".join(req.group_by_columns) if req.group_by_columns else None
        agg_function = req.aggregate_function or "COUNT"
        logger.info(
            "📊 [GET-BUILDING] Aggregate | user_name=%s | group_by=%s | function=%s",
            req.user_name, group_by_str, agg_function,
        )
        cursor.execute(
            """
            SELECT sp_building_aggregate(
                p_user_name          => %(user_name)s,
                p_user_id            => %(user_id)s,
                p_is_active          => %(is_active)s,
                p_is_non_contract    => %(is_non_contract)s,
                p_is_draft           => %(is_draft)s,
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
                "is_draft":           req.is_draft,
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


@router.post("/get-building")
def get_building(req: BuildingRequest):
    logger.info(
        "📦 [GET-BUILDING] Incoming | user_name=%s | limit=%s | offset=%s | is_aggregate=%s",
        req.user_name, req.limit, req.offset, req.is_aggregate,
    )
    logger.debug("[GET-BUILDING] Full payload: %s", req.model_dump())

    if req.is_aggregate:
        try:
            validate_aggregate_request(True, req.group_by_columns)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        logger.info("📊 [GET-BUILDING] AGGREGATE MODE detected → calling sp_building_aggregate")
        try:
            formatted = _call_sp_building_aggregate(req)
            logger.info("✅ [GET-BUILDING] Aggregate result | count=%s", formatted["p_count"])
            return formatted
        except Exception as e:
            err_msg = str(e)
            logger.error("[GET-BUILDING] Aggregate RPC failed | error=%s", err_msg, exc_info=True)
            raise HTTPException(status_code=500, detail=err_msg)

    logger.info("[GET-BUILDING] Calling sp_building_query")
    try:
        formatted = enrich_with_search_fallback(
            req,
            _call_sp_building_query(req),
            text_filter_fields=BUILDING_TEXT_FILTER_FIELDS,
            call_query=_call_sp_building_query,
            log_prefix="[GET-BUILDING]",
            logger=logger,
            sp_label="sp_building_query",
        )
        formatted = apply_limit_offset(formatted, req)
        p_list = formatted.get("p_list", [])
        if p_list:
            sample = [r.get("BuildingIDPK") or r.get("BuildingName") or str(r)[:50] for r in p_list[:3]]
            logger.info(
                "[GET-BUILDING] Fetched | count=%s | sample=%s",
                formatted["p_count"], sample,
            )
        else:
            logger.info("[GET-BUILDING] Success | count=0")
        return formatted
    except Exception as e:
        err_msg = str(e)
        logger.error("[GET-BUILDING] RPC failed | error=%s", err_msg, exc_info=True)
        raise HTTPException(status_code=500, detail=err_msg)