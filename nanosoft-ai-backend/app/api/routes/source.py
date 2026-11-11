import json
import logging
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException, Query
from app.api.database.postgres_client import get_db_cursor
from .module_metadata import add_module_metadata
from .field_metadata import add_field_metadata
from .mandatory_fields import add_mandatory_field
from .enums import add_enums
from .data_records import add_data_records

logger = logging.getLogger("route_source")
source_router = APIRouter(prefix="/source", tags=["source"])

def add_source(
    cur,
    user_id: int,
    name: str,
    source_type: str,
    connection_config: Dict[str, Any],
    status: str = "semantic_confirmed",
    discovery_result: Any = None,
    semantic_draft: Any = None,
) -> int:
    st = source_type if source_type in {"api", "csv", "excel"} else "api"
    cur.execute(
        """
        INSERT INTO schemabreakdown.source (user_id, name, source_type, connection_config, status, discovery_result, semantic_draft)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        RETURNING id;
        """,
        (
            user_id,
            name,
            st,
            json.dumps(connection_config or {}),
            status,
            json.dumps(discovery_result or []),
            json.dumps(semantic_draft or []),
        ),
    )
    return cur.fetchone()[0]


@source_router.post("/save", summary="Persist complete source and all table records into PostgreSQL")
def save_source_endpoint(payload: Dict[str, Any], user_id: Optional[int] = Query(None)):
    try:
        with get_db_cursor(commit=True) as cur:
            user_id = user_id or 1

            source_id = add_source(
                cur,
                user_id=user_id,
                name=payload.get("name", "Untitled Source"),
                source_type=payload.get("type", "api"),
                connection_config=payload.get("connectionConfig") or {},
                status="semantic_confirmed",
                discovery_result=payload.get("modules") or [],
                semantic_draft=payload.get("relationships") or [],
            )

            field_map = {}
            for mod in payload.get("modules", []):
                if not mod.get("included", True):
                    continue

                module_id = add_module_metadata(
                    cur,
                    source_id=source_id,
                    name=mod.get("name", "Default Module"),
                    description=mod.get("description", ""),
                    source_ref=mod.get("sourceRef"),
                )

                for fld in mod.get("fields", []):
                    if not fld.get("included", True):
                        continue

                    db_fld_id = add_field_metadata(
                        cur,
                        module_id=module_id,
                        source_name=fld.get("sourceName") or fld.get("canonicalName") or "field",
                        canonical_name=fld.get("canonicalName") or "field",
                        data_type=fld.get("dataType", "string"),
                        semantic_type=fld.get("semanticType", "other"),
                        description=fld.get("description", ""),
                        is_nullable=fld.get("isNullable", True),
                        source_path=fld.get("sourcePath"),
                    )
                    if fld.get("id"):
                        field_map[fld["id"]] = db_fld_id

                    if fld.get("mandatory"):
                        add_mandatory_field(cur, db_fld_id, fld.get("mandatoryReason", "Required"))

                    if fld.get("enums"):
                        add_enums(cur, db_fld_id, fld.get("enums"))

                records = mod.get("records", [])
                if records:
                    add_data_records(cur, source_id, module_id, records)

            for rel in payload.get("relationships", []):
                from_id = field_map.get(rel.get("fromFieldId"))
                to_id = field_map.get(rel.get("toFieldId"))
                if from_id and to_id:
                    add_relationship(
                        cur,
                        source_id=source_id,
                        from_field_id=from_id,
                        to_field_id=to_id,
                        rel_type=rel.get("type", "many_to_one"),
                        description=rel.get("description", ""),
                    )

        logger.info(f"✅ Successfully saved source ID {source_id} to schemabreakdown")
        return {"success": True, "source_id": source_id, "name": payload.get("name")}
    except Exception as e:
        logger.error(f"❌ Failed to store source: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))



@source_router.get("/list", summary="List sources from schemabreakdown.source")
def list_sources_endpoint(user_id: Optional[int] = Query(None)):
    try:
        with get_db_cursor() as cur:
            if user_id:
                cur.execute(
                    """
                    SELECT id, user_id, name, source_type, connection_config, status, created_at, updated_at
                    FROM schemabreakdown.source
                    WHERE user_id = %s
                    ORDER BY updated_at DESC;
                    """,
                    (user_id,),
                )
            else:
                cur.execute(
                    """
                    SELECT id, user_id, name, source_type, connection_config, status, created_at, updated_at
                    FROM schemabreakdown.source
                    ORDER BY updated_at DESC;
                    """
                )
            rows = cur.fetchall()
            return {
                "success": True,
                "sources": [
                    {
                        "id": r[0],
                        "userId": r[1],
                        "name": r[2],
                        "type": r[3],
                        "connectionConfig": r[4] if isinstance(r[4], dict) else json.loads(r[4] or "{}"),
                        "status": r[5],
                        "createdAt": str(r[6]),
                        "updatedAt": str(r[7]),
                    }
                    for r in rows
                ],
            }
    except Exception as e:
        logger.error("Failed to list sources: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@source_router.delete("/{source_id}", summary="Delete source and cascaded children")
def delete_source_endpoint(source_id: int):
    try:
        with get_db_cursor(commit=True) as cur:
            cur.execute("DELETE FROM schemabreakdown.source WHERE id = %s RETURNING id;", (source_id,))
            if not cur.fetchone():
                raise HTTPException(status_code=404, detail="Source not found")
        return {"success": True, "deletedId": source_id}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to delete source: %s", e)
        raise HTTPException(status_code=500, detail=str(e))
