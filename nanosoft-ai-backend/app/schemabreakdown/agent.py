"""
Schema Breakdown Agent

Receives the discovered structure and sample data from a source adapter.
Understands the data semantically and produces:

- Module metadata
- Field metadata
- Relationships
- Enum values
- Mandatory fields

The agent does not fetch data, modify data, or write to the database.
Human confirmation and persistence are handled by the service/repository layer.

Thought tokens are streamed in real-time via thought_callback.
"""

from __future__ import annotations

import json as _json
import logging
import time
from typing import Any

from google.genai import types

from app.schemabreakdown.prompt import build_schema_analysis_prompt
from app.schemabreakdown.schemas.discovery import DiscoveredSource
from app.schemabreakdown.schemas.semantic import (
    EnumValue,
    FieldMetadata,
    MandatoryField,
    ModuleMetadata,
    Relationship,
    SemanticAnalysis,
)
from app.api.advance.gemini_stream import stream_with_thoughts


logger = logging.getLogger("schemabreakdown.agent")


# =============================================================================
# HELPERS
# =============================================================================

def _normalize_name(value: str) -> str:
    """Normalize a name for case-insensitive comparison."""
    return value.strip().lower()


def _discovered_module_names(
    discovered: DiscoveredSource,
) -> set[str]:
    """Return normalized discovered module names."""
    return {
        _normalize_name(module.name)
        for module in discovered.modules
        if module.name
    }


def _discovered_fields(
    discovered: DiscoveredSource,
) -> dict[str, set[str]]:
    """
    Build:

        normalized_module_name -> normalized_source_field_names
    """
    result: dict[str, set[str]] = {}

    for module in discovered.modules:
        module_key = _normalize_name(module.name)

        result[module_key] = {
            _normalize_name(field.name)
            for field in module.fields
            if field.name
        }

    return result


def _validate_against_discovery(
    response: SemanticAnalysis,
    discovered: DiscoveredSource,
) -> SemanticAnalysis:
    """
    Remove semantic results that reference modules or source fields that were
    not present in the discovered source.

    This is a safety boundary against hallucinated structure.
    """

    # If discovery has 1 module, align all items to that module name
    if len(discovered.modules) == 1:
        disc_name = discovered.modules[0].name
        for module in response.modules:
            module.module_name = disc_name
        for field in response.fields:
            field.module_name = disc_name
        for enum in response.enums:
            enum.module_name = disc_name
        for mandatory in response.mandatory_fields:
            mandatory.module_name = disc_name

    valid_modules = _discovered_module_names(discovered)
    valid_fields = _discovered_fields(discovered)

    # -------------------------------------------------------------------------
    # Modules
    # -------------------------------------------------------------------------
    valid_module_metadata = [
        module
        for module in response.modules
        if _normalize_name(module.module_name) in valid_modules
    ]

    # -------------------------------------------------------------------------
    # Fields
    # -------------------------------------------------------------------------
    valid_fields_output = []

    for field in response.fields:
        module_key = _normalize_name(field.module_name)
        source_field_key = _normalize_name(field.source_name)

        if module_key not in valid_fields:
            logger.warning(
                "[Schema Breakdown Agent] Dropping field '%s.%s' — "
                "module not found in discovery.",
                field.module_name,
                field.source_name,
            )
            continue

        if source_field_key not in valid_fields[module_key]:
            logger.warning(
                "[Schema Breakdown Agent] Dropping field '%s.%s' — "
                "source field not found in discovery.",
                field.module_name,
                field.source_name,
            )
            continue

        valid_fields_output.append(field)

    # -------------------------------------------------------------------------
    # Enums
    # -------------------------------------------------------------------------
    valid_enums = []

    for enum in response.enums:
        module_key = _normalize_name(enum.module_name)
        field_key = _normalize_name(enum.field_name)

        if (
            module_key in valid_fields
            and field_key in valid_fields[module_key]
        ):
            valid_enums.append(enum)
        else:
            logger.warning(
                "[Schema Breakdown Agent] Dropping enum '%s.%s' — "
                "field not found in discovery.",
                enum.module_name,
                enum.field_name,
            )

    # -------------------------------------------------------------------------
    # Mandatory fields
    # -------------------------------------------------------------------------
    valid_mandatory_fields = []

    for mandatory in response.mandatory_fields:
        module_key = _normalize_name(mandatory.module_name)
        field_key = _normalize_name(mandatory.field_name)

        if (
            module_key in valid_fields
            and field_key in valid_fields[module_key]
        ):
            valid_mandatory_fields.append(mandatory)
        else:
            logger.warning(
                "[Schema Breakdown Agent] Dropping mandatory field '%s.%s' — "
                "field not found in discovery.",
                mandatory.module_name,
                mandatory.field_name,
            )

    # -------------------------------------------------------------------------
    # Relationships
    # -------------------------------------------------------------------------
    valid_relationships = []

    for relationship in response.relationships:
        from_module_key = _normalize_name(relationship.from_module)
        from_field_key = _normalize_name(relationship.from_field)

        to_module_key = _normalize_name(relationship.to_module)
        to_field_key = _normalize_name(relationship.to_field)

        from_valid = (
            from_module_key in valid_fields
            and from_field_key in valid_fields[from_module_key]
        )

        to_valid = (
            to_module_key in valid_fields
            and to_field_key in valid_fields[to_module_key]
        )

        if from_valid and to_valid:
            valid_relationships.append(relationship)
        else:
            logger.warning(
                "[Schema Breakdown Agent] Dropping relationship "
                "'%s.%s -> %s.%s' — one or more fields were not discovered.",
                relationship.from_module,
                relationship.from_field,
                relationship.to_module,
                relationship.to_field,
            )

    return SemanticAnalysis(
        modules=valid_module_metadata,
        fields=valid_fields_output,
        enums=valid_enums,
        mandatory_fields=valid_mandatory_fields,
        relationships=valid_relationships,
    )


