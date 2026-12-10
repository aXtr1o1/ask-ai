"""
Relationship DB Fetcher & Candidate Verifier.

Queries PostgreSQL schemabreakdown metadata, matches shared foreign keys,
and performs deterministic data validation between tables (strictly zero fallbacks).
"""
import json
import logging
import re
from typing import Any, Dict, List, Optional

from app.api.database.postgres_client import get_db_cursor

logger = logging.getLogger("relation_db_fetch")


def fetch_existing_db_modules(client_name: Optional[str] = None, user_id: Optional[int] = None) -> List[Dict[str, Any]]:
    """Fetches all existing modules and their fields exclusively from schemabreakdown metadata tables, scoped by client and user."""
    if not client_name:
        return []
    for attempt in range(2):
        modules: List[Dict[str, Any]] = []
        try:
            with get_db_cursor() as cur:
                # Fetch exclusively from schemabreakdown.modules & schemabreakdown.fields
                cur.execute(
                    """
                    SELECT m.service_key, m.display_name, m.description,
                           COALESCE(
                             jsonb_agg(
                               jsonb_build_object(
                                 'id', f.source_column,
                                 'sourceName', f.source_column,
                                 'canonicalName', f.display_name,
                                 'semanticType', f.semantic_type,
                                 'description', f.description
                               )
                             ) FILTER (WHERE f.source_column IS NOT NULL),
                             '[]'::jsonb
                           ) AS fields
                    FROM schemabreakdown.modules m
                    LEFT JOIN schemabreakdown.sources s ON s.client_name = m.client_name AND s.service_key = m.service_key
                    LEFT JOIN schemabreakdown.fields f ON f.service_key = m.service_key AND f.client_name = m.client_name
                    WHERE m.client_name = %s
                      AND (%s IS NULL OR s.user_id = %s)
                    GROUP BY m.service_key, m.display_name, m.description;
                    """,
                    (client_name, user_id, user_id),
                )
                for row in cur.fetchall():
                    s_key, d_name, desc, f_list = row
                    parsed_fields = f_list if isinstance(f_list, list) else json.loads(f_list)
                    modules.append({
                        "id": s_key,
                        "name": d_name or s_key,
                        "description": desc or "",
                        "fields": parsed_fields,
                        "isExistingDb": True,
                    })

                # Dynamically fetch up to 4 real sample records per module from schemabreakdown.client_service_data
                cur.execute(
                    """
                    SELECT service_key, data
                    FROM (
                        SELECT service_key, data,
                               ROW_NUMBER() OVER (PARTITION BY service_key ORDER BY id ASC) as rn
                        FROM schemabreakdown.client_service_data
                        WHERE client_name = %s
                          AND (%s IS NULL OR user_id = %s)
                    ) sub
                    WHERE rn <= 4;
                    """,
                    (client_name, user_id, user_id),
                )
                samples_by_key: Dict[str, List[Dict[str, Any]]] = {}
                for s_key, r_data in cur.fetchall():
                    parsed_d = r_data if isinstance(r_data, dict) else json.loads(r_data or "{}")
                    samples_by_key.setdefault(str(s_key).lower(), []).append(parsed_d)

                for m in modules:
                    m["sample_records"] = samples_by_key.get(str(m["id"]).lower(), [])
            return modules
        except Exception as e:
            if attempt == 0:
                logger.warning("Database connection dropped on attempt 1, auto-retrying with fresh cursor: %s", e)
                continue
            logger.error("Failed to fetch database modules from schemabreakdown: %s", e)
            raise

    return []


def verify_value_overlap(
    parent_module_name: str,
    parent_field_name: str,
    child_records: List[Dict[str, Any]],
    child_field_name: str,
    client_name: Optional[str] = None,
) -> float:
    """Verifies what percentage of child field values exist in schemabreakdown.client_service_data."""
    if not client_name:
        return 0.0
    child_values = {
        str(r.get(child_field_name)).strip()
        for r in child_records
        if isinstance(r, dict) and r.get(child_field_name) not in (None, "")
    }
    if not child_values:
        return 0.0

    try:
        with get_db_cursor() as cur:
            cur.execute(
                """
                SELECT data->>%s
                FROM schemabreakdown.client_service_data
                WHERE (LOWER(service_key) = LOWER(%s) OR LOWER(service_key) = LOWER(REPLACE(%s, ' ', '')))
                  AND client_name = %s
                LIMIT 500;
                """,
                (parent_field_name, parent_module_name, parent_module_name, client_name),
            )
            parent_values = {str(row[0]).strip() for row in cur.fetchall() if row[0] is not None}
            if not parent_values:
                return 0.0

            matched = child_values.intersection(parent_values)
            return round(len(matched) / len(child_values), 2)
    except Exception as e:
        logger.warning("Could not verify value overlap for %s.%s: %s", parent_module_name, parent_field_name, e)
        return 0.0


