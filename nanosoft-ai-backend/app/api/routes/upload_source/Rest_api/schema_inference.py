import logging
import re
import uuid
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse, parse_qs

from .enum_fetch import enrich_fields_with_pandas_enums

logger = logging.getLogger("schema_inference")


def infer_data_type(values: List[Any]) -> str:
    """Dynamically infers data type from sample values.
    
    Returns one of: 'boolean', 'integer', 'float', 'timestamp', 'date', 'string'
    """
    filled = [v for v in values if v is not None and str(v).strip() != ""][:200]
    if not filled:
        return "string"

    # 1. Boolean check
    bool_values = {"true", "false", "yes", "no"}
    if all(isinstance(v, bool) or str(v).strip().lower() in bool_values for v in filled):
        return "boolean"

    # 2. Integer check
    is_int = True
    for v in filled:
        if isinstance(v, bool):
            is_int = False
            break
        if isinstance(v, int):
            continue
        s = str(v).strip()
        if not re.match(r"^-?\d+$", s):
            is_int = False
            break
    if is_int:
        return "integer"

    # 3. Float check
    is_float = True
    for v in filled:
        if isinstance(v, bool):
            is_float = False
            break
        if isinstance(v, (int, float)):
            continue
        s = str(v).strip()
        if not re.match(r"^-?\d+(\.\d+)?$", s):
            is_float = False
            break
    if is_float:
        return "float"

    # 4. Timestamp check (ISO 8601)
    if all(re.match(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}", str(v).strip()) for v in filled):
        return "timestamp"

    # 5. Date check
    if all(re.match(r"^(\d{4}-\d{2}-\d{2}|\d{1,2}[-/]\d{1,2}[-/]\d{4})$", str(v).strip()) for v in filled):
        return "date"

    return "string"


def to_snake_case(name: str) -> str:
    """Converts PascalCase / camelCase / hyphenated strings to snake_case."""
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    s = re.sub(r"[^a-zA-Z0-9]+", "_", s)
    return s.strip("_").lower() or "field"


def to_title_case(name: str) -> str:
    """Converts column names into human-readable Title Case."""
    snake = to_snake_case(name)
    words = [w for w in snake.split("_") if w]
    formatted = []
    for w in words:
        if w in ("id", "pk", "fk", "no", "api", "idpk", "url", "ip", "uuid"):
            formatted.append(w.upper())
        else:
            formatted.append(w.capitalize())
    return " ".join(formatted) or name


def extract_entity_name_from_url(raw_url: str) -> str:
    """Derives a clean, dynamic entity/module name from an API URL endpoint."""
    try:
        parsed = urlparse(raw_url)
        # 1. Check query parameters (e.g. ?entity=Asset or ?table=Building or ?model=Customer)
        if parsed.query:
            qs = parse_qs(parsed.query)
            for param in ["entity", "table", "model", "resource", "name", "type", "collection", "endpoint"]:
                if param in qs and qs[param] and qs[param][0].strip():
                    val = qs[param][0].strip()
                    val = re.sub(r"[^a-zA-Z0-9]+", " ", val).title()
                    if val:
                        return val

        # 2. Check path segments (skipping versioning & generic api prefixes)
        path_parts = [p for p in parsed.path.split("/") if p]
        clean_parts = []
        for p in path_parts:
            cleaned_p = re.sub(r"\.(json|aspx|php|html|jsp|action)$", "", p, flags=re.IGNORECASE)
            if re.match(r"^(api|v\d+|rest|v\d+\.\d+|service|services|app)$", cleaned_p, flags=re.IGNORECASE):
                continue
            clean_parts.append(cleaned_p)

        if not clean_parts:
            host = parsed.hostname or "REST API"
            return host.replace("www.", "").split(".")[0].capitalize()

        # 3. Handle IDs and generic action endpoints (e.g. /buildings/101 or /buildings/get_all)
        generic_actions = {"get", "list", "fetch", "query", "search", "all", "getall", "get_all", "listall", "list_all", "select", "export", "download", "find", "read", "index"}
        target = clean_parts[-1]
        is_id = bool(re.match(r"^\d+$|^[0-9a-fA-F-]{32,}$", target))
        if (target.lower() in generic_actions or is_id) and len(clean_parts) > 1:
            target = clean_parts[-2]

        # Strip action prefixes (e.g. GetBuildingList -> BuildingList)
        target = re.sub(r"^(get|list|fetch|query|select|export|search|find|read)_?", "", target, flags=re.IGNORECASE)
        # Strip common trailing suffixes (e.g. BuildingList -> Building)
        target = re.sub(r"(_?(list|all|records|data|details|table))$", "", target, flags=re.IGNORECASE)

        # Convert camelCase, PascalCase, or snake_case to Title Case
        s = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", target)
        s = re.sub(r"[^a-zA-Z0-9]+", " ", s).strip()
        words = [w.capitalize() for w in s.split() if w]
        result = " ".join(words)
        return result if result else (parsed.hostname or "REST API")
    except Exception:
        return "REST API"


def infer_schema_from_records(
    records: List[Dict[str, Any]],
    source_ref: str,
    module_name: Optional[str] = None,
    max_stored_records: int = 2000,
) -> Dict[str, Any]:
    """Dynamically extracts fields, types, nullability, and samples from arbitrary API records.
    
    Not restricted to any specific domain or API — fully generic.
    """
    if not module_name or not module_name.strip():
        module_name = extract_entity_name_from_url(source_ref)

    # 1. Collect all unique keys in order of appearance
    seen_cols = set()
    columns: List[str] = []
    for row in records:
        if isinstance(row, dict):
            for k in row.keys():
                if k not in seen_cols:
                    seen_cols.add(k)
                    columns.append(k)

    # 2. Profile each field across the rows
    fields: List[Dict[str, Any]] = []
    total_rows = len(records)

    for col in columns:
        vals = [r.get(col) for r in records if isinstance(r, dict)]
        non_empty = [str(v).strip() for v in vals if v is not None and str(v).strip() != ""]

        # Collect up to 4 unique sample strings
        seen_samples = set()
        samples: List[str] = []
        for s in non_empty:
            if s not in seen_samples:
                seen_samples.add(s)
                samples.append(s)
                if len(samples) >= 4:
                    break

        data_type = infer_data_type(vals)
        canonical = to_snake_case(col)
        semantic = to_title_case(col)
        is_nullable = len(non_empty) < total_rows

        fields.append({
            "id": f"fld_{uuid.uuid4().hex[:10]}",
            "sourceName": col,
            "sourcePath": None,
            "canonicalName": canonical,
            "semanticName": semantic,
            "dataType": data_type,
            "semanticType": None,
            "description": "",
            "isNullable": is_nullable,
            "mandatory": False,
            "mandatoryReason": "",
            "enums": [],
            "samples": samples,
            "included": True,
            "aiSuggested": False,
        })

    # 3. Enrich fields with pandas-based enum extraction and semantic profiling
    try:
        fields = enrich_fields_with_pandas_enums(fields, records)
    except Exception as e:
        # Safe failure posture: retain core fields if pandas profiling encounters edge cases
        logger.warning("Pandas enum enrichment failed: %s", e)

    return {
        "id": f"mod_{uuid.uuid4().hex[:10]}",
        "name": module_name,
        "description": f"{module_name} records imported from {source_ref}",
        "sourceRef": source_ref,
        "included": True,
        "fields": fields,
        "records": records[:max_stored_records],
        "recordCount": total_rows,
    }