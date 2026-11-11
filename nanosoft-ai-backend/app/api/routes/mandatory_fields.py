import logging
from fastapi import APIRouter, HTTPException
from app.api.database.postgres_client import get_db_cursor

logger = logging.getLogger("route_mandatory_fields")
mandatory_fields_router = APIRouter(prefix="/mandatory-fields", tags=["mandatory_fields"])

def add_mandatory_field(cur, field_id: int, reason: str = "Required business attribute") -> int:
    cur.execute(
        """
        INSERT INTO schemabreakdown.mandatory_fields (field_id, reason)
        VALUES (%s, %s)
        ON CONFLICT (field_id) DO UPDATE SET reason = EXCLUDED.reason
        RETURNING id;
        """,
        (field_id, reason),
    )
    return cur.fetchone()[0]


@mandatory_fields_router.get("/by-field/{field_id}", summary="Get mandatory rule for a field")
def get_mandatory_endpoint(field_id: int):
    try:
        with get_db_cursor() as cur:
            cur.execute(
                "SELECT id, field_id, reason FROM schemabreakdown.mandatory_fields WHERE field_id = %s;",
                (field_id,),
            )
            row = cur.fetchone()
            if not row:
                return {"success": True, "mandatory": None}
            return {"success": True, "mandatory": {"id": row[0], "fieldId": row[1], "reason": row[2]}}
    except Exception as e:
        logger.error("Failed to fetch mandatory field: %s", e)
        raise HTTPException(status_code=500, detail=str(e))
