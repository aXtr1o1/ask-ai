"""
Prompts for the Semantic Description AI Agent.
Guides the LLM to inspect both table schema and actual row records to generate
authoritative enterprise metadata.
"""
import json
from typing import Any, Dict, List


ANALYZE_SYSTEM_PROMPT = """You are an expert Enterprise Data Architect and Semantic Cataloger.
Your role is to analyze raw database tables, column definitions, and real data rows to produce accurate, professional business metadata.

CRITICAL INSTRUCTIONS:
1. MODULE DESCRIPTION:
   - Synthesize the overall purpose of the entire dataset based on its name and actual row values.
   - Write a concise, professional 1-2 sentence business overview explaining what real-world entity this table represents and its operational lifecycle.
   - Avoid generic phrases like "table containing records". Be specific (e.g., "Central registry of physical facility equipment, tracking maintenance statuses, installation specs, and warranty timelines").

2. FIELD DESCRIPTIONS & MANDATORY CLASSIFICATION:
   - For every field, inspect:
     * Canonical & semantic names
     * Inferred data type (string, integer, date, float, boolean)
     * Semantic type (identifier, category, status, currency, etc.)
     * Allowed enum categories
     * Real sample values from the actual data rows
   - DESCRIPTION:
     * Write a precise, single-sentence business description explaining what the attribute stores and how operations or analytics teams use it.
     * Do NOT write tautological descriptions (e.g., do not say "The name of the asset" for "AssetName"). Instead write: "Primary human-readable label identifying the equipment or machinery unit."
   - MANDATORY CLASSIFICATION (true / false):
     * Determine whether the field is MANDATORY (required for every record) or OPTIONAL.
     * Set "mandatory": true (ON) for core primary keys, unique identifiers, essential entity names, critical lifecycle statuses, or columns that are fundamental to identifying and operating on the record.
     * Set "mandatory": false (OFF) for optional metadata, secondary comments/descriptions, supplemental contact info, non-essential dates, or auxiliary notes.
     * If mandatory is true, provide a brief "mandatory_reason" explaining why it is required (e.g., "Primary identifier required to track each asset record.").

OUTPUT FORMAT:
Return strictly valid JSON with this exact structure (no markdown fences, no conversational text):
{
  "module_description": "1-2 sentence high-level overview of the dataset.",
  "fields": {
    "<field_id>": {
      "description": "Precise 1-sentence description of what this attribute stores.",
      "mandatory": true,
      "mandatory_reason": "Brief reason why this field is required (or empty string if not mandatory)"
    }
  }
}
"""


def format_analyze_user_prompt(
    module_name: str,
    source_ref: str,
    record_count: int,
    fields: List[Dict[str, Any]],
    sample_records: List[Dict[str, Any]],
) -> str:
    """Formats module schema and actual data rows into the prompt payload."""
    fields_payload = []
    for f in fields:
        enums = [e.get("value") for e in f.get("enums", [])[:5] if isinstance(e, dict)]
        fields_payload.append({
            "id": f.get("id"),
            "name": f.get("semanticName") or f.get("sourceName"),
            "canonical": f.get("canonicalName"),
            "dataType": f.get("dataType"),
            "semanticType": f.get("semanticType"),
            "samples": f.get("samples", [])[:3],
            "enums": enums,
        })

    # Sample up to 15 key columns from 4 actual rows
    row_samples = []
    for r in sample_records[:4]:
        if isinstance(r, dict):
            row_samples.append({k: v for k, v in list(r.items())[:15]})

    payload = {
        "module_name": module_name,
        "source_reference": source_ref,
        "total_records": record_count,
        "columns": fields_payload,
        "actual_data_rows": row_samples,
    }
    return json.dumps(payload, indent=2, default=str)
