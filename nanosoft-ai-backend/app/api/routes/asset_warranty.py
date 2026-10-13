"""
Asset Warranty Route
"""
from fastapi import APIRouter, HTTPException
import logging
import json

from app.api.models.schemas import AssetWarrantyRequest
from app.api.database.postgres_client import get_db_cursor
from .query_search_fallback import (
    ASSET_WARRANTY_TEXT_FILTER_FIELDS,
    apply_limit_offset,
    enrich_with_search_fallback,
    merge_format_response,
)
from app.services.tool_payload_validator import validate_aggregate_request

router = APIRouter()

logger = logging.getLogger("asset_warranty_route")
logger.setLevel(logging.INFO)


def format_response(data):
    out = merge_format_response(data)
    logger.info(
        "📊 format_response | p_list_length=%s | p_count=%s",
        len(out.get("p_list", [])),
        out.get("p_count", 0),
    )
    return out


def _call_sp_asset_warranty_query(req: AssetWarrantyRequest) -> dict:
    with get_db_cursor() as cursor:
        cursor.callproc("sp_assetwarranty_query", [
            req.user_name,
            req.user_id,
            req.asset_warranty_idpk,
            req.asset_warranty_code,
            req.asset_tag_no,
            req.asset_barcode,
            req.equipment_name,
            req.equipment_ref_no,
            req.sub_component_name,
            req.purchase_date,
            req.expiry_date,
            req.no_of_yrs_warr,
            req.remaining_period,
            req.warranty_notes,
            req.remarks,
            req.asset_id,
            req.sub_component_id,
            req.created_user_id,
            req.is_warranty_status,
            req.is_warranty_p1,
            req.is_default,
            req.is_draft,
            req.is_active,
            req.dele_stat,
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


@router.post("/get-asset-warranty")
def get_asset_warranty(req: AssetWarrantyRequest):
    logger.info(
        "📦 [GET-ASSET-WARRANTY] Incoming | user_name=%s | limit=%s | offset=%s",
        req.user_name, req.limit, req.offset
    )

    if getattr(req, "is_aggregate", False):
        try:
            validate_aggregate_request(True, req.group_by_columns)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        logger.info("📊 [GET-ASSET-WARRANTY] AGGREGATE MODE → calling sp_assetwarranty_aggregate")
        try:
            with get_db_cursor() as cursor:
                group_by_str = ",".join(req.group_by_columns) if req.group_by_columns else None
                agg_function = req.aggregate_function or "COUNT"
                cursor.callproc("sp_assetwarranty_aggregate", [
                    req.user_name,
                    req.user_id,
                    req.asset_warranty_code,
                    req.asset_tag_no,
                    req.asset_barcode,
                    req.equipment_name,
                    req.equipment_ref_no,
                    req.sub_component_name,
                    req.asset_id,
                    req.sub_component_id,
                    req.is_warranty_status,
                    req.is_warranty_p1,
                    req.is_default,
                    req.is_draft,
                    req.is_active,
                    req.dele_stat,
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
            logger.info("✅ [GET-ASSET-WARRANTY] Aggregate result | count=%s", formatted["p_count"])
            return formatted
        except Exception as e:
            err_msg = str(e)
            logger.error("[GET-ASSET-WARRANTY] Aggregate RPC failed | error=%s", err_msg, exc_info=True)
            raise HTTPException(status_code=500, detail=err_msg)

    logger.info("[GET-ASSET-WARRANTY] Calling sp_assetwarranty_query")
    try:
        formatted = enrich_with_search_fallback(
            req,
            _call_sp_asset_warranty_query(req),
            text_filter_fields=ASSET_WARRANTY_TEXT_FILTER_FIELDS,
            call_query=_call_sp_asset_warranty_query,
            log_prefix="[GET-ASSET-WARRANTY]",
            logger=logger,
            sp_label="sp_assetwarranty_query",
        )
        formatted = apply_limit_offset(formatted, req)
        logger.info("[GET-ASSET-WARRANTY] Fetched | count=%s", formatted["p_count"])
        return formatted

    except Exception as e:
        err_msg = str(e)
        logger.error("[GET-ASSET-WARRANTY] RPC failed | error=%s", err_msg, exc_info=True)
        raise HTTPException(status_code=500, detail=err_msg)
