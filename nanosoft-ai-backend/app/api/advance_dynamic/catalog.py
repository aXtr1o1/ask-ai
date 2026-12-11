# Catalog: replaces all static metadata files by reading live data from schemabreakdown schema
import logging
from typing import Any

from app.api.database.postgres_client import get_db_cursor

logger = logging.getLogger("advance_dynamic.catalog")


# =============================================================================
# MODULE LIST — replaces Understanding_Agent/module_fields.py MODULE_FIELDS keys
# =============================================================================

def get_client_modules(client_name: str) -> list[str]:
    """Return list of service_key names available for this client (e.g. ['sales', 'inventory'])."""
    try:
        with get_db_cursor() as cur:
            cur.execute(
                """
                SELECT service_key
                FROM schemabreakdown.modules
                WHERE LOWER(client_name) = LOWER(%s)
                ORDER BY service_key
                """,
                (client_name,),
            )
            return [row[0] for row in cur.fetchall()]
    except Exception as e:
        logger.error("[catalog] get_client_modules failed for %s: %s", client_name, e)
        return []


# =============================================================================
# MODULE → FIELD NAMES MAP — replaces MODULE_FIELDS dict
# =============================================================================

def get_client_module_fields_map(client_name: str) -> dict[str, dict]:
    """
    Return dataset catalog with service_key descriptions and source_column descriptions.
    Shape:
    {
        service_key: {
            "description": module_description,
            "fields": {
                source_column: column_description,
                ...
            }
        }
    }
    """
    try:
        with get_db_cursor() as cur:
            # 1. Fetch service keys and their dataset descriptions (omitting display_name)
            cur.execute(
                """
                SELECT service_key, description
                FROM schemabreakdown.modules
                WHERE LOWER(client_name) = LOWER(%s)
                ORDER BY service_key;
                """,
                (client_name,),
            )
            module_rows = cur.fetchall()

            # 2. Fetch source columns and their column descriptions
            cur.execute(
                """
                SELECT service_key, source_column, description
                FROM schemabreakdown.fields
                WHERE LOWER(client_name) = LOWER(%s)
                ORDER BY service_key, source_column;
                """,
                (client_name,),
            )
            field_rows = cur.fetchall()

            result: dict[str, dict] = {}
            for skey, mdesc in module_rows:
                result[skey] = {
                    "description": mdesc or f"Dataset for {skey}",
                    "fields": {},
                }

            for skey, col, fdesc in field_rows:
                if skey not in result:
                    result[skey] = {"description": f"Dataset for {skey}", "fields": {}}
                result[skey]["fields"][col] = fdesc or col

            return result
    except Exception as e:
        logger.error("[catalog] get_client_module_fields_map failed for %s: %s", client_name, e)
        return {}


# =============================================================================
# FIELD METADATA — replaces analysis/metadata/*.py and get_metadata()
# =============================================================================

def get_client_metadata(client_name: str, modules: list[str]) -> dict[str, dict[str, str]]:
    """
    Return { service_key: { source_column: description } } for the requested modules.
    Shape matches what the static get_metadata(modules) returns.
    """
    if not modules:
        return {}
    try:
        with get_db_cursor() as cur:
            cur.execute(
                """
                SELECT service_key, source_column, description
                FROM schemabreakdown.fields
                WHERE LOWER(client_name) = LOWER(%s) AND service_key = ANY(%s)
                ORDER BY service_key, source_column
                """,
                (client_name, modules),
            )
            result: dict[str, dict[str, str]] = {}
            for service_key, source_column, description in cur.fetchall():
                result.setdefault(service_key, {})[source_column] = description or source_column
            return result
    except Exception as e:
        logger.error("[catalog] get_client_metadata failed for %s: %s", client_name, e)
        return {}


# =============================================================================
# ENUM VALUES — replaces analysis/metadata/enum_values.py get_enum_block()
# =============================================================================