def _repair_semantic_dict(raw_dict: dict, discovered: DiscoveredSource) -> dict:
    """
    Intelligently repair and align LLM output before Pydantic validation:
      - Assign module_name to fields, enums, mandatory_fields when missing or mismatched
      - Unroll list-based enum values into individual EnumValue items
      - Align single discovered module name with LLM module
    """
    disc_mods = [m.name for m in discovered.modules if m.name]
    default_mod_name = disc_mods[0] if disc_mods else "default"

    valid_mod_map = {_normalize_name(m.name): m.name for m in discovered.modules if m.name}
    field_to_mod_map: dict[str, str] = {}
    for m in discovered.modules:
        for f in m.fields:
            if f.name:
                field_to_mod_map[_normalize_name(f.name)] = m.name

    # 1. Modules
    modules = raw_dict.get("modules")
    if not isinstance(modules, list) or not modules:
        raw_dict["modules"] = [
            {"module_name": m.name, "description": f"Module {m.name}"}
            for m in discovered.modules
        ]
    else:
        if len(disc_mods) == 1:
            for m in modules:
                m["module_name"] = default_mod_name
        else:
            for m in modules:
                norm = _normalize_name(m.get("module_name", ""))
                if norm in valid_mod_map:
                    m["module_name"] = valid_mod_map[norm]

    # 2. Fields
    fields = raw_dict.get("fields")
    if isinstance(fields, list):
        for f in fields:
            if not isinstance(f, dict):
                continue
            src_norm = _normalize_name(f.get("source_name", ""))
            mod_norm = _normalize_name(f.get("module_name", ""))
            if len(disc_mods) == 1:
                f["module_name"] = default_mod_name
            elif mod_norm in valid_mod_map:
                f["module_name"] = valid_mod_map[mod_norm]
            elif src_norm in field_to_mod_map:
                f["module_name"] = field_to_mod_map[src_norm]
            else:
                f["module_name"] = default_mod_name

            if not f.get("canonical_name"):
                f["canonical_name"] = f.get("source_name", "").lower().replace(" ", "_")

    # 3. Enums
    raw_enums = raw_dict.get("enums")
    expanded_enums = []
    if isinstance(raw_enums, list):
        for item in raw_enums:
            if not isinstance(item, dict):
                continue
            fn = item.get("field_name") or item.get("source_name") or item.get("field") or ""
            fn_norm = _normalize_name(fn)
            mod = item.get("module_name")
            if len(disc_mods) == 1:
                mod = default_mod_name
            elif not mod or _normalize_name(mod) not in valid_mod_map:
                mod = field_to_mod_map.get(fn_norm, default_mod_name)
            else:
                mod = valid_mod_map.get(_normalize_name(mod), default_mod_name)

            desc = item.get("description")
            vals = item.get("values")
            if isinstance(vals, list):
                for v in vals:
                    expanded_enums.append({
                        "module_name": mod,
                        "field_name": fn,
                        "value": str(v),
                        "description": desc,
                    })
            elif isinstance(item.get("value"), list):
                for v in item["value"]:
                    expanded_enums.append({
                        "module_name": mod,
                        "field_name": fn,
                        "value": str(v),
                        "description": desc,
                    })
            else:
                val = item.get("value")
                if val is not None:
                    expanded_enums.append({
                        "module_name": mod,
                        "field_name": fn,
                        "value": str(val),
                        "description": desc,
                    })
    raw_dict["enums"] = expanded_enums

    # 4. Mandatory fields
    mandatory = raw_dict.get("mandatory_fields")
    if isinstance(mandatory, list):
        for mf in mandatory:
            if not isinstance(mf, dict):
                continue
            fn_norm = _normalize_name(mf.get("field_name", ""))
            if len(disc_mods) == 1:
                mf["module_name"] = default_mod_name
            elif not mf.get("module_name") or _normalize_name(mf["module_name"]) not in valid_mod_map:
                mf["module_name"] = field_to_mod_map.get(fn_norm, default_mod_name)
            else:
                mf["module_name"] = valid_mod_map.get(_normalize_name(mf["module_name"]), default_mod_name)

    # 5. Relationships
    rels = raw_dict.get("relationships")
    repaired_rels = []
    if isinstance(rels, list):
        for rel in rels:
            if not isinstance(rel, dict):
                continue

            # Module name aliases
            from_mod = (
                rel.get("from_module")
                or rel.get("source_module")
                or rel.get("source_module_name")
                or rel.get("from_module_name")
                or rel.get("source_table")
                or rel.get("from_table")
            )
            to_mod = (
                rel.get("to_module")
                or rel.get("target_module")
                or rel.get("target_module_name")
                or rel.get("to_module_name")
                or rel.get("dest_module")
                or rel.get("destination_module")
                or rel.get("target_table")
                or rel.get("to_table")
            )

            # Field name aliases
            from_fld = (
                rel.get("from_field")
                or rel.get("source_field")
                or rel.get("source_field_name")
                or rel.get("from_field_name")
                or rel.get("from_column")
                or rel.get("source_column")
                or rel.get("from_column_name")
                or rel.get("from_col")
                or rel.get("from")
            )
            to_fld = (
                rel.get("to_field")
                or rel.get("target_field")
                or rel.get("target_field_name")
                or rel.get("to_field_name")
                or rel.get("to_column")
                or rel.get("target_column")
                or rel.get("target_column_name")
                or rel.get("to_col")
                or rel.get("to")
            )

            # Support dot-notation e.g. "Anime_Genre.anime_id"
            if isinstance(from_fld, str) and "." in from_fld:
                parts = from_fld.split(".", 1)
                if not from_mod:
                    from_mod = parts[0]
                from_fld = parts[1]

            if isinstance(to_fld, str) and "." in to_fld:
                parts = to_fld.split(".", 1)
                if not to_mod:
                    to_mod = parts[0]
                to_fld = parts[1]

            # Module name alignment with discovered modules
            if len(disc_mods) == 1:
                from_mod = default_mod_name
                to_mod = default_mod_name
            else:
                if from_mod and _normalize_name(str(from_mod)) in valid_mod_map:
                    from_mod = valid_mod_map[_normalize_name(str(from_mod))]
                elif not from_mod:
                    from_mod = default_mod_name

                if to_mod and _normalize_name(str(to_mod)) in valid_mod_map:
                    to_mod = valid_mod_map[_normalize_name(str(to_mod))]
                elif not to_mod:
                    to_mod = default_mod_name

            # Skip if from_field or to_field could not be resolved
            if not from_fld or not to_fld:
                logger.warning(
                    "[Schema Breakdown Agent] Dropping incomplete relationship in repair: %s",
                    rel,
                )
                continue

            repaired_rels.append({
                "from_module": str(from_mod),
                "from_field": str(from_fld),
                "to_module": str(to_mod),
                "to_field": str(to_fld),
                "relationship_type": str(rel.get("relationship_type") or "many_to_one"),
                "description": rel.get("description"),
            })

    raw_dict["relationships"] = repaired_rels

    return raw_dict


