"""Empty-result keyword retry and field_filter metadata for all query routes."""
from __future__ import annotations

import json
import logging
from typing import Any, Callable

# Text filter fields per module (first match wins for retry / field_filter metadata).
ASSET_TEXT_FILTER_FIELDS = (
    "asset_type", "equipment_name", "make", "model", "building", "division",
    "discipline", "locality", "floor", "spot_name", "owner", "trade_group",
    "service_area", "status", "condition", "priority", "asset_tag_no", "serial_no",
    "equipment_ref_no", "remarks", "drawing_no", "asset_barcode",
)
ASSET_WARRANTY_TEXT_FILTER_FIELDS = (
    "asset_warranty_code", "asset_tag_no", "asset_barcode", "equipment_name",
    "equipment_ref_no", "sub_component_name", "warranty_notes", "remarks",
)
PPM_TEXT_FILTER_FIELDS = (
    "work_order", "asset_tag_no", "equipment_ref_no", "status", "stage", "frequency",
    "division", "discipline", "locality", "locality_code", "building", "floor", "spot_name",
    "equipment", "contract", "tech",
)
BDM_TEXT_FILTER_FIELDS = (
    "complaint_no", "asset_tag_no", "asset_barcode", "client_wo_no", "status",
    "priority", "stage", "complaint_type", "complaint_header", "complaint_mode",
    "complaint_nature", "wo_type", "service_type", "division", "discipline",
    "locality", "locality_code", "building", "floor", "spot_name", "contract", "complainer",
    "register_by", "analysis_tech", "execution_tech",
)
FA_TEXT_FILTER_FIELDS = (
    "complaint_no", "complaint_code", "x_complaint_no", "priority", "stage",
    "category", "category_sub", "division", "locality", "locality_code", "building", "floor",
    "spot_name", "contract", "tech", "frequency", "request_desc",
)
SB_TEXT_FILTER_FIELDS = (
    "work_order", "stage", "frequency", "service_type", "division", "discipline",
    "locality", "locality_code", "building", "floor", "spot_name", "contract", "tech",
)
CONTRACT_TEXT_FILTER_FIELDS = (
    "contract_code", "contract_name", "customer_name",
    "contract_type", "contract_categ", "contract_group",
    "organisation", "status", "status_type",
    "tax_name", "period", "payment_terms",
)
EMPLOYEE_TEXT_FILTER_FIELDS = (
    "employee_code", "employee_name", "first_name", "last_name",
    "organisation", "department", "designation", "classification", "branch",
    "nature_of_work", "employee_type", "employment_type",
    "shift_name", "shift_code", "gender", "marital_status",
    "nationality", "country",
    "employee_group", "emp_grade", "emp_title", "vehicle_no",
)
# Location hierarchy modules (location → building → floor → spot).
# Ordered so the most identifying text field is tried first for keyword retry.
LOCATION_TEXT_FILTER_FIELDS = (
    "locality_name", "locality_code",
    "loc_address1", "loc_address2", "loc_address3",
    "locality_group_name", "locality_group_code",
    "city_name", "city_code",
    "admin_locality_type_name", "admin_locality_type_code",
)
BUILDING_TEXT_FILTER_FIELDS = (
    "building_name", "building_code", "building_no",
    "permit_no", "makani_no", "bui_plot_no",
    "ass_building_type_name", "ass_building_type_code",
    "locality_name", "locality_code",
    "ledger_name", "ledger_code",
    "employee_code", "first_name", "last_name",
)
FLOOR_TEXT_FILTER_FIELDS = (
    "floor_name", "floor_code",
    "building_name", "building_code",
    "locality_name", "locality_code",
)
SPOT_TEXT_FILTER_FIELDS = (
    "spot_name", "spot_code", "spot_no", "spot_ref_no",
    "spot_type_name", "spot_type_code",
    "ass_wing_name", "ass_wing_code",
    "floor_name", "floor_code",
    "building_name", "building_code",
    "locality_name", "locality_code",
)
ASSET_FREQUENCY_TEXT_FILTER_FIELDS = (
    "asset_freq_code", "asset_freq_narration", "equipment_name", "equipment_ref_no",
    "asset_barcode", "asset_tag_no", "fm_frequency_code", "fm_frequency_name", "remarks",
)
ASSET_SPARE_PARTS_TEXT_FILTER_FIELDS = (
    "ass_spare_parts_code", "ass_material_code", "ass_material_name",
    "equipment_name", "equipment_ref_no", "asset_barcode", "asset_tag_no",
    "ass_spare_parts_group_code", "spare_part_group_name", "uom_name", "remarks",
)
CONTRACT_HIERARCHY_TEXT_FILTER_FIELDS = (
    "hier_code", "hier_name", "contract_code", "contract_name",
    "locality_code", "locality_name", "import_ico_ref",
    "menu_code", "menu_display_name", "menu_icon_font", "remarks",
)
EMP_DEPLOYMENT_TEXT_FILTER_FIELDS = (
    "emp_deployment_details_code", "contract_code", "contract_name",
    "locality_code", "locality_name", "employee_code", "first_name",
    "emp_contact_no1", "emp_email_official", "emp_deploy_typ_code",
    "emp_deploy_typ_name", "building_code", "building_name",
    "locality_group_name", "designation_name", "remarks",
)
SUB_COMPONENT_TEXT_FILTER_FIELDS = (
    "sub_component_code", "sub_tag_no", "sub_component_name", "sub_asset_bar_code",
    "serial_no", "tech_spech_name", "snagged_remarks", "remarks",
    "equipment_name", "equipment_ref_no", "asset_barcode", "asset_tag_no",
    "locality_code", "locality_name", "discipline_code", "discipline_name",
    "division_code", "division_name", "building_code", "building_name",
    "spot_code", "spot_name", "floor_code", "floor_name",
    "service_area_code", "service_area_name", "make_code", "make_name",
    "model_code", "model_name", "trade_group_code", "trade_group_name",
)


