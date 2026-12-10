# Dynamic Retrieval Layer — calls query_dynamic_records (sp_universal_query_v2) and trims columns to filter_fields
import logging
from typing import Any, Dict, List, Optional
from app.api.advance_dynamic.catalog import get_client_relationships
from app.tools.schemabreakdown_tool import query_dynamic_records

logger = logging.getLogger("advance_dynamic.retrieval")


def _build_filters(module: str, filter_values: dict) -> list[dict]:
    """
    Convert Analysis Agent filter_values dict into sp_universal_query_v2 filters array.
    Each entry: { "field": str, "op": str, "val": any }
    Multi-value lists become "in" ops; single values become "eq".
    """
    filters = []
    for field, val in filter_values.items():
        if isinstance(val, list):
            if val:
                filters.append({"field": field, "op": "in", "val": val})
        elif val is not None and val != "":
            filters.append({"field": field, "op": "eq", "val": str(val)})
    return filters


def run_dynamic_retrieval_layer(
    client_name:   str,
    user_id:       str,
    modules:       list[str],
    filter_values: dict,
    filter_fields: dict,
    limit:         int | None = None,
) -> dict:
    """
    Execute sp_universal_query_v2 for each requested module and return retrieved data.

    Returns:
        { service_key: { "p_list": [...records...], "p_count": int } }

    Trims each record to only the fields listed in filter_fields (same as static layer).
    No ALL_MAPPINGS needed — JSON keys in client_service_data.data are used directly.
    """
    retrieved_data = {}
    uid_int = int(user_id) if user_id and str(user_id).isdigit() else None

    # Pre-fetch join keys per module so trimming never strips foreign keys needed by Execution Agent
    join_keys_by_module: dict[str, set[str]] = {}
    if len(modules) > 1:
        for rel in get_client_relationships(client_name, modules):
            join_keys_by_module.setdefault(rel["from_module"], set()).add(rel["from_field"])
            join_keys_by_module.setdefault(rel["to_module"], set()).add(rel["to_field"])

    for module in modules:
        mod_filter_values = filter_values.get(module, {})
        mod_filter_fields = filter_fields.get(module, {})
        filters_arg       = _build_filters(module, mod_filter_values)

        logger.info(
            "[Dynamic Retrieval] module=%s | filters=%d | limit=%s",
            module, len(filters_arg), limit,
        )

        try:
            result = query_dynamic_records(
                client_name=client_name,
                service_key=module,
                filters=filters_arg,
                limit=limit,
                user_id=uid_int,
            )
            p_list  = result.get("p_list", [])
            p_count = result.get("p_count", len(p_list))

        except Exception as e:
            logger.error("[Dynamic Retrieval] module=%s failed: %s", module, e, exc_info=True)
            p_list, p_count = [], 0

        # ── Trim to filter_fields + relationship join keys ─────────────────────
        if mod_filter_fields and p_list:
            lower_to_expected = {k.lower(): k for k in mod_filter_fields}
            for jk in join_keys_by_module.get(module, ()):
                lower_to_expected.setdefault(jk.lower(), jk)
            trimmed = []
            unmatched_seen: set = set()
            for row in p_list:
                trimmed_row = {}
                for k, v in row.items():
                    expected = lower_to_expected.get(k.lower())
                    if expected is not None:
                        trimmed_row[expected] = v
                    elif k not in unmatched_seen:
                        unmatched_seen.add(k)
                trimmed.append(trimmed_row)
            if unmatched_seen:
                logger.warning(
                    "[Dynamic Retrieval] module=%s | %d DB column(s) dropped (not in filter_fields): %s",
                    module, len(unmatched_seen), sorted(unmatched_seen),
                )
            p_list = trimmed
        else:
            logger.info("[Dynamic Retrieval] module=%s | no filter_fields — keeping all columns", module)

        retrieved_data[module] = {"p_list": p_list, "p_count": p_count}
        logger.info("[Dynamic Retrieval] module=%s | %d records returned", module, p_count)

    return retrieved_data
