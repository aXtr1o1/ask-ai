import json
import logging
import re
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

            client_name = payload.get("client_name") or "poc"
            field_map = {}
            for mod in payload.get("modules", []):
                if not mod.get("included", True):
                    continue

                mod_name = mod.get("name", "Default Module")
                service_key = mod.get("id") or mod_name.lower().replace(" ", "_")
                mod_desc = mod.get("description", "")
                records = mod.get("records", [])

                module_id = add_module_metadata(
                    cur,
                    source_id=source_id,
                    name=mod_name,
                    description=mod_desc,
                    source_ref=mod.get("sourceRef"),
                )

                # Sync to schemabreakdown.modules
                cur.execute(
                    """
                    INSERT INTO schemabreakdown.modules (client_name, service_key, display_name, description, record_count)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (client_name, service_key) DO UPDATE
                    SET display_name = EXCLUDED.display_name,
                        description = EXCLUDED.description,
                        record_count = EXCLUDED.record_count,
                        updated_at = NOW();
                    """,
                    (client_name, service_key, mod_name, mod_desc, len(records)),
                )

                for fld in mod.get("fields", []):
                    if not fld.get("included", True):
                        continue

                    source_col = fld.get("sourceName") or fld.get("canonicalName") or fld.get("id") or "field"
                    disp_name = fld.get("canonicalName") or fld.get("semanticName") or source_col
                    dt = fld.get("dataType", "string")
                    st = fld.get("semanticType", "other")
                    fld_desc = fld.get("description", "")
                    is_null = fld.get("isNullable", True)
                    is_mand = bool(fld.get("mandatory", False))
                    mand_reason = fld.get("mandatoryReason", "")
                    is_ident = st == "identifier" or bool(re.search(r"(tag|code|id|no|barcode|ref)$", source_col, re.I))

                    db_fld_id = add_field_metadata(
                        cur,
                        module_id=module_id,
                        source_name=source_col,
                        canonical_name=disp_name,
                        data_type=dt,
                        semantic_type=st,
                        description=fld_desc,
                        is_nullable=is_null,
                        source_path=fld.get("sourcePath"),
                    )
                    if fld.get("id"):
                        field_map[fld["id"]] = db_fld_id

                    if is_mand:
                        add_mandatory_field(cur, db_fld_id, mand_reason or "Required")

                    if fld.get("enums"):
                        add_enums(cur, db_fld_id, fld.get("enums"))

                    # Sync to schemabreakdown.fields (satisfies FK constraint for relationships)
                    cur.execute(
                        """
                        INSERT INTO schemabreakdown.fields (
                            client_name, service_key, source_column, display_name, data_type,
                            semantic_type, description, is_nullable, is_identifier, is_mandatory, mandatory_reason
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (client_name, service_key, source_column) DO UPDATE
                        SET display_name = EXCLUDED.display_name,
                            data_type = EXCLUDED.data_type,
                            semantic_type = EXCLUDED.semantic_type,
                            description = EXCLUDED.description,
                            is_nullable = EXCLUDED.is_nullable,
                            is_identifier = EXCLUDED.is_identifier,
                            is_mandatory = EXCLUDED.is_mandatory,
                            mandatory_reason = EXCLUDED.mandatory_reason;
                        """,
                        (client_name, service_key, source_col, disp_name, dt, st, fld_desc, is_null, is_ident, is_mand, mand_reason),
                    )

                if records:
                    add_data_records(cur, source_id, module_id, records)
                    # Sync to schemabreakdown.client_service_data
                    for r in records:
                        if isinstance(r, dict):
                            cur.execute(
                                """
                                INSERT INTO schemabreakdown.client_service_data (client_name, service_key, user_id, data)
                                VALUES (%s, %s, %s, %s);
                                """,
                                (client_name, service_key, user_id, json.dumps(r, default=str)),
                            )

            # Save confirmed relationships to schemabreakdown.relationships in exact DB format
            for rel in payload.get("relationships", []):
                from_mod = rel.get("fromModuleId") if (not rel.get("fromModuleName") or str(rel.get("fromModuleName", "")).lower().startswith("sheet")) else (rel.get("fromModuleName") or rel.get("fromModuleId") or "")
                from_col = rel.get("fromFieldName") or rel.get("fromFieldId") or ""
                to_mod = rel.get("toModuleId") if (not rel.get("toModuleName") or str(rel.get("toModuleName", "")).lower().startswith("sheet")) else (rel.get("toModuleName") or rel.get("toModuleId") or "")
                to_col = rel.get("toFieldName") or rel.get("toFieldId") or ""

                from_skey = str(from_mod).lower().replace(" ", "_")
                to_skey = str(to_mod).lower().replace(" ", "_")
                rel_type = str(rel.get("type", "many_to_one")).replace("-", "_")
                if rel_type not in ("many_to_one", "one_to_many", "one_to_one"):
                    rel_type = "many_to_one"

                status_raw = str(rel.get("status", "approved")).lower()
                rel_status = "approved" if status_raw in ("approved", "confirmed") else ("rejected" if status_raw == "rejected" else "suggested")
                rel_desc = rel.get("description", "")

                if from_skey and from_col and to_skey and to_col and not (from_skey == to_skey and from_col == to_col):
                    try:
                        cur.execute(
                            """
                            INSERT INTO schemabreakdown.relationships (
                                client_name, from_service_key, from_field, to_service_key, to_field,
                                relation_type, description, status
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (client_name, from_service_key, from_field, to_service_key, to_field) DO UPDATE
                            SET relation_type = EXCLUDED.relation_type,
                                description = EXCLUDED.description,
                                status = EXCLUDED.status;
                            """,
                            (client_name, from_skey, from_col, to_skey, to_col, rel_type, rel_desc, rel_status),
                        )
                        logger.info("Saved relationship: %s.%s -> %s.%s (%s)", from_skey, from_col, to_skey, to_col, rel_status)
                    except Exception as e:
                        logger.warning("Could not insert relationship %s.%s -> %s.%s: %s", from_skey, from_col, to_skey, to_col, e)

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
