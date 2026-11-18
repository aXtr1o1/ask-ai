# Dynamic Preprocessing Layer — same type cleaners as static, but field type map comes from DB via catalog
import logging
import re
import time
from typing import Any
from datetime import datetime, date as _date

from app.api.advance_dynamic.catalog import get_client_field_type_map

logger = logging.getLogger("advance_dynamic.preprocessing")

DASH = "-" * 55


# =============================================================================
# DATE FORMAT PATTERNS — copied verbatim from static layer
# =============================================================================
_DATE_FORMATS = [
    "%d-%m-%Y %H:%M:%S",
    "%d-%m-%Y",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d",
    "%m/%d/%Y %H:%M:%S",
    "%m/%d/%Y",
    "%d/%m/%Y",
]

_PARSE_FAILED = "__PARSE_FAILED__"


# =============================================================================
# TYPE CLEANERS — exact copies from static layer
# =============================================================================

def _clean_text(v: Any) -> str:
    if v is None:
        return ""
    return str(v).strip()


def _clean_bool(v: Any) -> bool:
    if v is None:
        return False
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    if isinstance(v, str):
        return v.strip().lower() in ("true", "1", "yes")
    return bool(v)


def _clean_int(v: Any) -> "int | None":
    if v is None:
        return None
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (int, float)):
        return int(v)
    s = str(v).strip()
    if not s:
        return None
    try:
        return int(float(s))
    except (ValueError, TypeError):
        return None


def _clean_bigint(v: Any) -> "int | None":
    return _clean_int(v)


def _clean_float(v: Any) -> "float | None":
    if v is None:
        return None
    if isinstance(v, bool):
        return float(int(v))
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if not s:
        return None
    try:
        return float(s)
    except (ValueError, TypeError):
        pass
    stripped = re.sub(r"[,\s]", "", s)
    stripped = re.sub(r"^[A-Za-z]+|[A-Za-z]+$", "", stripped)
    stripped = stripped.strip("$€£₹")
    is_paren_negative = stripped.startswith("(") and stripped.endswith(")")
    if is_paren_negative:
        stripped = stripped[1:-1]
    if not stripped:
        return None
    try:
        result = float(stripped)
        return -result if is_paren_negative else result
    except (ValueError, TypeError):
        return None


def _clean_numeric_str(v: Any) -> "float | None":
    """Money/value fields stored as text (e.g. '25000.00') → float."""
    return _clean_float(v)


def _clean_datetime(v: Any) -> "str | None":
    """Normalise any date/datetime string to 'YYYY-MM-DD HH:MM:SS'."""
    if v is None:
        return None
    s = str(v).strip()
    if not s:
        return None
    for tz_sep in ("+", "Z"):
        idx = s.find(tz_sep, 10)
        if idx != -1:
            s = s[:idx]
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
    try:
        from dateutil import parser as duparser
        return duparser.parse(s, dayfirst=True).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return _PARSE_FAILED


# =============================================================================
# CLEANER DISPATCH
# =============================================================================
_CLEANERS = {
    "text":        _clean_text,
    "string":      _clean_text,
    "varchar":     _clean_text,
    "bool":        _clean_bool,
    "boolean":     _clean_bool,
    "int":         _clean_int,
    "integer":     _clean_int,       # DB stores 'integer', static uses 'int' — handle both
    "bigint":      _clean_bigint,
    "float":       _clean_float,
    "numeric":     _clean_float,
    "decimal":     _clean_float,
    "numeric_str": _clean_numeric_str,
    "datetime":    _clean_datetime,
    "date":        _clean_datetime,
    "timestamp":   _clean_datetime,
}


# =============================================================================
# SINGLE-RECORD CLEANER
# =============================================================================

def _preprocess_record(record: dict, type_map: dict, counters: dict) -> dict:
    """Clean a single record using the field type map for this module."""
    cleaned = {}
    for field, raw_value in record.items():
        type_tag = type_map.get(field)
        if type_tag and type_tag in _CLEANERS:
            value = _CLEANERS[type_tag](raw_value)
            if type_tag in ("datetime", "date", "timestamp") and value == _PARSE_FAILED:
                counters["date_failures"] += 1
                cleaned[field] = None
            else:
                counters[type_tag] = counters.get(type_tag, 0) + 1
                if (
                    type_tag in ("int", "integer", "bigint", "float", "numeric", "decimal", "numeric_str")
                    and value is None
                    and raw_value is not None
                    and str(raw_value).strip() != ""
                ):
                    counters["numeric_parse_failures"] = counters.get("numeric_parse_failures", 0) + 1
                cleaned[field] = value
        else:
            if raw_value is None or isinstance(raw_value, (int, float, bool)):
                cleaned[field] = raw_value
            elif isinstance(raw_value, datetime):
                cleaned[field] = raw_value.strftime("%Y-%m-%d %H:%M:%S")
            elif isinstance(raw_value, _date):
                cleaned[field] = raw_value.strftime("%Y-%m-%d 00:00:00")
            else:
                cleaned[field] = _clean_text(raw_value)
    return cleaned


# =============================================================================
# PUBLIC FUNCTION
# =============================================================================

def preprocess_dynamic_records(
    filtered_records: dict[str, dict],
    client_name: str,
) -> dict[str, dict]:
    """
    Clean all retrieved records for all modules before they reach the execution tools.
    Expects: { module: { "p_list": [...], "p_count": int } }
    Fetches field type map from DB for this client (replaces static FIELD_TYPE_MAP import).
    """
    modules    = list(filtered_records.keys())
    type_map   = get_client_field_type_map(client_name, modules)   # { module: { field: type } }
    result     = {}
    total_records  = sum(len(d.get("p_list", [])) for d in filtered_records.values())
    total_warnings = 0
    _start         = time.perf_counter()

    logger.info(DASH)
    logger.info(
        "DYNAMIC PREPROCESS : %d module(s) | %d records total",
        len(filtered_records), total_records,
    )
    logger.info(DASH)

    for module, module_data in filtered_records.items():
        records  = module_data.get("p_list", [])
        mod_type = type_map.get(module, {})

        if not records:
            logger.info("  %-20s : 0 records (skipped — no data)", module)
            result[module] = module_data
            continue

        counters       = {"date_failures": 0}
        cleaned_records = []

        for i, record in enumerate(records):
            try:
                cleaned_records.append(_preprocess_record(record, mod_type, counters))
            except Exception as exc:
                logger.warning("  %-20s  record[%d] error: %s → kept original", module, i, exc)
                cleaned_records.append(record)

        date_failures    = counters["date_failures"]
        numeric_failures = counters.get("numeric_parse_failures", 0)
        total_warnings  += date_failures + numeric_failures

        logger.info(
            "  %-20s : %4d records | date_failures=%d | numeric_failures=%d",
            module, len(cleaned_records), date_failures, numeric_failures,
        )

        result[module] = {
            "p_list":  cleaned_records,
            "p_count": module_data.get("p_count", len(cleaned_records)),
        }

    elapsed_ms = (time.perf_counter() - _start) * 1000
    logger.info(DASH)
    logger.info("  TIME     : %.2f ms | WARNINGS : %d", elapsed_ms, total_warnings)
    logger.info(DASH)
    return result

