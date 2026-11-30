import json
import logging
from typing import Any, List, Dict
from fastapi import APIRouter, HTTPException
from app.api.database.postgres_client import get_db_cursor

logger = logging.getLogger("route_module_metadata")
module_metadata_router = APIRouter(prefix="/module-metadata", tags=["module_metadata"])

def add_module_metadata(
    cur,
    source_id: int,
    name: str,
    description: str = "",
    source_ref: Any = None,
) -> int:
    ref_json = json.dumps({"sourceRef": source_ref} if isinstance(source_ref, str) else (source_ref or {}))
    cur.execute(
        """
        INSERT INTO schemabreakdown.module_metadata (source_id, name, description, source_ref)
        VALUES (%s, %s, %s, %s)
        RETURNING id;
        """,
        (source_id, name, description or "", ref_json),
    )
    return cur.fetchone()[0]


@module_metadata_router.get("/by-source/{source_id}", summary="Get modules for a source")
def get_modules_endpoint(source_id: int):
    try:
        with get_db_cursor() as cur:
            cur.execute(
                """
                SELECT id, source_id, name, description, source_ref
                FROM schemabreakdown.module_metadata
                WHERE source_id = %s
                ORDER BY id ASC;
                """,
                (source_id,),
            )
            rows = cur.fetchall()
            return {
                "success": True,
                "modules": [
                    {
                        "id": r[0],
                        "sourceId": r[1],
                        "name": r[2],
                        "description": r[3],
                        "sourceRef": r[4] if isinstance(r[4], dict) else json.loads(r[4] or "{}"),
                    }
                    for r in rows
                ],
            }
    except Exception as e:
        logger.error("Failed to fetch modules: %s", e)
        raise HTTPException(status_code=500, detail=str(e))
