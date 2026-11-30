import json
import logging
from typing import List, Dict, Any
from fastapi import APIRouter, HTTPException, Query
import psycopg2.extras
from app.api.database.postgres_client import get_db_cursor

logger = logging.getLogger("route_data_records")
data_records_router = APIRouter(prefix="/data-records", tags=["data_records"])

def add_data_records(
    cur,
    source_id: int,
    module_id: int,
    records: List[Dict[str, Any]],
    page_size: int = 500,
) -> int:
    if not records:
        return 0
    cur.execute(
        """
        INSERT INTO schemabreakdown.data_records (source_id, module_id, data)
        VALUES (%s, %s, %s::jsonb);
        """,
        (source_id, module_id, json.dumps(records)),
    )
    return 1


@data_records_router.get("/by-module/{module_id}", summary="Get data records for a module")
def get_records_endpoint(module_id: int, limit: int = Query(100), offset: int = Query(0)):
    try:
        with get_db_cursor() as cur:
            cur.execute("SELECT jsonb_array_length(data) FROM schemabreakdown.data_records WHERE module_id = %s;", (module_id,))
            count_row = cur.fetchone()
            total_count = count_row[0] if count_row else 0

            cur.execute(
                """
                SELECT elem.value
                FROM schemabreakdown.data_records,
                     jsonb_array_elements(data) AS elem
                WHERE module_id = %s
                LIMIT %s OFFSET %s;
                """,
                (module_id, limit, offset),
            )
            rows = cur.fetchall()
            return {
                "success": True,
                "total": total_count,
                "count": len(rows),
                "records": [r[0] for r in rows],
            }
    except Exception as e:
        logger.error("Failed to fetch data records: %s", e)
        raise HTTPException(status_code=500, detail=str(e))