def is_empty_query_result(data: dict[str, Any]) -> bool:
    p_list = data.get("p_list") or []
    if not p_list:
        return True
    first = p_list[0]
    if isinstance(first, dict):
        for key in ("total_count", "total_count_over", "full_count", "overall_count"):
            val = first.get(key)
            if isinstance(val, (int, float)):
                return int(val) == 0
    return int(data.get("p_count") or 0) == 0


def pick_text_filter(req: Any, fields: tuple[str, ...]) -> tuple[str, str] | None:
    """(value, field_name) for first non-empty text filter when keyword is unset."""
    if getattr(req, "keyword", None):
        return None
    for field in fields:
        val = getattr(req, field, None)
        if val is not None and str(val).strip():
            return str(val).strip(), field
    return None


def pick_all_text_filters(req: Any, fields: tuple[str, ...]) -> list[tuple[str, str]]:
    """Return ALL active (value, field_name) pairs when keyword is unset."""
    if getattr(req, "keyword", None):
        return []
    result = []
    for field in fields:
        val = getattr(req, field, None)
        if val is not None and str(val).strip():
            result.append((str(val).strip(), field))
    return result


BDM_CLASSIFICATION_FIELDS = (
    "complaint_type",
    "complaint_header",
    "stage",
    "complaint_mode",
    "complaint_nature",
)


def pick_keyword_fallback(req: Any, fields: tuple[str, ...]) -> tuple[str, str] | None:
    """
    Prefer a single keyword retry when multiple BDM classification filters were set
  and the structured query returned no rows.
    Returns (keyword, from_field_label).
    """
    if getattr(req, "keyword", None):
        return None
    class_vals: list[str] = []
    for field in BDM_CLASSIFICATION_FIELDS:
        val = getattr(req, field, None)
        if val is not None and str(val).strip():
            class_vals.append(str(val).strip())
    if len(class_vals) >= 2:
        return " ".join(class_vals), "complaint_classification"
    return pick_text_filter(req, fields)


def merge_format_response(data: dict | list) -> dict[str, Any]:
    """Standard p_list / p_count shape plus optional SP metadata."""
    if isinstance(data, dict):
        out: dict[str, Any] = {
            "p_list": data.get("p_list", []),
            "p_count": data.get("p_count", 0),
        }
        for key in ("keyword_search", "keyword_fallback", "field_filter"):
            if data.get(key) is not None:
                out[key] = data[key]
        return out
    safe_list = data if isinstance(data, list) else []
    return {"p_list": safe_list, "p_count": len(safe_list)}


def apply_limit_offset(formatted: dict, req: Any) -> dict:
    p_list = formatted.get("p_list", [])
    sp_count = formatted.get("p_count", len(p_list))
    offset = getattr(req, "offset", 0) or 0
    limit = getattr(req, "limit", None)
    if offset:
        p_list = p_list[offset:]
    if limit is not None:
        p_list = p_list[:limit]
    formatted["p_list"] = p_list
    formatted["p_count"] = sp_count if sp_count > len(p_list) else len(p_list)
    return formatted


def enrich_with_search_fallback(
    req: Any,
    formatted: dict[str, Any],
    *,
    text_filter_fields: tuple[str, ...],
    call_query: Callable[[Any], dict[str, Any]],
    log_prefix: str,
    logger: logging.Logger,
    sp_label: str,
) -> dict[str, Any]:
    """
    - Empty + text filter → retry with keyword (log 2nd payload).
    - Success + text filter (no keyword) → attach field_filter metadata.
    """
    if is_empty_query_result(formatted):
        fallback = pick_keyword_fallback(req, text_filter_fields)
        if fallback:
            keyword_val, from_field = fallback
            logger.info(
                "%s Empty result — retrying as keyword | from_field=%s | keyword=%s",
                log_prefix,
                from_field,
                keyword_val,
            )
            if from_field == "complaint_classification":
                clear = {f: None for f in BDM_CLASSIFICATION_FIELDS}
                clear["keyword"] = keyword_val
                retry_req = req.model_copy(update=clear)
            else:
                retry_req = req.model_copy(update={from_field: None, "keyword": keyword_val})
            logger.info(
                "%s Keyword fallback — 2nd %s payload:\n%s",
                log_prefix,
                sp_label,
                json.dumps(retry_req.model_dump(exclude_none=True), indent=2, default=str),
            )
            retry_formatted = call_query(retry_req)
            if not is_empty_query_result(retry_formatted):
                retry_formatted["keyword_fallback"] = {
                    "from_field": from_field,
                    "keyword": keyword_val,
                }
                return retry_formatted
            logger.info(
                "%s Keyword fallback still empty | keyword=%s",
                log_prefix,
                keyword_val,
            )
    elif not getattr(req, "keyword", None):
        all_filters = pick_all_text_filters(req, text_filter_fields)
        if all_filters:
            # Always set the primary field_filter for backward compatibility
            primary_val, primary_field = all_filters[0]
            formatted["field_filter"] = {"field": primary_field, "value": primary_val}
            logger.info(
                "%s Field filter applied | field=%s | value=%s",
                log_prefix,
                primary_field,
                primary_val,
            )
            # Also attach ALL active filters for richer context summaries
            if len(all_filters) > 1:
                formatted["multi_field_filter"] = [
                    {"field": f, "value": v} for v, f in all_filters
                ]
                logger.info(
                    "%s Multi-field filters | %s",
                    log_prefix,
                    [(f, v) for v, f in all_filters],
                )
    return formatted
