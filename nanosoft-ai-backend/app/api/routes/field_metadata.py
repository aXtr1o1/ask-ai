import logging
from typing import Optional, List, Dict
from fastapi import APIRouter, HTTPException
from app.api.database.postgres_client import get_db_cursor

logger = logging.getLogger("route_field_metadata")
field_metadata_router = APIRouter(prefix="/field-metadata", tags=["field_metadata"])

VALID_DATA_TYPES = {"string", "integer", "float", "boolean", "date", "timestamp", "unknown"}
VALID_SEMANTIC_TYPES = {
    "identifier", "name", "description", "status", "category", "date",
    "timestamp", "quantity", "currency", "email", "phone", "address",
    "flag", "foreign_key", "other"
}

def add_field_metadata(
    cur,
    module_id: int,
    source_name: str,
    canonical_name: str,
    data_type: str,
    semantic_type: str,
    description: str = "",
    is_nullable: bool = True,
    source_path: Optional[str] = None,
) -> int:
    dt = data_type if data_type in VALID_DATA_TYPES else "string"
    st = semantic_type if semantic_type in VALID_SEMANTIC_TYPES else "other"
    cur.execute(
        """
        INSERT INTO schemabreakdown.field_metadata
        (module_id, source_name, source_path, canonical_name, data_type, semantic_type, description, is_nullable)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id;
        """,
        (module_id, source_name, source_path, canonical_name, dt, st, description or "", is_nullable),
    )
    return cur.fetchone()[0]


@field_metadata_router.get("/by-module/{module_id}", summary="Get fields for a module")
def get_fields_endpoint(module_id: int):
    try:
        with get_db_cursor() as cur:
            cur.execute(
                """
                SELECT id, module_id, source_name, source_path, canonical_name, data_type, semantic_type, description, is_nullable
                FROM schemabreakdown.field_metadata
                WHERE module_id = %s
                ORDER BY id ASC;
                """,
                (module_id,),
            )
            rows = cur.fetchall()
            return {
                "success": True,
                "fields": [
                    {
                        "id": r[0],
                        "moduleId": r[1],
                        "sourceName": r[2],
                        "sourcePath": r[3],
                        "canonicalName": r[4],
                        "dataType": r[5],
                        "semanticType": r[6],
                        "description": r[7],
                        "isNullable": r[8],
                    }
                    for r in rows
                ],
            }
    except Exception as e:
        logger.error("Failed to fetch fields: %s", e)
        raise HTTPException(status_code=500, detail=str(e))
