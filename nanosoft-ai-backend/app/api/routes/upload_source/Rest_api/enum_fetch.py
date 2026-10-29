import logging
import re
import uuid
from typing import Any, Dict, List, Optional
import pandas as pd

logger = logging.getLogger("enum_fetch")


# Blacklist regex: fields matching these are real-world entities or data values, NEVER enums
# Note: status_name, priority_name, category_name are ENUMS, but building_name, user_name are NOT!
ENTITY_NAME_PATTERN = re.compile(
    r"^(building|user|customer|vendor|client|facility|asset|person|employee|site|location|contact|patient|city|company|item|part)_?(name|title|label)?$",
    re.IGNORECASE,
)
NON_ENUM_VALUE_PATTERN = re.compile(
    r"(desc|remark|comment|note|detail|summary|address|message|explanation|"
    r"qty|quantity|count|score|weight|height|length|width|size|hour|minute|second|percent|ratio|rating|"
    r"value|amount|cost|price|total|salary|budget|fee|balance|"
    r"date|time|timestamp|datetime|year|month|day|"
    r"(^|_)(id|idpk|pk|fk|code|no|barcode|number|uuid|guid))$",
    re.IGNORECASE,
)


def infer_column_semantic_type(
    canonical_name: str,
    data_type: str,
    distinct_count: int,
    total_rows: int,
) -> str:
    """Classifies column into semantic types based on strict business semantics."""
    n = canonical_name.lower().strip()

    # 1. Dates & Timestamps
    if data_type in ("date", "timestamp") or re.search(r"(date|time|timestamp|datetime|year|month|day)", n):
        return "date"

    # 2. Identifiers
    if re.search(r"(^|_)(id|idpk|pk|fk|code|no|barcode|number|uuid|guid)$", n):
        return "identifier"

    # 3. Status / Lifecycle (Priority over generic 'name' so StatusName is recognized as status!)
    if re.search(r"(status|state|stage|phase|lifecycle|condition)", n):
        return "status"

    # 4. Predefined Classifications (Priority over generic 'name' so PriorityName/CategoryName are recognized!)
    if re.search(r"(priority|severity|urgency|tier|level|grade|rank|category|classification|kind|mode|gender|frequency|role)", n):
        return "category"
    if re.search(r"(^|_)?type(_name)?$", n):
        return "category"

    # 5. Entity Names & Labels (building_name, user_name, asset_name, or pure 'name' / 'title')
    if ENTITY_NAME_PATTERN.search(n) or re.search(r"(^|_)(name|title|label)$", n):
        return "name"

    # 6. Quantities / Measurements / Counts
    if re.search(r"(qty|quantity|count|score|weight|height|length|width|size|hour|minute|second|percent|ratio|rating)", n):
        return "quantity"

    # 7. Currency / Financials
    if re.search(r"(value|amount|cost|price|total|salary|budget|fee|balance)", n):
        return "currency"

    # 8. Free text / Notes / Remarks
    if re.search(r"(remark|desc|comment|note|detail|summary|address|message|explanation)", n):
        return "description"

    return "text"