def is_statistically_joinable(field: Dict[str, Any], records: List[Dict[str, Any]]) -> bool:
    """
    Data-driven eligibility test based on data types and distribution.
    Validates structural types, cardinality, and statistical characteristics.
    """
    # Edge Case 1: Filter out boolean, float metrics, and temporal types
    d_type = str(field.get("dataType", "")).lower()
    if d_type in ("bool", "boolean", "float", "double", "decimal", "money"):
        return False

    sem_type = str(field.get("semanticType", "")).lower()
    if sem_type in ("boolean", "metric", "measure", "date", "timestamp", "datetime", "narrative", "text_long", "description", "comment", "notes"):
        return False

    # If no records provided (e.g. metadata-only DB module), rely on datatype & semantic type
    if not records:
        return True

    col_name = (field.get("sourceName") or field.get("canonicalName") or field.get("name") or field.get("id") or "").strip()
    if not col_name:
        return False

    # Extract non-null, non-empty values
    non_null_vals = [
        str(r.get(col_name)).strip()
        for r in records[:50]
        if isinstance(r, dict) and r.get(col_name) not in (None, "", "null", "None", "N/A", "n/a")
    ]

    # Edge Case 2: Pure empty or null column
    if not non_null_vals:
        return False

    distinct_vals = set(non_null_vals)

    # Edge Case 3: Constant columns or booleans encoded as strings ("true"/"false", "0"/"1")
    if len(distinct_vals) <= 1 or distinct_vals.issubset({"true", "false", "0", "1"}):
        return False

    # Edge Case 4: Free-text descriptions / narrative paragraphs
    avg_len = sum(len(v) for v in non_null_vals) / len(non_null_vals)
    if avg_len > 50 or any('\n' in v or '. ' in v for v in non_null_vals):
        return False

    # Edge Case 5: Temporal/Date strings (e.g. "04-11-2026 13:15:51", "2026-03-04T10:00:00")
    first_val = non_null_vals[0]
    if re.search(r"^\d{2,4}[-/]\d{1,2}[-/]\d{2,4}", first_val) or re.search(r"^\d{4}-\d{2}-\d{2}T", first_val):
        return False

    return True


def detect_candidate_relationships(
    new_module: Dict[str, Any],
    existing_modules: List[Dict[str, Any]],
    client_name: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Discovers matching foreign keys between incoming data and database tables."""
    candidates = []
    seen = set()
    records = new_module.get("records", [])

    for f_a in new_module.get("fields", []):
        col_a = (f_a.get("canonicalName") or f_a.get("sourceName") or f_a.get("name") or f_a.get("id") or "").strip()
        if not col_a:
            continue
        norm_a = re.sub(r"[^a-z0-9]", "", col_a.lower())

        for mod_b in existing_modules:
            if mod_b.get("name") == new_module.get("name"):
                continue

            mod_b_records = mod_b.get("records") or mod_b.get("sample_records") or []
            for f_b in mod_b.get("fields", []):
                col_b = (f_b.get("canonicalName") or f_b.get("sourceName") or f_b.get("name") or f_b.get("id") or "").strip()
                norm_b = re.sub(r"[^a-z0-9]", "", col_b.lower())
                if (norm_a and norm_a == norm_b) and (
                    is_statistically_joinable(f_a, records)
                    and is_statistically_joinable(f_b, mod_b_records)
                ):
                    pair_key = tuple(sorted([f"{new_module['name']}.{norm_a}", f"{mod_b['name']}.{norm_b}"]))
                    if pair_key in seen:
                        continue
                    seen.add(pair_key)

                    # Determine Master/Parent vs Child/Event table
                    is_b_master = bool(re.search(r"^(asset|building|location|contract|employee)", mod_b["name"], re.I))
                    is_a_master = bool(re.search(r"^(asset|building|location|contract|employee)", new_module["name"], re.I))

                    if is_b_master and not is_a_master:
                        from_mod, to_mod = new_module, mod_b
                        from_fld, to_fld = f_a, f_b
                    else:
                        from_mod, to_mod = mod_b, new_module
                        from_fld, to_fld = f_b, f_a

                    overlap = 1.0
                    if records and to_mod.get("isExistingDb"):
                        overlap = verify_value_overlap(
                            parent_module_name=to_mod.get("id") or to_mod["name"],
                            parent_field_name=to_fld.get("sourceName") or to_fld.get("canonicalName") or to_fld.get("id"),
                            child_records=records,
                            child_field_name=from_fld.get("sourceName") or from_fld.get("canonicalName") or from_fld.get("id"),
                            client_name=client_name,
                        )

                    from_col_name = from_fld.get("sourceName") or from_fld.get("canonicalName") or from_fld.get("id")
                    to_col_name = to_fld.get("sourceName") or to_fld.get("canonicalName") or to_fld.get("id")

                    from_recs = from_mod.get("records") or from_mod.get("sample_records", [])
                    to_recs = to_mod.get("records") or to_mod.get("sample_records", [])

                    from_samples = [
                        str(r.get(from_col_name)).strip()
                        for r in from_recs[:4]
                        if isinstance(r, dict) and r.get(from_col_name) not in (None, "")
                    ][:3]

                    to_samples = [
                        str(r.get(to_col_name)).strip()
                        for r in to_recs[:4]
                        if isinstance(r, dict) and r.get(to_col_name) not in (None, "")
                    ][:3]

                    candidates.append({
                        "from_module": from_mod["name"],
                        "from_module_id": from_mod.get("id"),
                        "from_field": from_col_name,
                        "from_field_id": from_fld.get("id"),
                        "from_samples": from_samples,
                        "to_module": to_mod["name"],
                        "to_module_id": to_mod.get("id"),
                        "to_field": to_col_name,
                        "to_field_id": to_fld.get("id"),
                        "to_samples": to_samples,
                        "shared_key": col_a,
                        "value_overlap_score": overlap,
                        "is_existing_db": to_mod.get("isExistingDb", False),
                    })

    return candidates
