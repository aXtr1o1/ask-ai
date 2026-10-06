"""
Repository layer for schemabreakdown.

All database operations for the schemabreakdown schema:
  - Source CRUD
  - Transactional metadata persistence (modules, fields, enums, mandatory, relationships)
  - High-performance bulk data record ingestion
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from psycopg2.extras import execute_values

from app.api.database.postgres_client import get_db_cursor

logger = logging.getLogger("schemabreakdown.repository")

# Schema prefix
_S = "schemabreakdown"

# Batch size for bulk inserts
_BATCH_SIZE = 2000


# =============================================================================
# SOURCE CRUD
# =============================================================================

def create_source(
    user_id: int,
    name: str,
    source_type: str,
    connection_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Insert a new source row and return it."""
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            f"""
            INSERT INTO {_S}.source (user_id, name, source_type, connection_config)
            VALUES (%s, %s, %s, %s)
            RETURNING id, user_id, name, source_type, connection_config,
                      status, discovery_result, semantic_draft,
                      created_at, updated_at
            """,
            (
                user_id,
                name,
                source_type,
                json.dumps(connection_config or {}),
            ),
        )
        row = cur.fetchone()

    return _source_row_to_dict(row)


def get_source(source_id: int) -> dict[str, Any] | None:
    """Fetch a single source by ID."""
    with get_db_cursor() as cur:
        cur.execute(
            f"""
            SELECT id, user_id, name, source_type, connection_config,
                   status, discovery_result, semantic_draft,
                   created_at, updated_at
            FROM {_S}.source
            WHERE id = %s
            """,
            (source_id,),
        )
        row = cur.fetchone()

    if row is None:
        return None

    return _source_row_to_dict(row)


def get_sources_by_user(user_id: int) -> list[dict[str, Any]]:
    """Fetch all sources for a given user."""
    with get_db_cursor() as cur:
        cur.execute(
            f"""
            SELECT id, user_id, name, source_type, connection_config,
                   status, discovery_result, semantic_draft,
                   created_at, updated_at
            FROM {_S}.source
            WHERE user_id = %s
            ORDER BY created_at DESC
            """,
            (user_id,),
        )
        rows = cur.fetchall()

    return [_source_row_to_dict(row) for row in rows]


def update_source_status(source_id: int, status: str) -> None:
    """Update source status."""
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            f"""
            UPDATE {_S}.source
            SET status = %s, updated_at = NOW()
            WHERE id = %s
            """,
            (status, source_id),
        )


def update_source_discovery(
    source_id: int,
    discovery_result: dict[str, Any],
) -> None:
    """Store discovery result JSON on the source row."""
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            f"""
            UPDATE {_S}.source
            SET discovery_result = %s, updated_at = NOW()
            WHERE id = %s
            """,
            (json.dumps(discovery_result, default=str), source_id),
        )


def update_source_semantic_draft(
    source_id: int,
    semantic_draft: dict[str, Any],
) -> None:
    """Store semantic analysis draft JSON on the source row."""
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            f"""
            UPDATE {_S}.source
            SET semantic_draft = %s, status = 'understood', updated_at = NOW()
            WHERE id = %s
            """,
            (json.dumps(semantic_draft, default=str), source_id),
        )


def delete_source(source_id: int) -> None:
    """Delete a source and all related data (cascades via FK)."""
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            f"DELETE FROM {_S}.source WHERE id = %s",
            (source_id,),
        )


# =============================================================================
# METADATA PERSISTENCE (Transactional)
# =============================================================================

