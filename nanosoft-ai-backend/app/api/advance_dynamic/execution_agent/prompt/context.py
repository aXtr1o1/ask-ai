# Dynamic Module Relationship Context — reads cross-dataset relationships live from DB for the client, zero FM domain assumptions
import logging
from typing import List, Optional

from app.api.advance_dynamic.catalog import get_client_relationships

logger = logging.getLogger("advance_dynamic.execution.context")

# =============================================================================
# GENERIC RELATIONSHIP REASONING GUIDELINES (Zero domain coupling)
# =============================================================================

_GENERIC_RELATIONSHIP_RULES = """\
══════════════════════════════════════════════════
CROSS-DATASET RELATIONSHIP REASONING
══════════════════════════════════════════════════
When answering questions spanning multiple datasets, apply these universal principles:

── JOINING ACROSS DATASETS ──
  To connect records between two datasets, always match records on identical
  key or identifier columns (e.g. ID, code, category, or reference key).
  Use tools like 'join_and_aggregate', 'filter_by_prior_results', or
  'intersect_record_sets' with the exact matching field names from the schema.

── CHAINED LOOKUPS AND NARROWED SCOPE ──
  A question can narrow its scope in stages:
  1. Identify or filter entities in Dataset A based on a given criteria.
  2. Extract those matching keys/identifiers.
  3. Use those extracted keys to filter or join records in Dataset B.
  Do not drop the intermediate signal — carry the exact matching values forward.

── GAP AND ABSENCE QUERIES ──
  A question asking which entities have NO matching records cannot be answered
  from the secondary dataset alone (it only records what exists).
  To answer absence questions:
  1. Retrieve the complete reference list of entities from the primary dataset.
  2. Identify which entities never appear in the corresponding records of the secondary dataset.

── COMPOSITE ANALYTICAL QUERIES ──
  When computing rates, ratios, percentages, or differences between metrics
  calculated from different datasets:
  1. Calculate each dataset's metric in earlier steps.
  2. Combine or compare them using arithmetic tools ('do_math', 'calculate_rate_of_change', 'combine_grouped_values').
"""


# =============================================================================
# PUBLIC FUNCTION: DYNAMIC RELATIONSHIP BUILDER
# =============================================================================

def build_relationship_context(
    modules: Optional[List[str]] = None,
    client_name: Optional[str] = None,
) -> str:
    """
    Build a dynamic cross-module relationship block for the Planner LLM prompt.
    Queries schemabreakdown.relationships for the client's detected foreign keys.
    Falls back to universal dataset join guidelines when no relationships are registered.
    """
    detected_block = ""

    if client_name:
        try:
            rels = get_client_relationships(client_name, modules)
            if rels:
                lines = [
                    "══════════════════════════════════════════════════",
                    "DETECTED RELATIONSHIPS (FOREIGN KEYS & LINKS)",
                    "══════════════════════════════════════════════════",
                ]
                for r in rels:
                    rel_type = r.get("relation_type") or "foreign_key"
                    lines.append(f"  [{r['from_module']} → {r['to_module']}]")
                    lines.append(
                        f"    Link: {r['from_module']}.{r['from_field']} = "
                        f"{r['to_module']}.{r['to_field']} ({rel_type})"
                    )
                detected_block = "\n".join(lines) + "\n\n"
        except Exception as exc:
            logger.warning("[context] Failed to load relationships for client '%s': %s", client_name, exc)

    if not detected_block:
        detected_block = (
            "══════════════════════════════════════════════════\n"
            "CROSS-DATASET RELATIONSHIPS\n"
            "══════════════════════════════════════════════════\n"
            "Match records across datasets using shared identifier or key columns.\n"
            "Ensure the join field exists in both datasets before planning cross-dataset steps.\n\n"
        )

    return f"{detected_block}{_GENERIC_RELATIONSHIP_RULES}"


# Generic fallback export for backward compatibility
MODULE_RELATIONSHIP_CONTEXT = build_relationship_context()
