"""
Asset Frequency Route
"""
from fastapi import APIRouter, HTTPException
import logging
import json

from app.api.models.schemas import AssetFrequencyRequest
from app.api.database.postgres_client import get_db_cursor
from .query_search_fallback import (
    ASSET_FREQUENCY_TEXT_FILTER_FIELDS,
    apply_limit_offset,
    enrich_with_search_fallback,
    merge_format_response,
)
from app.services.tool_payload_validator import validate_aggregate_request

router = APIRouter()

logger = logging.getLogger("asset_frequency_route")
logger.setLevel(logging.INFO)


def format_response(data):
    out = merge_format_response(data)
    logger.info(
        "📊 format_response | p_list_length=%s | p_count=%s",
        len(out.get("p_list", [])),
        out.get("p_count", 0),
    )
    return out


def _call_sp_asset_frequency_query(req: AssetFrequencyRequest) -> dict:
    with get_db_cursor() as cursor:
        cursor.callproc("sp_assetfrequency_query", [
            req.user_name,
            req.user_id,
            req.asset_freq_idpk,
            req.asset_freq_code,
            req.asset_freq_narration,
            req.is_draft,
            req.remarks,
            req.asset_id,
            req.fm_frequency_id,
            req.is_active,
            req.dele_stat,
            req.created_user_id,
            req.equipment_name,
            req.equipment_ref_no,
            req.asset_barcode,
            req.asset_tag_no,
            req.fm_frequency_code,
            req.fm_frequency_name,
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


@router.post("/get-asset-frequency")
def get_asset_frequency(req: AssetFrequencyRequest):
    logger.info(
        "📦 [GET-ASSET-FREQUENCY] Incoming | user_name=%s | limit=%s | offset=%s",
        req.user_name, req.limit, req.offset
    )

    if getattr(req, "is_aggregate", False):
        try:
            validate_aggregate_request(True, req.group_by_columns)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        logger.info("📊 [GET-ASSET-FREQUENCY] AGGREGATE MODE → calling sp_assetfrequency_aggregate")
        try:
            with get_db_cursor() as cursor:
                group_by_str = ",".join(req.group_by_columns) if req.group_by_columns else None
                agg_function = req.aggregate_function or "COUNT"
                cursor.callproc("sp_assetfrequency_aggregate", [
                    req.user_name,
                    req.user_id,
                    req.asset_freq_idpk,
                    req.asset_freq_code,
                    req.asset_freq_narration,
                    req.is_draft,
                    req.remarks,
                    req.asset_id,
                    req.fm_frequency_id,
                    req.is_active,
                    req.dele_stat,
                    req.created_user_id,
                    req.equipment_name,
                    req.equipment_ref_no,
                    req.asset_barcode,
                    req.asset_tag_no,
                    req.fm_frequency_code,
                    req.fm_frequency_name,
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
            logger.info("✅ [GET-ASSET-FREQUENCY] Aggregate result | count=%s", formatted["p_count"])
            return formatted
        except Exception as e:
            err_msg = str(e)
            logger.error("[GET-ASSET-FREQUENCY] Aggregate RPC failed | error=%s", err_msg, exc_info=True)
            raise HTTPException(status_code=500, detail=err_msg)

    logger.info("[GET-ASSET-FREQUENCY] Calling sp_assetfrequency_query")
    try:
        formatted = enrich_with_search_fallback(
            req,
            _call_sp_asset_frequency_query(req),
            text_filter_fields=ASSET_FREQUENCY_TEXT_FILTER_FIELDS,
            call_query=_call_sp_asset_frequency_query,
            log_prefix="[GET-ASSET-FREQUENCY]",
            logger=logger,
            sp_label="sp_assetfrequency_query",
        )
        formatted = apply_limit_offset(formatted, req)
        logger.info("[GET-ASSET-FREQUENCY] Fetched | count=%s", formatted["p_count"])
        return formatted

    except Exception as e:
        err_msg = str(e)
        logger.error("[GET-ASSET-FREQUENCY] RPC failed | error=%s", err_msg, exc_info=True)
        raise HTTPException(status_code=500, detail=err_msg)