# =============================================================================
# AGENT CLASS
# =============================================================================

class SchemaBreakdownAgent:
    """
    Wraps the Gemini LLM call for semantic schema analysis.

    Usage:
        agent = SchemaBreakdownAgent()
        result = agent.analyze(discovered_source, thought_callback=print)
    """

    def analyze(
        self,
        discovered: DiscoveredSource,
        thought_callback=None,
    ) -> dict:
        """
        Run the Schema Breakdown Agent.

        Parameters
        ----------
        discovered:
            Structure and sample data produced by a source adapter.

        thought_callback:
            Called with each thought token as it arrives from the API.
            Pass None for batch/test mode.

        Returns
        -------
        dict
            {
                "analysis": SemanticAnalysis,
                "thought": str,
                "latency": {
                    "llm_time": float,
                    "total_time": float,
                },
                "token_usage": {
                    "input_tokens": int,
                    "output_tokens": int,
                    "thought_tokens": int,
                    "total_tokens": int,
                },
            }
        """
        return analyze_source(discovered, thought_callback)


# =============================================================================
# MAIN FUNCTION
# =============================================================================

def analyze_source(
    discovered: DiscoveredSource,
    thought_callback=None,
) -> dict:
    """
    Run the Schema Breakdown Agent.

    Parameters
    ----------
    discovered:
        Structure and sample data produced by a source adapter.

    thought_callback:
        Called with each thought token as it arrives from the API.
        Pass None for batch/test mode.

    Returns
    -------
    dict
        {
            "analysis": SemanticAnalysis,
            "thought": str,
            "latency": {
                "llm_time": float,
                "total_time": float,
            },
            "token_usage": {
                "input_tokens": int,
                "output_tokens": int,
                "thought_tokens": int,
                "total_tokens": int,
            },
        }
    """

    start_total = time.perf_counter()

    # =========================================================================
    # Discovery summary
    # =========================================================================

    module_summary = ", ".join(
        f"{module.name}({len(module.fields)} fields)"
        for module in discovered.modules
    )

    logger.info(
        "[Schema Breakdown Agent] discovered source=%s type=%s",
        discovered.source_name,
        discovered.source_type,
    )

    logger.info(
        "[Schema Breakdown Agent] modules discovered — %s",
        module_summary or "none",
    )

    total_fields = sum(
        len(module.fields)
        for module in discovered.modules
    )

    total_sample_records = sum(
        len(module.sample_records)
        for module in discovered.modules
    )

    logger.info(
        "[Schema Breakdown Agent] discovery summary | "
        "modules=%d fields=%d sample_records=%d endpoints=%d",
        len(discovered.modules),
        total_fields,
        total_sample_records,
        len(discovered.endpoints),
    )

    # =========================================================================
    # Build prompt
    # =========================================================================

    # Keep the durable discovery intact for persistence and review, but trim
    # redundant context for the model: five representative rows per module,
    # five field examples, no repeated endpoint response sample, and compact
    # JSON formatting.
    analysis_payload = discovered.model_dump(mode="json")
    for module in analysis_payload.get("modules", []):
        module["sample_records"] = module.get("sample_records", [])[:5]
        for field in module.get("fields", []):
            field["sample_values"] = field.get("sample_values", [])[:5]
    for endpoint in analysis_payload.get("endpoints", []):
        endpoint["response_sample"] = None

    discovered_json = _json.dumps(
        analysis_payload,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    # Keep the stable instructions in the system prompt and send the source
    # payload only once as user data to avoid nearly doubling input tokens.
    system_prompt = build_schema_analysis_prompt()

    config = types.GenerateContentConfig(
        system_instruction=system_prompt,
        response_mime_type="application/json",
        temperature=0.2,
        thinking_config=types.ThinkingConfig(
            thinking_budget=1024,
            include_thoughts=True,
        ),
    )

    contents = [
        {
            "role": "user",
            "parts": [
                {
                    "text": discovered_json,
                }
            ],
        }
    ]

    # =========================================================================
    # Stream
    # =========================================================================

    start_llm = time.perf_counter()

    thought, json_text, usage = stream_with_thoughts(
        contents=contents,
        config=config,
        thought_cb=thought_callback,
    )
    aggregate_usage = dict(usage)

    llm_time = time.perf_counter() - start_llm

    # =========================================================================
    # Parse JSON — single retry on decode failure
    # =========================================================================

    parse_error: _json.JSONDecodeError | None = None

    for attempt in range(1, 3):
        try:
            raw_dict = _json.loads(json_text)

            if not isinstance(raw_dict, dict):
                raise ValueError(
                    "Schema Breakdown Agent response must be a JSON object."
                )

            if attempt > 1:
                logger.info(
                    "[Schema Breakdown Agent] JSON parse succeeded on retry "
                    "(attempt %d).",
                    attempt,
                )

            break

        except (_json.JSONDecodeError, ValueError) as exc:
            if isinstance(exc, _json.JSONDecodeError):
                parse_error = exc

            logger.warning(
                "[Schema Breakdown Agent] JSON parse failed "
                "(attempt %d/2): %s | raw=%.300s",
                attempt,
                exc,
                json_text,
            )

            if attempt < 2:
                logger.info(
                    "[Schema Breakdown Agent] retrying LLM call..."
                )

                _, json_text, retry_usage = stream_with_thoughts(
                    contents=contents,
                    config=config,
                    thought_cb=None,
                )
                for key, value in retry_usage.items():
                    aggregate_usage[key] = aggregate_usage.get(key, 0) + value

    else:
        logger.error(
            "[Schema Breakdown Agent] JSON decode failed after 2 attempts. "
            "last response=%.500s",
            json_text,
        )

        if parse_error is not None:
            raise ValueError(
                "Schema Breakdown Agent returned invalid JSON after 2 attempts. "
                f"Last error: {parse_error}"
            ) from parse_error

        raise ValueError(
            "Schema Breakdown Agent returned an invalid response after 2 attempts."
        )

    # =========================================================================
    # Validate structured output
    # =========================================================================

    try:
        raw_dict = _repair_semantic_dict(raw_dict, discovered)
        response = SemanticAnalysis.model_validate(raw_dict)

    except Exception as exc:
        logger.warning(
            "[Schema Breakdown Agent] schema validation encountered errors: %s — attempting item-level salvage",
            exc,
        )

        valid_mods = []
        for m in raw_dict.get("modules", []):
            try:
                valid_mods.append(ModuleMetadata.model_validate(m))
            except Exception as m_exc:
                logger.warning("[Schema Breakdown Agent] Dropping invalid module in salvage: %s", m_exc)

        valid_flds = []
        for f in raw_dict.get("fields", []):
            try:
                valid_flds.append(FieldMetadata.model_validate(f))
            except Exception as f_exc:
                logger.warning("[Schema Breakdown Agent] Dropping invalid field in salvage: %s", f_exc)

        valid_enums = []
        for e in raw_dict.get("enums", []):
            try:
                valid_enums.append(EnumValue.model_validate(e))
            except Exception:
                pass

        valid_mands = []
        for mf in raw_dict.get("mandatory_fields", []):
            try:
                valid_mands.append(MandatoryField.model_validate(mf))
            except Exception:
                pass

        valid_rels = []
        for r in raw_dict.get("relationships", []):
            try:
                valid_rels.append(Relationship.model_validate(r))
            except Exception as r_exc:
                logger.warning("[Schema Breakdown Agent] Dropping invalid relationship in salvage: %s", r_exc)

        if not valid_flds and not valid_mods:
            logger.error(
                "[Schema Breakdown Agent] schema validation failed completely: %s | raw=%.500s",
                exc,
                json_text,
            )
            raise ValueError(
                f"Schema Breakdown Agent returned unparseable JSON: {exc}"
            ) from exc

        response = SemanticAnalysis(
            modules=valid_mods,
            fields=valid_flds,
            enums=valid_enums,
            mandatory_fields=valid_mands,
            relationships=valid_rels,
        )

    # =========================================================================
    # Validate against discovered source
    # =========================================================================

    validated_response = _validate_against_discovery(
        response=response,
        discovered=discovered,
    )

    # =========================================================================
    # Metrics
    # =========================================================================

    logger.info(
        "[Schema Breakdown Agent] tokens | "
        "input=%d output=%d thought=%d total=%d",
        usage.get("input_tokens", 0),
        usage.get("output_tokens", 0),
        usage.get("thought_tokens", 0),
        usage.get("total_tokens", 0),
    )

    logger.info(
        "[Schema Breakdown Agent] latency | llm=%.2fs",
        llm_time,
    )

    logger.info(
        "[Schema Breakdown Agent] generated | "
        "modules=%d fields=%d relationships=%d enums=%d "
        "mandatory=%d",
        len(validated_response.modules),
        len(validated_response.fields),
        len(validated_response.relationships),
        len(validated_response.enums),
        len(validated_response.mandatory_fields),
    )

    # =========================================================================
    # Total latency
    # =========================================================================

    total_time = time.perf_counter() - start_total

    logger.info(
        "[Schema Breakdown Agent] latency | total=%.2fs",
        total_time,
    )

    return {
        "analysis": validated_response,
        "thought": thought,
        "latency": {
            "llm_time": round(llm_time, 2),
            "total_time": round(total_time, 2),
        },
        "token_usage": {
            "input_tokens": aggregate_usage.get("input_tokens", 0),
            "output_tokens": aggregate_usage.get("output_tokens", 0),
            "thought_tokens": aggregate_usage.get("thought_tokens", 0),
            "total_tokens": aggregate_usage.get("total_tokens", 0),
        },
    }
