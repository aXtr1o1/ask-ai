"""
Sub Component Route
"""
from fastapi import APIRouter, HTTPException
import logging
import json

from app.api.models.schemas import SubComponentRequest
from app.api.database.postgres_client import get_db_cursor
from .query_search_fallback import (
    SUB_COMPONENT_TEXT_FILTER_FIELDS,
    apply_limit_offset,
    enrich_with_search_fallback,
    merge_format_response,
)
from app.services.tool_payload_validator import validate_aggregate_request

router = APIRouter()

logger = logging.getLogger("sub_component_route")
logger.setLevel(logging.INFO)


def format_response(data):
    out = merge_format_response(data)
    logger.info(
        "📊 format_response | p_list_length=%s | p_count=%s",
        len(out.get("p_list", [])),
        out.get("p_count", 0),
    )
    return out


def _call_sp_subcomponent_query(req: SubComponentRequest) -> dict:
    with get_db_cursor() as cursor:
        cursor.callproc("sp_subcomponent_query", [
            req.user_name,
            req.user_id,
            req.sub_component_idpk,
            req.sub_component_code,
            req.sub_tag_no,
            req.sub_component_name,
            req.sub_asset_bar_code,
            req.serial_no,
            req.tech_spech_name,
            req.is_enable_ppm,
            req.is_enable_bdm,
            req.is_enable_bms,
            req.is_enable_dsm,
            req.is_house_keeping,
            req.barcode_stat,
            req.asset_sub_serial_no,
            req.installed_date,
            req.sub_component_purchase_date,
            req.life_in_year,
            req.is_scraped,
            req.scrap_date,
            req.scrap_value,
            req.longitude,
            req.latitude,
            req.is_snagged,
            req.snagged_remarks,
            req.grn_no,
            req.order_key,
            req.is_draft,
            req.bms_key,
            req.remarks,
            req.asset_id,
            req.locality_id,
            req.discipline_id,
            req.division_id,
            req.building_id,
            req.spot_id,
            req.floor_id,
            req.service_area_id,
            req.make_id,
            req.model_id,
            req.trade_group_id,
            req.is_active,
            req.dele_stat,
            req.created_user_id,
            req.equipment_name,
            req.equipment_ref_no,
            req.asset_barcode,
            req.asset_tag_no,
            req.locality_code,
            req.locality_name,
            req.discipline_code,
            req.discipline_name,
            req.division_code,
            req.division_name,
            req.building_code,
            req.building_name,
            req.spot_code,
            req.spot_name,
            req.floor_code,
            req.floor_name,
            req.service_area_code,
            req.service_area_name,
            req.make_code,
            req.make_name,
            req.model_code,
            req.model_name,
            req.trade_group_code,
            req.trade_group_name,
            req.keyword,
            req.date_from,
            req.date_to,
            req.limit,
            req.offset,
        ])
        row = cursor.fetchone()
    raw = row[0] if row else {}
    if isinstance(raw, str):
        raw = json.loads(raw)
    return format_response(raw)


@router.post("/get-sub-component")
def get_sub_component(req: SubComponentRequest):
    logger.info(
        "📦 [GET-SUB-COMPONENT] Incoming | user_name=%s | limit=%s | offset=%s",
        req.user_name, req.limit, req.offset
    )

    if getattr(req, "is_aggregate", False):
        try:
            validate_aggregate_request(True, req.group_by_columns)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        logger.info("📊 [GET-SUB-COMPONENT] AGGREGATE MODE → calling sp_subcomponent_aggregate")
        try:
            with get_db_cursor() as cursor:
                group_by_str = ",".join(req.group_by_columns) if req.group_by_columns else None
                agg_function = req.aggregate_function or "COUNT"
                cursor.callproc("sp_subcomponent_aggregate", [
                    req.user_name,
                    req.user_id,
                    req.sub_component_idpk,
                    req.sub_component_code,
                    req.sub_tag_no,
                    req.sub_component_name,
                    req.sub_asset_bar_code,
                    req.serial_no,
                    req.tech_spech_name,
                    req.is_enable_ppm,
                    req.is_enable_bdm,
                    req.is_enable_bms,
                    req.is_enable_dsm,
                    req.is_house_keeping,
                    req.barcode_stat,
                    req.asset_sub_serial_no,
                    req.installed_date,
                    req.sub_component_purchase_date,
                    req.life_in_year,
                    req.is_scraped,
                    req.scrap_date,
                    req.scrap_value,
                    req.longitude,
                    req.latitude,
                    req.is_snagged,
                    req.snagged_remarks,
                    req.grn_no,
                    req.order_key,
                    req.is_draft,
                    req.bms_key,
                    req.remarks,
                    req.asset_id,
                    req.locality_id,
                    req.discipline_id,
                    req.division_id,
                    req.building_id,
                    req.spot_id,
                    req.floor_id,
                    req.service_area_id,
                    req.make_id,
                    req.model_id,
                    req.trade_group_id,
                    req.is_active,
                    req.dele_stat,
                    req.created_user_id,
                    req.equipment_name,
                    req.equipment_ref_no,
                    req.asset_barcode,
                    req.asset_tag_no,
                    req.locality_code,
                    req.locality_name,
                    req.discipline_code,
                    req.discipline_name,
                    req.division_code,
                    req.division_name,
                    req.building_code,
                    req.building_name,
                    req.spot_code,
                    req.spot_name,
                    req.floor_code,
                    req.floor_name,
                    req.service_area_code,
                    req.service_area_name,
                    req.make_code,
                    req.make_name,
                    req.model_code,
                    req.model_name,
                    req.trade_group_code,
                    req.trade_group_name,
                    req.date_from,
                    req.date_to,
                    group_by_str,
                    agg_function,
                ])
                row = cursor.fetchone()
            raw = row[0] if row else {}
            if isinstance(raw, str):
                raw = json.loads(raw)
            formatted = format_response(raw)
            logger.info("✅ [GET-SUB-COMPONENT] Aggregate result | count=%s", formatted["p_count"])
            return formatted
        except Exception as e:
            err_msg = str(e)
            logger.error("[GET-SUB-COMPONENT] Aggregate RPC failed | error=%s", err_msg, exc_info=True)
            raise HTTPException(status_code=500, detail=err_msg)

    logger.info("[GET-SUB-COMPONENT] Calling sp_subcomponent_query")
    try:
        formatted = enrich_with_search_fallback(
            req,
            _call_sp_subcomponent_query(req),
            text_filter_fields=SUB_COMPONENT_TEXT_FILTER_FIELDS,
            call_query=_call_sp_subcomponent_query,
            log_prefix="[GET-SUB-COMPONENT]",
            logger=logger,
            sp_label="sp_subcomponent_query",
        )
        formatted = apply_limit_offset(formatted, req)
        logger.info("[GET-SUB-COMPONENT] Fetched | count=%s", formatted["p_count"])
        return formatted

    except Exception as e:
        err_msg = str(e)
        logger.error("[GET-SUB-COMPONENT] RPC failed | error=%s", err_msg, exc_info=True)
        raise HTTPException(status_code=500, detail=err_msg)
