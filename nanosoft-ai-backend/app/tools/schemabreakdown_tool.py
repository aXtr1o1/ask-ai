"""
schemabreakdown_tool.py — Universal database retrieval tool for all user-uploaded dynamic datasets.
Calls schemabreakdown.sp_universal_query_v2 against public.client_service_data with metadata whitelisting.
"""
import json
import logging
from typing import Any, Dict, List, Optional, Union
from app.api.database.postgres_client import get_db_cursor

logger = logging.getLogger("schemabreakdown_tool")


def query_dynamic_records(
    client_name: str,
    service_key: str,
    filters: Optional[Union[List[Dict[str, Any]], Dict[str, Any]]] = None,
    sort_by: Optional[str] = None,
    sort_dir: str = "DESC",
    limit: Optional[int] = None,
    offset: int = 0,
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Executes a structured query against public.client_service_data using the universal SP v2.
    Returns: {"p_list": [...rows...], "p_count": total_int}
    """
    # Normalize filters into an array of objects: [{"field": ..., "op": ..., "val": ...}]
    structured_filters: List[Dict[str, Any]] = []
    if isinstance(filters, dict):
        for k, v in filters.items():
            if v is not None and str(v).strip():
                if isinstance(v, (list, tuple)):
                    structured_filters.append({"field": k, "op": "in", "val": list(v)})
                else:
                    structured_filters.append({"field": k, "op": "eq", "val": str(v)})
    elif isinstance(filters, list):
        for item in filters:
            if isinstance(item, dict) and "field" in item and "val" in item:
                structured_filters.append({
                    "field": item["field"],
                    "op": item.get("op", "eq"),
                    "val": item["val"],
                })

    logger.info(
        "🔍 [dynamic_tool] Querying client='%s' service='%s' | user_id=%s | filters=%d | limit=%s | sort=%s",
        client_name, service_key, user_id, len(structured_filters), limit, sort_by
    )

    try:
        with get_db_cursor() as cur:
            cur.execute(
                """
                SELECT schemabreakdown.sp_universal_query_v2(
                    %s, %s, %s, %s::jsonb, %s, %s, %s, %s
                );
                """,
                (
                    client_name,
                    service_key,
                    user_id,
                    json.dumps(structured_filters),
                    sort_by,
                    sort_dir.upper() if sort_dir else "DESC",
                    limit,
                    offset,
                ),
            )
            row = cur.fetchone()
            if row and row[0]:
                payload = row[0]
                if isinstance(payload, str):
                    payload = json.loads(payload)
                return {
                    "p_list": payload.get("p_list") or [],
                    "p_count": payload.get("p_count") or 0,
                }
            return {"p_list": [], "p_count": 0}

    except Exception as e:
        logger.error(
            "❌ [dynamic_tool] Query failed for client='%s' service='%s' user_id=%s: %s",
            client_name, service_key, user_id, e
        )
        return {"p_list": [], "p_count": 0}


def schemabreakdown_tool(
    client_name: str,
    service_key: str = "default",
    filters: Optional[Dict[str, Any]] = None,
    limit: Optional[int] = 100,
    offset: Optional[int] = 0,
    **kwargs: Any,
) -> Dict[str, Any]:
    """Compatibility wrapper calling query_dynamic_records."""
    return query_dynamic_records(
        client_name=client_name,
        service_key=service_key,
        filters=filters,
        limit=limit,
        offset=offset or 0,
    )
