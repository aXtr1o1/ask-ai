"""
Contract Hierarchy Route
"""
from fastapi import APIRouter, HTTPException
import logging
import json

from app.api.models.schemas import ContractHierarchyRequest
from app.api.database.postgres_client import get_db_cursor
from .query_search_fallback import (
    CONTRACT_HIERARCHY_TEXT_FILTER_FIELDS,
    apply_limit_offset,
    enrich_with_search_fallback,
    merge_format_response,
)
from app.services.tool_payload_validator import validate_aggregate_request

router = APIRouter()

logger = logging.getLogger("contract_hierarchy_route")
logger.setLevel(logging.INFO)


def format_response(data):
    out = merge_format_response(data)
    logger.info(
        "📊 format_response | p_list_length=%s | p_count=%s",
        len(out.get("p_list", [])),
        out.get("p_count", 0),
    )
    return out


def _call_sp_contract_hierarchy_query(req: ContractHierarchyRequest) -> dict:
    with get_db_cursor() as cursor:
        cursor.callproc("sp_contracthierarchy_query", [
            req.user_name,
            req.user_id,
            req.hierarchy_idpk,
            req.hier_code,
            req.hier_name,
            req.is_enable_value,
            req.is_draft,
            req.remarks,
            req.contract_id,
            req.locality_id,
            req.menu_id,
            req.division_id,
            req.building_id,
            req.is_active,
            req.dele_stat,
            req.created_user_id,
            req.contract_code,
            req.contract_name,
            req.locality_code,
            req.locality_name,
            req.import_ico_ref,
            req.menu_code,
            req.menu_display_name,
            req.menu_icon_font,
            req.menu_order,
            req.menu_ref,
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


@router.post("/get-contract-hierarchy")
def get_contract_hierarchy(req: ContractHierarchyRequest):
    logger.info(
        "📦 [GET-CONTRACT-HIERARCHY] Incoming | user_name=%s | limit=%s | offset=%s",
        req.user_name, req.limit, req.offset
    )

    if getattr(req, "is_aggregate", False):
        try:
            validate_aggregate_request(True, req.group_by_columns)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        logger.info("📊 [GET-CONTRACT-HIERARCHY] AGGREGATE MODE → calling sp_contracthierarchy_aggregate")
        try:
            with get_db_cursor() as cursor:
                group_by_str = ",".join(req.group_by_columns) if req.group_by_columns else None
                agg_function = req.aggregate_function or "COUNT"
                cursor.callproc("sp_contracthierarchy_aggregate", [
                    req.user_name,
                    req.user_id,
                    req.hierarchy_idpk,
                    req.hier_code,
                    req.hier_name,
                    req.is_enable_value,
                    req.is_draft,
                    req.remarks,
                    req.contract_id,
                    req.locality_id,
                    req.menu_id,
                    req.division_id,
                    req.building_id,
                    req.is_active,
                    req.dele_stat,
                    req.created_user_id,
                    req.contract_code,
                    req.contract_name,
                    req.locality_code,
                    req.locality_name,
                    req.import_ico_ref,
                    req.menu_code,
                    req.menu_display_name,
                    req.menu_icon_font,
                    req.menu_order,
                    req.menu_ref,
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
            logger.info("✅ [GET-CONTRACT-HIERARCHY] Aggregate result | count=%s", formatted["p_count"])
            return formatted
        except Exception as e:
            err_msg = str(e)
            logger.error("[GET-CONTRACT-HIERARCHY] Aggregate RPC failed | error=%s", err_msg, exc_info=True)
            raise HTTPException(status_code=500, detail=err_msg)

    logger.info("[GET-CONTRACT-HIERARCHY] Calling sp_contracthierarchy_query")
    try:
        formatted = enrich_with_search_fallback(
            req,
            _call_sp_contract_hierarchy_query(req),
            text_filter_fields=CONTRACT_HIERARCHY_TEXT_FILTER_FIELDS,
            call_query=_call_sp_contract_hierarchy_query,
            log_prefix="[GET-CONTRACT-HIERARCHY]",
            logger=logger,
            sp_label="sp_contracthierarchy_query",
        )
        formatted = apply_limit_offset(formatted, req)
        logger.info("[GET-CONTRACT-HIERARCHY] Fetched | count=%s", formatted["p_count"])
        return formatted

    except Exception as e:
        err_msg = str(e)
        logger.error("[GET-CONTRACT-HIERARCHY] RPC failed | error=%s", err_msg, exc_info=True)
        raise HTTPException(status_code=500, detail=err_msg)
