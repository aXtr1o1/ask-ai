"""
Asset Spare Parts Route
"""
from fastapi import APIRouter, HTTPException
import logging
import json

from app.api.models.schemas import AssetSparePartsRequest
from app.api.database.postgres_client import get_db_cursor
from .query_search_fallback import (
    ASSET_SPARE_PARTS_TEXT_FILTER_FIELDS,
    apply_limit_offset,
    enrich_with_search_fallback,
    merge_format_response,
)
from app.services.tool_payload_validator import validate_aggregate_request

router = APIRouter()

logger = logging.getLogger("asset_spare_parts_route")
logger.setLevel(logging.INFO)


def format_response(data):
    out = merge_format_response(data)
    logger.info(
        "📊 format_response | p_list_length=%s | p_count=%s",
        len(out.get("p_list", [])),
        out.get("p_count", 0),
    )
    return out


def _call_sp_asset_spare_parts_query(req: AssetSparePartsRequest) -> dict:
    with get_db_cursor() as cursor:
        cursor.callproc("sp_assetspareparts_query", [
            req.user_name,
            req.user_id,
            req.ass_spare_parts_idpk,
            req.ass_spare_parts_code,
            req.ass_material_code,
            req.ass_material_name,
            req.ass_qty,
            req.ass_split_qty,
            req.is_default,
            req.is_draft,
            req.remarks,
            req.asset_id,
            req.ass_spare_parts_group_id,
            req.material_id,
            req.is_active,
            req.dele_stat,
            req.created_user_id,
            req.equipment_name,
            req.equipment_ref_no,
            req.asset_barcode,
            req.asset_tag_no,
            req.ass_spare_parts_group_code,
            req.spare_part_group_name,
            req.uom_name,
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


@router.post("/get-asset-spare-parts")
def get_asset_spare_parts(req: AssetSparePartsRequest):
    logger.info(
        "📦 [GET-ASSET-SPARE-PARTS] Incoming | user_name=%s | limit=%s | offset=%s",
        req.user_name, req.limit, req.offset
    )

    if getattr(req, "is_aggregate", False):
        try:
            validate_aggregate_request(True, req.group_by_columns)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        logger.info("📊 [GET-ASSET-SPARE-PARTS] AGGREGATE MODE → calling sp_assetspareparts_aggregate")
        try:
            with get_db_cursor() as cursor:
                group_by_str = ",".join(req.group_by_columns) if req.group_by_columns else None
                agg_function = req.aggregate_function or "COUNT"
                cursor.callproc("sp_assetspareparts_aggregate", [
                    req.user_name,
                    req.user_id,
                    req.ass_spare_parts_idpk,
                    req.ass_spare_parts_code,
                    req.ass_material_code,
                    req.ass_material_name,
                    req.ass_qty,
                    req.ass_split_qty,
                    req.is_default,
                    req.is_draft,
                    req.remarks,
                    req.asset_id,
                    req.ass_spare_parts_group_id,
                    req.material_id,
                    req.is_active,
                    req.dele_stat,
                    req.created_user_id,
                    req.equipment_name,
                    req.equipment_ref_no,
                    req.asset_barcode,
                    req.asset_tag_no,
                    req.ass_spare_parts_group_code,
                    req.spare_part_group_name,
                    req.uom_name,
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
            logger.info("✅ [GET-ASSET-SPARE-PARTS] Aggregate result | count=%s", formatted["p_count"])
            return formatted
        except Exception as e:
            err_msg = str(e)
            logger.error("[GET-ASSET-SPARE-PARTS] Aggregate RPC failed | error=%s", err_msg, exc_info=True)
            raise HTTPException(status_code=500, detail=err_msg)

    logger.info("[GET-ASSET-SPARE-PARTS] Calling sp_assetspareparts_query")
    try:
        formatted = enrich_with_search_fallback(
            req,
            _call_sp_asset_spare_parts_query(req),
            text_filter_fields=ASSET_SPARE_PARTS_TEXT_FILTER_FIELDS,
            call_query=_call_sp_asset_spare_parts_query,
            log_prefix="[GET-ASSET-SPARE-PARTS]",
            logger=logger,
            sp_label="sp_assetspareparts_query",
        )
        formatted = apply_limit_offset(formatted, req)
        logger.info("[GET-ASSET-SPARE-PARTS] Fetched | count=%s", formatted["p_count"])
        return formatted

    except Exception as e:
        err_msg = str(e)
        logger.error("[GET-ASSET-SPARE-PARTS] RPC failed | error=%s", err_msg, exc_info=True)
        raise HTTPException(status_code=500, detail=err_msg)
