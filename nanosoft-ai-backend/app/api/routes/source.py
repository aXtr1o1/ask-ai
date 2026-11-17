import json
import logging
import re
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException, Query
from app.api.database.postgres_client import get_db_cursor
from .enums import add_enums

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
            client_name = (
                payload.get("client_name")
                or payload.get("clientName")
                or payload.get("organization")
                or "poc"
            ).strip()

            # Auto-resolve user_id from schemabreakdown.iqqra_auth_users for this organization
            raw_uid = user_id if isinstance(user_id, int) or (isinstance(user_id, str) and user_id.isdigit()) else None
            u_id = raw_uid or payload.get("user_id") or payload.get("userId")
            if u_id is None and client_name:
                try:
                    cur.execute(
                        "SELECT id FROM schemabreakdown.iqqra_auth_users WHERE LOWER(organization) = LOWER(%s) OR LOWER(full_name) = LOWER(%s) ORDER BY id ASC LIMIT 1;",
                        (client_name, client_name),
                    )
                    auth_row = cur.fetchone()
                    if auth_row:
                        u_id = auth_row[0]
                except Exception as e:
                    logger.warning("Could not auto-resolve user_id for client '%s': %s", client_name, e)
            if u_id is None:
                raise HTTPException(
                    status_code=400,
                    detail=f"User could not be resolved for client '{client_name}'. User must exist in schemabreakdown.iqqra_auth_users.",
                )
            user_id = int(u_id)

            field_map = {}
            for mod in payload.get("modules", []):
                if not mod.get("included", True):
                    continue

                mod_name = mod.get("name", "Default Module")
                service_key = (mod.get("service_key") or mod.get("serviceKey") or mod.get("name") or mod.get("id") or "module").lower().replace(" ", "_")
                mod_desc = mod.get("description", "")
                records = mod.get("records", [])

                # Satisfy foreign key in schemabreakdown.sources
                st = payload.get("type", "api")
                st = st if st in ("api", "csv", "excel") else "api"
                try:
                    cur.execute(
                        """
                        INSERT INTO schemabreakdown.sources (client_name, service_key, name, source_type, connection_config, status, user_id, created_at, updated_at)
                        VALUES (%s, %s, %s, %s, %s, 'active', %s, NOW(), NOW())
                        ON CONFLICT (client_name, service_key) DO UPDATE
                        SET name = EXCLUDED.name,
                            source_type = EXCLUDED.source_type,
                            connection_config = EXCLUDED.connection_config,
                            status = EXCLUDED.status,
                            user_id = EXCLUDED.user_id,
                            updated_at = NOW();
                        """,
                        (client_name, service_key, mod_name, st, json.dumps(payload.get("connectionConfig") or {}), user_id),
                    )
                except Exception as e:
                    logger.warning("Could not upsert into schemabreakdown.sources: %s", e)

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

                    source_col = (
                        fld.get("sourceName")
                        or fld.get("source_column")
                        or fld.get("canonicalName")
                        or fld.get("id")
                        or "field"
                    )
                    disp_name = (
                        fld.get("canonicalName")
                        or fld.get("display_name")
                        or fld.get("semanticName")
                        or source_col
                    )

                    # Normalize data_type to strictly satisfy fields_data_type_check:
                    # CHECK (data_type = ANY (ARRAY['string', 'integer', 'float', 'boolean', 'date', 'datetime']))
                    raw_dt = str(fld.get("dataType") or fld.get("data_type") or "string").lower().strip()
                    if raw_dt in ("int", "int2", "int4", "int8", "bigint", "smallint", "integer"):
                        dt = "integer"
                    elif raw_dt in ("float", "float4", "float8", "double", "decimal", "numeric", "real", "number"):
                        dt = "float"
                    elif raw_dt in ("bool", "boolean"):
                        dt = "boolean"
                    elif raw_dt in ("date",):
                        dt = "date"
                    elif raw_dt in ("datetime", "timestamp", "timestamptz"):
                        dt = "datetime"
                    else:
                        dt = "string"

                    st_val = fld.get("semanticType") or fld.get("semantic_type") or "other"
                    fld_desc = fld.get("description") or ""
                    is_null = bool(fld.get("isNullable", fld.get("is_nullable", True)))
                    is_mand = bool(fld.get("mandatory", fld.get("is_mandatory", False)))
                    mand_reason = fld.get("mandatoryReason") or fld.get("mandatory_reason") or ""
                    is_ident = bool(
                        fld.get("isIdentifier", fld.get("is_identifier", False))
                        or st_val == "identifier"
                        or re.search(r"(tag|code|id|no|barcode|ref)$", source_col, re.I)
                    )

                    # Sync to schemabreakdown.fields (satisfies constraint for relationships)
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
                        (client_name, service_key, source_col, disp_name, dt, st_val, fld_desc, is_null, is_ident, is_mand, mand_reason),
                    )

                    if fld.get("enums"):
                        add_enums(cur, client_name, service_key, source_col, fld.get("enums"))

                if records:
                    # Clear stale records on re-upload for this client & service_key
                    try:
                        cur.execute(
                            "DELETE FROM schemabreakdown.client_service_data WHERE LOWER(client_name) = LOWER(%s) AND LOWER(service_key) = LOWER(%s);",
                            (client_name, service_key),
                        )
                    except Exception as e:
                        logger.warning("Could not clear stale client_service_data: %s", e)

                    # Sync to schemabreakdown.client_service_data (multiple rows, row-by-row)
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
                    cur.execute("SAVEPOINT rel_savepoint;")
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
                        cur.execute("RELEASE SAVEPOINT rel_savepoint;")
                        logger.info("Saved relationship: %s.%s -> %s.%s (%s)", from_skey, from_col, to_skey, to_col, rel_status)
                    except Exception as e:
                        cur.execute("ROLLBACK TO SAVEPOINT rel_savepoint;")
                        logger.warning("Could not insert relationship %s.%s -> %s.%s: %s", from_skey, from_col, to_skey, to_col, e)

        src_name = payload.get("name", "Untitled Source")
        logger.info(f"✅ Successfully saved source '{src_name}' to schemabreakdown")
        return {"success": True, "source_id": src_name, "name": src_name}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to store source: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))



