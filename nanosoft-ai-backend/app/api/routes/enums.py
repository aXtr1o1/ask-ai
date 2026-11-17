import logging
from typing import List, Any
from fastapi import APIRouter, HTTPException
from app.api.database.postgres_client import get_db_cursor

logger = logging.getLogger("route_enums")
enums_router = APIRouter(prefix="/enums", tags=["enums"])

def add_enums(cur, client_name: str, service_key: str, source_column: str, enums: List[Any]):
    for item in enums:
        val = item.get("value") if isinstance(item, dict) else str(item)
        if val and str(val).strip():
            cur.execute(
                """
                INSERT INTO schemabreakdown.enums (client_name, service_key, source_column, enum_value)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (client_name, service_key, source_column, enum_value) DO NOTHING;
                """,
                (client_name, service_key, source_column, str(val).strip()),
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