def extract_enums_for_series(
    series: pd.Series,
    canonical_name: str,
    semantic_type: str,
    max_distinct: int = 10,
) -> List[Dict[str, Any]]:
    """Strictly extracts enums only for fields that represent a predefined set of allowed options.
    
    Excludes dates, numbers, measurements, identifiers, timestamps, entity names, or free-text information.
    """
    canon = canonical_name.lower().strip()

    # 1. Strict Whitelist: ONLY 'status' and 'category' can ever be enums
    if semantic_type not in ("status", "category"):
        return []

    # 2. Strict Blacklist: Never allow entity names or metric/date values to be enums
    if ENTITY_NAME_PATTERN.search(canon) or NON_ENUM_VALUE_PATTERN.search(canon):
        return []

    non_null_series = series.dropna()
    if non_null_series.empty:
        return []

    # If the column contains complex nested JSON types (dicts, lists), it is not a flat enum
    first_val = non_null_series.iloc[0]
    if isinstance(first_val, (dict, list)):
        return []

    # Clean series: drop nulls/NaNs, empty strings, and pseudo-null markers
    clean = non_null_series.astype(str).str.strip()
    clean = clean[~clean.str.lower().isin(["", "null", "none", "nan", "n/a", "undefined", "-"])]

    if clean.empty:
        return []

    counts = clean.value_counts()
    distinct_count = len(counts)

    # Must be within reasonable closed-set bounds (1 to max_distinct)
    if not (1 <= distinct_count <= max_distinct):
        return []

    # If distinct values equal or exceed 80% of rows (for sample size >= 5), it is high-variance data, not an enum
    if len(clean) >= 5 and distinct_count >= int(len(clean) * 0.8):
        return []

    enums: List[Dict[str, Any]] = []
    for val, freq in counts.items():
        enums.append({
            "id": f"enm_{uuid.uuid4().hex[:8]}",
            "value": str(val),
            "description": f"Records where {canonical_name} is '{val}' ({freq} occurrences).",
        })

    return enums


def detect_enums_with_pandas(
    records: List[Dict[str, Any]],
    columns: Optional[List[str]] = None,
) -> Dict[str, Dict[str, Any]]:
    """Analyzes a list of records using pandas to detect enums, semantic types, and cardinality.
    
    Returns a mapping of column_name -> {semantic_type, enums, distinct_count, total_count}.
    """
    if not records:
        return {}

    try:
        df = pd.DataFrame(records)
    except Exception as e:
        logger.warning("Failed to construct pandas DataFrame: %s", e)
        return {}

    target_cols = columns if columns is not None else list(df.columns)
    results: Dict[str, Dict[str, Any]] = {}
    total_rows = len(df)

    for col in target_cols:
        if col not in df.columns:
            continue

        series = df[col]
        # Infer basic type for pandas column
        data_type = "string"
        if pd.api.types.is_bool_dtype(series):
            data_type = "boolean"
        elif pd.api.types.is_integer_dtype(series):
            data_type = "integer"
        elif pd.api.types.is_float_dtype(series):
            data_type = "float"
        elif pd.api.types.is_datetime64_any_dtype(series):
            data_type = "timestamp"

        clean = series.dropna().astype(str).str.strip()
        clean = clean[clean != ""]
        distinct_count = len(clean.unique())

        canon = re.sub(r"[^a-zA-Z0-9]+", "_", str(col)).strip("_").lower() or "field"
        semantic_type = infer_column_semantic_type(canon, data_type, distinct_count, total_rows)
        enums = extract_enums_for_series(series, canon, semantic_type)

        results[col] = {
            "canonical_name": canon,
            "semantic_type": semantic_type,
            "data_type": data_type,
            "enums": enums,
            "distinct_count": distinct_count,
            "total_count": len(clean),
            "is_enum": len(enums) > 0,
        }

    return results


def enrich_fields_with_pandas_enums(
    fields: List[Dict[str, Any]],
    records: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Enriches an existing list of field metadata objects with pandas-detected enums and semantics."""
    if not records or not fields:
        return fields

    col_names = [f.get("sourceName", "") for f in fields if f.get("sourceName")]
    analysis = detect_enums_with_pandas(records, col_names)

    for f in fields:
        source_col = f.get("sourceName", "")
        if source_col in analysis:
            meta = analysis[source_col]
            enums = meta.get("enums", [])
            st = meta.get("semantic_type", "text")

            # Update semantic type and enums
            f["semanticType"] = st
            f["enums"] = enums

            # Update mandatory heuristic
            is_nullable = f.get("isNullable", True)
            if not is_nullable and st in ("identifier", "name", "status"):
                f["mandatory"] = True
                f["mandatoryReason"] = f"Required field identifying or defining the {f.get('semanticName', 'record')}."

            # Mark as AI suggested if enums or semantic type were discovered
            if enums or st != "text":
                f["aiSuggested"] = True

    return fields
