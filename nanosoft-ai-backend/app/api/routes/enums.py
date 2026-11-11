import logging
from typing import List, Any
from fastapi import APIRouter, HTTPException
from app.api.database.postgres_client import get_db_cursor

logger = logging.getLogger("route_enums")
enums_router = APIRouter(prefix="/enums", tags=["enums"])

def add_enums(cur, field_id: int, enums: List[Any]):
    for item in enums:
        val = item.get("value") if isinstance(item, dict) else str(item)
        desc = item.get("description") if isinstance(item, dict) else None
        if val:
            cur.execute(
                """
                INSERT INTO schemabreakdown.enums (field_id, value, description)
                VALUES (%s, %s, %s)
                ON CONFLICT (field_id, value) DO NOTHING;
                """,
                (field_id, str(val), desc),
            )


@enums_router.get("/by-field/{field_id}", summary="Get enum options for a field")
def get_enums_endpoint(field_id: int):
    try:
        with get_db_cursor() as cur:
            cur.execute(
                "SELECT id, field_id, value, description FROM schemabreakdown.enums WHERE field_id = %s;",
                (field_id,),
            )
            rows = cur.fetchall()
            return {
                "success": True,
                "enums": [{"id": r[0], "fieldId": r[1], "value": r[2], "description": r[3]} for r in rows],
            }
    except Exception as e:
        logger.error("Failed to fetch enums: %s", e)
        raise HTTPException(status_code=500, detail=str(e))
