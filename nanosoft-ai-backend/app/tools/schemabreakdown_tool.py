import logging
from typing import Any, Dict, List, Optional
from app.api.database.postgres_client import get_db_cursor

logger = logging.getLogger("schemabreakdown_tool")


def query_single_row_records(
    module_id: int,
    filters: Optional[Dict[str, Any]] = None,
    keyword: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> Dict[str, Any]:
    """
    Queries schemabreakdown.data_records (Single-Row JSONB array).
    Extracts paginated and filtered items directly in PostgreSQL.
    """
    logger.info("🔍 [schemabreakdown_tool] Querying module_id=%s | limit=%s | offset=%s", module_id, limit, offset)
    with get_db_cursor() as cur:
        # 1. Total count inside the single row
        cur.execute(
            "SELECT jsonb_array_length(data) FROM schemabreakdown.data_records WHERE module_id = %s;",
            (module_id,),
        )
        cnt = cur.fetchone()
        total_count = cnt[0] if cnt else 0

        # 2. Build dynamic filter conditions for the single row
        conditions = ["module_id = %s"]
        params: List[Any] = [module_id]

        if filters:
            for k, v in filters.items():
                if v is not None and str(v).strip():
                    conditions.append("elem.value->>%s ILIKE %s")
                    params.append(str(k))
                    params.append(f"%{v}%")

        if keyword:
            conditions.append("elem.value::text ILIKE %s")
            params.append(f"%{keyword}%")

        sql = f"""
            SELECT elem.value
            FROM schemabreakdown.data_records,
                 jsonb_array_elements(data) AS elem
            WHERE {" AND ".join(conditions)}
            LIMIT %s OFFSET %s;
        """
        params.extend([limit, offset])
        cur.execute(sql, params)
        rows = [r[0] for r in cur.fetchall()]

        logger.info("✅ [schemabreakdown_tool] Fetched %d items (total in single row: %d)", len(rows), total_count)
        return {
            "total": total_count,
            "count": len(rows),
            "records": rows,
        }


def schemabreakdown_tool(
    status: Optional[str] = None,
    building: Optional[str] = None,
    equipment_name: Optional[str] = None,
    floor: Optional[str] = None,
    keyword: Optional[str] = None,
    limit: Optional[int] = 100,
    offset: Optional[int] = 0,
    **kwargs: Any,
) -> Dict[str, Any]:
    """
    Directly queries schemabreakdown.data_records for Module 1000 (Assets).
    Strictly queries schemabreakdown schema, never public schema.
    """
    filters = {}
    if status:
        filters["StatusName"] = status
    if building:
        filters["BuildingName"] = building
    if equipment_name:
        filters["EquipmentName"] = equipment_name
    if floor:
        filters["FloorName"] = floor

    res = query_single_row_records(
        module_id=1000,
        filters=filters,
        keyword=keyword,
        limit=limit or 100,
        offset=offset or 0,
    )
    return {
        "p_list": res["records"],
        "p_count": res["total"],
    }