def get_client_enum_block(client_name: str, modules: list[str]) -> str:
    """
    Return a formatted enum block string (plain text, one line per field).
    Shape matches what the static get_enum_block(modules) returns.
    """
    if not modules:
        return "No enum values available."
    try:
        with get_db_cursor() as cur:
            cur.execute(
                """
                SELECT service_key, source_column, enum_value
                FROM schemabreakdown.enums
                WHERE LOWER(client_name) = LOWER(%s) AND service_key = ANY(%s)
                ORDER BY service_key, source_column, enum_value
                """,
                (client_name, modules),
            )
            rows = cur.fetchall()
            if not rows:
                return "No enum values available."

            # Group: { service_key: { field: [values] } }
            grouped: dict[str, dict[str, list[str]]] = {}
            for service_key, source_column, enum_value in rows:
                grouped.setdefault(service_key, {}).setdefault(source_column, []).append(enum_value)

            lines = []
            for skey in sorted(grouped):
                lines.append(f"[{skey}]")
                for field, vals in sorted(grouped[skey].items()):
                    lines.append(f"  {field}: {', '.join(vals)}")
            return "\n".join(lines)
    except Exception as e:
        logger.error("[catalog] get_client_enum_block failed for %s: %s", client_name, e)
        return "Enum values unavailable."


# =============================================================================
# FIELD TYPE MAP — replaces preprocessing/field_type_map.py FIELD_TYPE_MAP
# =============================================================================

def get_client_field_type_map(client_name: str, modules: list[str]) -> dict[str, dict[str, str]]:
    """
    Return { service_key: { source_column: data_type } } for preprocessing.
    Shape matches static FIELD_TYPE_MAP.
    data_type values: 'text', 'integer', 'float', 'bool', 'datetime', 'bigint', 'numeric_str'
    """
    if not modules:
        return {}
    try:
        with get_db_cursor() as cur:
            cur.execute(
                """
                SELECT service_key, source_column, data_type
                FROM schemabreakdown.fields
                WHERE LOWER(client_name) = LOWER(%s) AND service_key = ANY(%s)
                  AND data_type IS NOT NULL
                ORDER BY service_key, source_column
                """,
                (client_name, modules),
            )
            result: dict[str, dict[str, str]] = {}
            for service_key, source_column, data_type in cur.fetchall():
                result.setdefault(service_key, {})[source_column] = data_type
            return result
    except Exception as e:
        logger.error("[catalog] get_client_field_type_map failed for %s: %s", client_name, e)
        return {}


# =============================================================================
# MANDATORY FIELDS — replaces analysis/metadata/mandatory_fields.py MANDATORY_FIELDS
# =============================================================================

def get_client_mandatory_fields(client_name: str) -> dict[str, list[str]]:
    """
    Return { service_key: [source_column, ...] } for fields marked is_identifier=True.
    These are injected into filter_fields even if the LLM skips them.
    """
    try:
        with get_db_cursor() as cur:
            cur.execute(
                """
                SELECT service_key, source_column
                FROM schemabreakdown.fields
                WHERE LOWER(client_name) = LOWER(%s) AND is_identifier = TRUE
                ORDER BY service_key, source_column
                """,
                (client_name,),
            )
            result: dict[str, list[str]] = {}
            for service_key, source_column in cur.fetchall():
                result.setdefault(service_key, []).append(source_column)
            return result
    except Exception as e:
        logger.error("[catalog] get_client_mandatory_fields failed for %s: %s", client_name, e)
        return {}


# =============================================================================
# CROSS-MODULE RELATIONSHIPS — replaces static MODULE_RELATIONSHIP_CONTEXT
# =============================================================================

def get_client_relationships(client_name: str, modules: list[str] | None = None) -> list[dict]:
    """
    Return list of cross-module relationships for this client from schemabreakdown.relationships.
    Each item: { from_module, from_field, to_module, to_field, relation_type, description }
    """
    try:
        with get_db_cursor() as cur:
            sql = """
                SELECT from_service_key, from_field, to_service_key, to_field, relation_type, description
                FROM schemabreakdown.relationships
                WHERE LOWER(client_name) = LOWER(%s)
                  AND (status IS NULL OR LOWER(status) <> 'rejected')
            """
            params = [client_name]
            if modules:
                sql += " AND (from_service_key = ANY(%s) AND to_service_key = ANY(%s))"
                params.extend([modules, modules])

            cur.execute(sql, params)
            return [
                {
                    "from_module": r[0],
                    "from_field": r[1],
                    "to_module": r[2],
                    "to_field": r[3],
                    "relation_type": r[4],
                    "description": r[5],
                }
                for r in cur.fetchall()
            ]
    except Exception as e:
        logger.error("[catalog] get_client_relationships failed for %s: %s", client_name, e)
        return []