@source_router.get("/list", summary="List sources from schemabreakdown.sources")
def list_sources_endpoint(client_name: Optional[str] = Query(None), user_id: Optional[int] = Query(None)):
    try:
        c_name = client_name if isinstance(client_name, str) else None
        u_id = user_id if isinstance(user_id, int) else None
        with get_db_cursor() as cur:
            cur.execute(
                """
                SELECT s.service_key, s.name, s.source_type, s.status, s.user_id, s.created_at, s.updated_at,
                       COALESCE(m.display_name, s.name) as display_name, COALESCE(m.record_count, 0) as record_count
                FROM schemabreakdown.sources s
                LEFT JOIN schemabreakdown.modules m ON m.client_name = s.client_name AND m.service_key = s.service_key
                WHERE (%s IS NULL OR LOWER(s.client_name) = LOWER(%s))
                  AND (%s IS NULL OR s.user_id = %s)
                ORDER BY s.updated_at DESC;
                """,
                (c_name, c_name, u_id, u_id),
            )
            rows = cur.fetchall()
            return {
                "success": True,
                "sources": [
                    {
                        "id": r[0],
                        "service_key": r[0],
                        "name": r[1],
                        "type": r[2],
                        "status": r[3],
                        "userId": r[4],
                        "createdAt": str(r[5]),
                        "updatedAt": str(r[6]),
                        "displayName": r[7],
                        "recordCount": r[8],
                    }
                    for r in rows
                ],
            }
    except Exception as e:
        logger.error("Failed to list sources: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@source_router.delete("/{source_id}", summary="Delete source and cascaded children")
def delete_source_endpoint(source_id: str, client_name: Optional[str] = Query(None)):
    try:
        c_name = client_name or "poc"
        with get_db_cursor(commit=True) as cur:
            cur.execute(
                "DELETE FROM schemabreakdown.client_service_data WHERE LOWER(client_name) = LOWER(%s) AND LOWER(service_key) = LOWER(%s);",
                (c_name, source_id),
            )
            cur.execute(
                "DELETE FROM schemabreakdown.sources WHERE LOWER(client_name) = LOWER(%s) AND LOWER(service_key) = LOWER(%s) RETURNING service_key;",
                (c_name, source_id),
            )
            if not cur.fetchone():
                cur.execute(
                    "DELETE FROM schemabreakdown.sources WHERE LOWER(client_name) = LOWER(%s) AND LOWER(name) = LOWER(%s) RETURNING service_key;",
                    (c_name, source_id),
                )
        return {"success": True, "deletedId": source_id}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to delete source: %s", e)
        raise HTTPException(status_code=500, detail=str(e))