def persist_semantic_metadata(
    source_id: int,
    analysis: dict[str, Any],
) -> dict[str, Any]:
    """
    Persist confirmed semantic analysis into all metadata tables.

    This is a single transaction that:
      1. Clears any existing metadata for this source
      2. Inserts module_metadata → field_metadata → enums → mandatory_fields
      3. Inserts relationships

    Parameters
    ----------
    source_id : int
        The source row ID.
    analysis : dict
        A SemanticAnalysis-compatible dict with keys:
        modules, fields, enums, mandatory_fields, relationships.

    Returns
    -------
    dict
        Summary counts of inserted rows.
    """
    with get_db_cursor(commit=True) as cur:
        # Clear existing metadata for this source (cascade handles children)
        cur.execute(
            f"DELETE FROM {_S}.relationships WHERE source_id = %s",
            (source_id,),
        )
        cur.execute(
            f"DELETE FROM {_S}.module_metadata WHERE source_id = %s",
            (source_id,),
        )

        # -----------------------------------------------------------------
        # 1. Modules
        # -----------------------------------------------------------------
        modules = analysis.get("modules", [])
        module_id_map: dict[str, int] = {}  # module_name -> module_id

        for module in modules:
            module_name = module["module_name"]
            description = module.get("description")
            source_ref = module.get("source_ref", {})

            cur.execute(
                f"""
                INSERT INTO {_S}.module_metadata (source_id, name, description, source_ref)
                VALUES (%s, %s, %s, %s)
                RETURNING id
                """,
                (source_id, module_name, description, json.dumps(source_ref)),
            )
            module_id_map[module_name] = cur.fetchone()[0]

        logger.info(
            "[Repository] Inserted %d modules for source %d",
            len(module_id_map), source_id,
        )

        # -----------------------------------------------------------------
        # 2. Fields
        # -----------------------------------------------------------------
        fields = analysis.get("fields", [])
        field_id_map: dict[str, int] = {}  # "module_name.source_name" -> field_id
        field_count = 0

        for field in fields:
            module_name = field["module_name"]
            module_id = module_id_map.get(module_name)

            if module_id is None:
                logger.warning(
                    "[Repository] Skipping field '%s' — module '%s' not found",
                    field["source_name"], module_name,
                )
                continue

            cur.execute(
                f"""
                INSERT INTO {_S}.field_metadata
                    (module_id, source_name, source_path, canonical_name,
                     data_type, semantic_type, description, is_nullable)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    module_id,
                    field["source_name"],
                    field.get("source_path"),
                    field["canonical_name"],
                    field["data_type"],
                    field.get("semantic_type"),
                    field.get("description"),
                    field.get("is_nullable", True),
                ),
            )
            field_id = cur.fetchone()[0]
            field_key = f"{module_name}.{field['source_name']}"
            field_id_map[field_key] = field_id
            field_count += 1

        logger.info(
            "[Repository] Inserted %d fields for source %d",
            field_count, source_id,
        )

        # -----------------------------------------------------------------
        # 3. Enums
        # -----------------------------------------------------------------
        enums = analysis.get("enums", [])
        enum_count = 0

        for enum in enums:
            field_key = f"{enum['module_name']}.{enum['field_name']}"
            field_id = field_id_map.get(field_key)

            if field_id is None:
                logger.warning(
                    "[Repository] Skipping enum — field '%s' not found",
                    field_key,
                )
                continue

            cur.execute(
                f"""
                INSERT INTO {_S}.enums (field_id, value, description)
                VALUES (%s, %s, %s)
                ON CONFLICT (field_id, value) DO NOTHING
                """,
                (field_id, str(enum["value"]), enum.get("description")),
            )
            enum_count += 1

        logger.info(
            "[Repository] Inserted %d enums for source %d",
            enum_count, source_id,
        )

        # -----------------------------------------------------------------
        # 4. Mandatory fields
        # -----------------------------------------------------------------
        mandatory_fields = analysis.get("mandatory_fields", [])
        mandatory_count = 0

        for mf in mandatory_fields:
            field_key = f"{mf['module_name']}.{mf['field_name']}"
            field_id = field_id_map.get(field_key)

            if field_id is None:
                logger.warning(
                    "[Repository] Skipping mandatory — field '%s' not found",
                    field_key,
                )
                continue

            cur.execute(
                f"""
                INSERT INTO {_S}.mandatory_fields (field_id, reason)
                VALUES (%s, %s)
                ON CONFLICT (field_id) DO NOTHING
                """,
                (field_id, mf.get("reason")),
            )
            mandatory_count += 1

        logger.info(
            "[Repository] Inserted %d mandatory fields for source %d",
            mandatory_count, source_id,
        )

        # -----------------------------------------------------------------
        # 5. Relationships
        # -----------------------------------------------------------------
        relationships = analysis.get("relationships", [])
        rel_count = 0

        for rel in relationships:
            from_key = f"{rel['from_module']}.{rel['from_field']}"
            to_key = f"{rel['to_module']}.{rel['to_field']}"

            from_field_id = field_id_map.get(from_key)
            to_field_id = field_id_map.get(to_key)

            if from_field_id is None or to_field_id is None:
                logger.warning(
                    "[Repository] Skipping relationship '%s -> %s' — "
                    "field IDs not found",
                    from_key, to_key,
                )
                continue

            cur.execute(
                f"""
                INSERT INTO {_S}.relationships
                    (source_id, from_field_id, to_field_id,
                     relationship_type, description)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (from_field_id, to_field_id) DO NOTHING
                """,
                (
                    source_id,
                    from_field_id,
                    to_field_id,
                    rel["relationship_type"],
                    rel.get("description"),
                ),
            )
            rel_count += 1

        logger.info(
            "[Repository] Inserted %d relationships for source %d",
            rel_count, source_id,
        )

        # Update source status
        cur.execute(
            f"""
            UPDATE {_S}.source
            SET status = 'semantic_confirmed', updated_at = NOW()
            WHERE id = %s
            """,
            (source_id,),
        )

    return {
        "modules": len(module_id_map),
        "fields": field_count,
        "enums": enum_count,
        "mandatory_fields": mandatory_count,
        "relationships": rel_count,
    }


# =============================================================================
# DATA RECORDS — BULK INGESTION
# =============================================================================

def bulk_insert_data_records(
    source_id: int,
    module_id: int,
    records: list[dict[str, Any]],
    batch_size: int = _BATCH_SIZE,
) -> int:
    """
    Bulk insert data records into schemabreakdown.data_records.

    Uses psycopg2 execute_values for high-performance batch inserts.

    Parameters
    ----------
    source_id : int
    module_id : int
    records : list[dict]
        Each dict is one source row, stored as JSONB.
    batch_size : int
        Number of records per INSERT batch.

    Returns
    -------
    int
        Total number of records inserted.
    """
    total = 0

    for i in range(0, len(records), batch_size):
        batch = records[i : i + batch_size]
        values = [
            (source_id, module_id, json.dumps(record, default=str))
            for record in batch
        ]

        with get_db_cursor(commit=True) as cur:
            execute_values(
                cur,
                f"""
                INSERT INTO {_S}.data_records (source_id, module_id, data)
                VALUES %s
                """,
                values,
                page_size=batch_size,
            )

        total += len(batch)
        logger.info(
            "[Repository] Bulk inserted batch %d-%d (%d rows) for source %d, module %d",
            i, i + len(batch), len(batch), source_id, module_id,
        )

    return total


def clear_data_records(source_id: int, module_id: int | None = None) -> int:
    """
    Delete existing data records for a source (optionally filtered by module).

    Returns the number of rows deleted.
    """
    with get_db_cursor(commit=True) as cur:
        if module_id is not None:
            cur.execute(
                f"DELETE FROM {_S}.data_records WHERE source_id = %s AND module_id = %s",
                (source_id, module_id),
            )
        else:
            cur.execute(
                f"DELETE FROM {_S}.data_records WHERE source_id = %s",
                (source_id,),
            )
        deleted = cur.rowcount

    logger.info(
        "[Repository] Cleared %d data records for source %d (module=%s)",
        deleted, source_id, module_id,
    )
    return deleted


# =============================================================================
# QUERY HELPERS (for GraphQL resolvers)
# =============================================================================

def get_modules_by_source(source_id: int) -> list[dict[str, Any]]:
    """Fetch all modules for a source."""
    with get_db_cursor() as cur:
        cur.execute(
            f"""
            SELECT id, source_id, name, description, source_ref
            FROM {_S}.module_metadata
            WHERE source_id = %s
            ORDER BY id
            """,
            (source_id,),
        )
        rows = cur.fetchall()

    return [
        {
            "id": r[0], "source_id": r[1], "name": r[2],
            "description": r[3], "source_ref": r[4],
        }
        for r in rows
    ]


def get_fields_by_module(module_id: int) -> list[dict[str, Any]]:
    """Fetch all fields for a module."""
    with get_db_cursor() as cur:
        cur.execute(
            f"""
            SELECT id, module_id, source_name, source_path, canonical_name,
                   data_type, semantic_type, description, is_nullable
            FROM {_S}.field_metadata
            WHERE module_id = %s
            ORDER BY id
            """,
            (module_id,),
        )
        rows = cur.fetchall()

    return [
        {
            "id": r[0], "module_id": r[1], "source_name": r[2],
            "source_path": r[3], "canonical_name": r[4],
            "data_type": r[5], "semantic_type": r[6],
            "description": r[7], "is_nullable": r[8],
        }
        for r in rows
    ]


def get_enums_by_field(field_id: int) -> list[dict[str, Any]]:
    """Fetch all enum values for a field."""
    with get_db_cursor() as cur:
        cur.execute(
            f"""
            SELECT id, field_id, value, description
            FROM {_S}.enums
            WHERE field_id = %s
            ORDER BY id
            """,
            (field_id,),
        )
        rows = cur.fetchall()

    return [
        {"id": r[0], "field_id": r[1], "value": r[2], "description": r[3]}
        for r in rows
    ]


def get_mandatory_by_field(field_id: int) -> dict[str, Any] | None:
    """Fetch mandatory field info for a field (if it exists)."""
    with get_db_cursor() as cur:
        cur.execute(
            f"""
            SELECT id, field_id, reason
            FROM {_S}.mandatory_fields
            WHERE field_id = %s
            """,
            (field_id,),
        )
        row = cur.fetchone()

    if row is None:
        return None

    return {"id": row[0], "field_id": row[1], "reason": row[2]}


def get_relationships_by_source(source_id: int) -> list[dict[str, Any]]:
    """Fetch all relationships for a source with field details."""
    with get_db_cursor() as cur:
        cur.execute(
            f"""
            SELECT r.id, r.source_id,
                   r.from_field_id, r.to_field_id,
                   r.relationship_type, r.description,
                   ff.source_name AS from_source_name,
                   ff.canonical_name AS from_canonical_name,
                   fm.name AS from_module_name,
                   tf.source_name AS to_source_name,
                   tf.canonical_name AS to_canonical_name,
                   tm.name AS to_module_name
            FROM {_S}.relationships r
            JOIN {_S}.field_metadata ff ON ff.id = r.from_field_id
            JOIN {_S}.module_metadata fm ON fm.id = ff.module_id
            JOIN {_S}.field_metadata tf ON tf.id = r.to_field_id
            JOIN {_S}.module_metadata tm ON tm.id = tf.module_id
            WHERE r.source_id = %s
            ORDER BY r.id
            """,
            (source_id,),
        )
        rows = cur.fetchall()

    return [
        {
            "id": r[0], "source_id": r[1],
            "from_field_id": r[2], "to_field_id": r[3],
            "relationship_type": r[4], "description": r[5],
            "from_source_name": r[6], "from_canonical_name": r[7],
            "from_module_name": r[8],
            "to_source_name": r[9], "to_canonical_name": r[10],
            "to_module_name": r[11],
        }
        for r in rows
    ]


def query_data_records(
    source_id: int,
    module_id: int | None = None,
    filters: dict[str, Any] | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """
    Query data records with optional JSONB filtering.

    Parameters
    ----------
    source_id : int
    module_id : int | None
        Filter by specific module.
    filters : dict | None
        Key-value pairs to filter against the JSONB `data` column.
        Example: {"status": "Active", "location": "Building A"}
        Generates: data->>'status' = 'Active' AND data->>'location' = 'Building A'
    limit : int
    offset : int

    Returns
    -------
    dict
        {"total_count": int, "records": list[dict]}
    """
    conditions = [f"source_id = %s"]
    params: list[Any] = [source_id]

    if module_id is not None:
        conditions.append("module_id = %s")
        params.append(module_id)

    if filters:
        for key, value in filters.items():
            conditions.append(f"data->>%s = %s")
            params.append(key)
            params.append(str(value))

    where_clause = " AND ".join(conditions)

    with get_db_cursor() as cur:
        # Count
        cur.execute(
            f"SELECT COUNT(*) FROM {_S}.data_records WHERE {where_clause}",
            params,
        )
        total_count = cur.fetchone()[0]

        # Fetch
        cur.execute(
            f"""
            SELECT id, source_id, module_id, data
            FROM {_S}.data_records
            WHERE {where_clause}
            ORDER BY id
            LIMIT %s OFFSET %s
            """,
            params + [limit, offset],
        )
        rows = cur.fetchall()

    records = [
        {
            "id": r[0], "source_id": r[1], "module_id": r[2],
            "data": r[3],
        }
        for r in rows
    ]

    return {"total_count": total_count, "records": records}


def get_module_id_map(source_id: int) -> dict[str, int]:
    """
    Return a mapping of module_name -> module_id for a source.

    Used during data record ingestion to resolve module names to IDs.
    """
    with get_db_cursor() as cur:
        cur.execute(
            f"SELECT id, name FROM {_S}.module_metadata WHERE source_id = %s",
            (source_id,),
        )
        rows = cur.fetchall()

    return {row[1]: row[0] for row in rows}


# =============================================================================
# INTERNAL HELPERS
# =============================================================================

def _source_row_to_dict(row: tuple) -> dict[str, Any]:
    """Convert a source query row tuple to a dict."""
    return {
        "id": row[0],
        "user_id": row[1],
        "name": row[2],
        "source_type": row[3],
        "connection_config": row[4],
        "status": row[5],
        "discovery_result": row[6],
        "semantic_draft": row[7],
        "created_at": row[8],
        "updated_at": row[9],
    }
