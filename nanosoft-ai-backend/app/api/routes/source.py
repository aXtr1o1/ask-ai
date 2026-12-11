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
                cur.execute(
                    "SELECT id FROM schemabreakdown.iqqra_auth_users WHERE LOWER(organization) = LOWER(%s) OR LOWER(full_name) = LOWER(%s) ORDER BY id ASC LIMIT 1;",
                    (client_name, client_name),
                )
                auth_row = cur.fetchone()
                if auth_row:
                    u_id = auth_row[0]
            if u_id is None:
                raise HTTPException(
                    status_code=400,
                    detail=f"User could not be resolved for client '{client_name}'. User must exist in schemabreakdown.iqqra_auth_users.",
                )
            user_id = int(u_id)

            field_map = {}
            module_skey_map = {}
            for mod in payload.get("modules", []):
                if not mod.get("included", True):
                    continue

                mod_name = mod.get("name", "Default Module")
                service_key = (mod.get("service_key") or mod.get("serviceKey") or mod.get("name") or mod.get("id") or "module").lower().replace(" ", "_")
                for mod_ref in (mod.get("id"), mod_name, mod.get("service_key"), mod.get("serviceKey"), service_key):
                    if mod_ref:
                        module_skey_map.setdefault(str(mod_ref).strip().lower(), service_key)
                mod_desc = mod.get("description", "")
                records = mod.get("records", [])

                # Satisfy foreign key in schemabreakdown.sources
                st = payload.get("type", "api")
                st = st if st in ("api", "csv", "excel") else "api"
                conn_cfg = dict(payload.get("connectionConfig") or {})
                if payload.get("id"):
                    conn_cfg.setdefault("sourceId", str(payload.get("id")))
                if payload.get("name"):
                    conn_cfg.setdefault("sourceName", str(payload.get("name")))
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
                        (client_name, service_key, mod_name, st, json.dumps(conn_cfg), user_id),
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

                    for fld_ref in (fld.get("id"), source_col, fld.get("source_column"), disp_name):
                        if fld_ref:
                            field_map.setdefault((service_key, str(fld_ref).strip().lower()), source_col)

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

            def _resolve_endpoint(mod_id: Any, mod_name: Any, fld_id: Any, fld_name: Any) -> tuple[str, str]:
                skey = (
                    module_skey_map.get(str(mod_id or "").strip().lower())
                    or module_skey_map.get(str(mod_name or "").strip().lower())
                    or str(mod_name or mod_id or "").strip().lower().replace(" ", "_")
                )
                col = (
                    field_map.get((skey, str(fld_id or "").strip().lower()))
                    or field_map.get((skey, str(fld_name or "").strip().lower()))
                    or str(fld_name or fld_id or "").strip()
                )
                return skey, col

            # Save confirmed relationships to schemabreakdown.relationships in exact DB format
            for rel in payload.get("relationships", []):
                from_skey, from_col = _resolve_endpoint(
                    rel.get("fromModuleId"), rel.get("fromModuleName"), rel.get("fromFieldId"), rel.get("fromFieldName")
                )
                to_skey, to_col = _resolve_endpoint(
                    rel.get("toModuleId"), rel.get("toModuleName"), rel.get("toFieldId"), rel.get("toFieldName")
                )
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
                       COALESCE(m.display_name, s.name) as display_name, COALESCE(m.record_count, 0) as record_count,
                       s.connection_config,
                       (SELECT COUNT(*) FROM schemabreakdown.fields f WHERE LOWER(f.client_name) = LOWER(s.client_name) AND LOWER(f.service_key) = LOWER(s.service_key)) as field_count
                FROM schemabreakdown.sources s
                LEFT JOIN schemabreakdown.modules m ON m.client_name = s.client_name AND m.service_key = s.service_key
                WHERE (%s IS NULL OR LOWER(s.client_name) = LOWER(%s))
                  AND (%s IS NULL OR s.user_id = %s)
                ORDER BY s.updated_at DESC;
                """,
                (c_name, c_name, u_id, u_id),
            )
            rows = cur.fetchall()
            grouped_sources: Dict[str, Dict[str, Any]] = {}
            for r in rows:
                conn_cfg = r[9] if isinstance(r[9], dict) else {}
                group_key = str(conn_cfg.get("sourceId") or r[0])
                mod_obj = {
                    "id": r[0],
                    "name": r[7],
                    "description": "",
                    "sourceRef": r[0],
                    "included": True,
                    "fields": [{} for _ in range(r[10])],
                    "records": [],
                    "recordCount": r[8],
                }
                if group_key not in grouped_sources:
                    grouped_sources[group_key] = {
                        "id": group_key,
                        "name": str(conn_cfg.get("sourceName") or r[1]),
                        "type": r[2] or "api",
                        "status": r[3] or "semantic_confirmed",
                        "connectionConfig": conn_cfg,
                        "modules": [mod_obj],
                        "relationships": [],
                        "createdAt": str(r[5]),
                        "updatedAt": str(r[6]),
                    }
                else:
                    grouped_sources[group_key]["modules"].append(mod_obj)
            return {
                "success": True,
                "sources": list(grouped_sources.values()),
            }
    except Exception as e:
        logger.error("Failed to list sources: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@source_router.get("/{source_id}", summary="Get full source detail with modules, fields, records and relationships from DB")
def get_source_detail_endpoint(source_id: str, client_name: Optional[str] = Query(None), user_id: Optional[int] = Query(None)):
    try:
        c_name = client_name if isinstance(client_name, str) else None
        u_id = user_id if isinstance(user_id, int) else None
        with get_db_cursor() as cur:
            cur.execute(
                """
                SELECT s.client_name, s.service_key, s.name, s.source_type, s.status, s.user_id, s.created_at, s.updated_at,
                       s.connection_config, COALESCE(m.display_name, s.name), COALESCE(m.description, ''), COALESCE(m.record_count, 0)
                FROM schemabreakdown.sources s
                LEFT JOIN schemabreakdown.modules m ON m.client_name = s.client_name AND m.service_key = s.service_key
                WHERE (LOWER(s.service_key) = LOWER(%s) OR LOWER(s.name) = LOWER(%s) OR LOWER(COALESCE(s.connection_config->>'sourceId', '')) = LOWER(%s))
                  AND (%s IS NULL OR LOWER(s.client_name) = LOWER(%s))
                  AND (%s IS NULL OR s.user_id = %s);
                """,
                (source_id, source_id, source_id, c_name, c_name, u_id, u_id),
            )
            src_rows = cur.fetchall()
            if not src_rows:
                raise HTTPException(status_code=404, detail=f"Source '{source_id}' not found.")

            first_row = src_rows[0]
            client_name_val = first_row[0]
            first_conn_cfg = first_row[8] if isinstance(first_row[8], dict) else {}
            resolved_source_id = str(first_conn_cfg.get("sourceId") or first_row[1])
            src_name = str(first_conn_cfg.get("sourceName") or first_row[2])
            src_type = first_row[3]
            src_status = first_row[4]
            src_created = first_row[6]
            src_updated = first_row[7]
            src_conn = first_conn_cfg
            resolved_client = client_name_val or c_name or "default"

            modules_list = []
            all_service_keys = []

            for src_row in src_rows:
                service_key = src_row[1]
                all_service_keys.append(service_key)
                src_display = src_row[9]
                src_desc = src_row[10]
                src_count = src_row[11]

                # Fetch fields
                cur.execute(
                    """
                    SELECT source_column, display_name, data_type, semantic_type, description, is_nullable, is_mandatory, mandatory_reason
                    FROM schemabreakdown.fields
                    WHERE LOWER(client_name) = LOWER(%s) AND LOWER(service_key) = LOWER(%s)
                    ORDER BY source_column ASC;
                    """,
                    (resolved_client, service_key),
                )
                field_rows = cur.fetchall()

                # Fetch enums
                cur.execute(
                    """
                    SELECT source_column, enum_value
                    FROM schemabreakdown.enums
                    WHERE LOWER(client_name) = LOWER(%s) AND LOWER(service_key) = LOWER(%s);
                    """,
                    (resolved_client, service_key),
                )
                enum_map: Dict[str, List[str]] = {}
                for ef_name, ef_val in cur.fetchall():
                    enum_map.setdefault(ef_name, []).append(ef_val)

                # Fetch sample records (up to 50)
                cur.execute(
                    """
                    SELECT data
                    FROM schemabreakdown.client_service_data
                    WHERE LOWER(client_name) = LOWER(%s) AND LOWER(service_key) = LOWER(%s)
                    LIMIT 50;
                    """,
                    (resolved_client, service_key),
                )
                records = [r[0] for r in cur.fetchall() if isinstance(r[0], dict)]

                fields = []
                for fr in field_rows:
                    col_name = fr[0]
                    samples = []
                    for rec in records[:10]:
                        if col_name in rec and rec[col_name] is not None:
                            val = rec[col_name]
                            if val not in samples:
                                samples.append(val)
                            if len(samples) >= 5:
                                break

                    fields.append({
                        "id": col_name,
                        "sourceName": col_name,
                        "sourcePath": None,
                        "canonicalName": col_name.lower().replace(" ", "_"),
                        "semanticName": fr[1] or col_name,
                        "dataType": fr[2] or "string",
                        "semanticType": fr[3] if fr[3] != "other" else None,
                        "description": fr[4] or "",
                        "isNullable": bool(fr[5]),
                        "mandatory": bool(fr[6]),
                        "mandatoryReason": fr[7] or "",
                        "enums": enum_map.get(col_name, []),
                        "samples": samples,
                        "included": True,
                        "aiSuggested": False,
                    })

                modules_list.append({
                    "id": service_key,
                    "name": src_display,
                    "description": src_desc,
                    "sourceRef": service_key,
                    "included": True,
                    "fields": fields,
                    "records": records,
                    "recordCount": src_count or len(records),
                })

            # Fetch relationships for all modules in this source
            lower_keys = [k.lower() for k in all_service_keys]
            cur.execute(
                """
                SELECT DISTINCT from_service_key, from_field, to_service_key, to_field, relation_type, description, status
                FROM schemabreakdown.relationships
                WHERE LOWER(client_name) = LOWER(%s)
                  AND (LOWER(from_service_key) = ANY(%s) OR LOWER(to_service_key) = ANY(%s));
                """,
                (resolved_client, lower_keys, lower_keys),
            )
            relationships = [
                {
                    "id": f"rel_{rr[0]}_{rr[1]}_{rr[2]}_{rr[3]}",
                    "fromModuleId": rr[0],
                    "fromFieldId": rr[1],
                    "toModuleId": rr[2],
                    "toFieldId": rr[3],
                    "type": rr[4],
                    "description": rr[5] or "",
                    "status": rr[6] or "approved",
                    "aiSuggested": False,
                }
                for rr in cur.fetchall()
            ]

            return {
                "id": resolved_source_id,
                "name": src_name,
                "type": src_type or "api",
                "status": src_status or "semantic_confirmed",
                "connectionConfig": src_conn or {},
                "modules": modules_list,
                "relationships": relationships,
                "createdAt": str(src_created),
                "updatedAt": str(src_updated),
            }
    except Exception as e:
        logger.error("Failed to get source detail for '%s': %s", source_id, e)
        raise HTTPException(status_code=500, detail=str(e))


@source_router.delete("/{source_id}", summary="Delete source and cascaded children")
def delete_source_endpoint(
    source_id: str,
    client_name: Optional[str] = Query(None),
    user_id: Optional[int] = Query(None),
):
    try:
        if not client_name or not client_name.strip():
            raise HTTPException(status_code=400, detail="client_name parameter is required to delete a source.")
        c_name = client_name.strip()
        user_filter = " AND user_id = %s" if user_id is not None else ""
        user_params = (user_id,) if user_id is not None else ()
        with get_db_cursor(commit=True) as cur:
            cur.execute(
                f"DELETE FROM schemabreakdown.sources WHERE LOWER(client_name) = LOWER(%s) AND LOWER(service_key) = LOWER(%s){user_filter} RETURNING service_key;",
                (c_name, source_id, *user_params),
            )
            row = cur.fetchone()
            if not row:
                cur.execute(
                    f"""
                    DELETE FROM schemabreakdown.sources
                    WHERE (client_name, service_key) = (
                        SELECT client_name, service_key
                        FROM schemabreakdown.sources
                        WHERE LOWER(client_name) = LOWER(%s) AND LOWER(name) = LOWER(%s){user_filter}
                        ORDER BY updated_at DESC
                        LIMIT 1
                    )
                    RETURNING service_key;
                    """,
                    (c_name, source_id, *user_params),
                )
                row = cur.fetchone()

            target_key = row[0] if row else source_id
            cur.execute(
                "DELETE FROM schemabreakdown.client_service_data WHERE LOWER(client_name) = LOWER(%s) AND LOWER(service_key) = LOWER(%s);",
                (c_name, target_key),
            )
            if not row and cur.rowcount == 0:
                raise HTTPException(status_code=404, detail=f"Source '{source_id}' not found.")
        return {"success": True, "deletedId": target_key}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to delete source: %s", e)
        raise HTTPException(status_code=500, detail=str(e))
