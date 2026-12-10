import json
import logging
import re
import uuid
from typing import Any, Dict, List, Optional
from pydantic import BaseModel
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import SystemMessage, HumanMessage

from app.config import settings
from .analyze_prompts import ANALYZE_SYSTEM_PROMPT
from .relation_Db_fetch import fetch_existing_db_modules, detect_candidate_relationships

logger = logging.getLogger("analyze_ai")

def _get_llm() -> ChatGoogleGenerativeAI:
    """Initializes the Gemini model. Raises if it cannot be created."""
    api_key = getattr(settings, "GOOGLE_API_KEY", "")
    if not api_key:
        raise RuntimeError("GOOGLE_API_KEY is not set; the LLM is required.")
    model_name = getattr(settings, "GOOGLE_AI_MODEL", "gemini-2.5-flash").strip()
    return ChatGoogleGenerativeAI(
        model=model_name,
        google_api_key=api_key,
        temperature=0.2,
    )


class GenerateDescriptionsRequest(BaseModel):
    modules: List[Dict[str, Any]]
    client_name: Optional[str] = None
    user_id: Optional[int] = None


def format_analyze_user_prompt(
    module_name: str,
    source_ref: str,
    record_count: int,
    fields: List[Dict[str, Any]],
    sample_records: List[Dict[str, Any]],
    candidate_relationships: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Formats module schema, data rows, and candidate relationships into the prompt payload."""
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

    row_samples = [
        {k: v for k, v in r.items() if v not in (None, "", "null", "None")}
        for r in sample_records[:4]
        if isinstance(r, dict)
    ]

    payload = {
        "module_name": module_name,
        "source_reference": source_ref,
        "total_records": record_count,
        "columns": fields_payload,
        "actual_data_rows": row_samples,
        "candidate_relationships": candidate_relationships or [],
    }
    return json.dumps(payload, indent=2, default=str)


def _clean_and_parse_json(raw_content: str) -> Dict[str, Any]:
    """Extracts and parses JSON object from LLM response, stripping markdown fences."""
    clean_json = re.sub(r"^```(?:json)?", "", raw_content.strip(), flags=re.MULTILINE)
    clean_json = re.sub(r"```$", "", clean_json, flags=re.MULTILINE).strip()
    return json.loads(clean_json)


def _apply_field_metadata(
    fields: List[Dict[str, Any]],
    ai_fields: Dict[str, Any],
    ai_field_descs: Dict[str, Any],
) -> None:
    """Applies AI-generated descriptions and mandatory flags to field dictionaries."""
    for f in fields:
        fid = f.get("id")
        field_data = ai_fields.get(fid) if isinstance(ai_fields, dict) else None

        if isinstance(field_data, dict):
            desc = field_data.get("description")
            if desc and isinstance(desc, str) and desc.strip():
                f["description"] = desc.strip()
            if "mandatory" in field_data:
                f["mandatory"] = bool(field_data["mandatory"])
            if field_data.get("mandatory_reason"):
                f["mandatoryReason"] = str(field_data["mandatory_reason"]).strip()
        elif isinstance(field_data, str) and field_data.strip():
            f["description"] = field_data.strip()
        elif fid in ai_field_descs and isinstance(ai_field_descs[fid], str) and ai_field_descs[fid].strip():
            f["description"] = ai_field_descs[fid].strip()


async def generate_descriptions_for_module(
    module: Dict[str, Any],
    llm: Optional[ChatGoogleGenerativeAI],
    candidate_relationships: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Uses LLM agent with full data inspection to generate module and field descriptions."""
    fields = module.get("fields", [])
    if not fields:
        return module

    if not llm:
        raise RuntimeError(f"LLM not available to generate descriptions for module '{module.get('name')}'")

    user_prompt = format_analyze_user_prompt(
        module_name=module.get("name", "Entity"),
        source_ref=module.get("sourceRef", "source"),
        record_count=module.get("recordCount") or len(module.get("records", [])),
        fields=fields,
        sample_records=module.get("records", [])[:4],
        candidate_relationships=candidate_relationships,
    )

    logger.info("Invoking Gemini Agent for descriptions on module '%s'...", module.get("name"))
    response = await llm.ainvoke([
        SystemMessage(content=ANALYZE_SYSTEM_PROMPT),
        HumanMessage(content=user_prompt),
    ])

    data = _clean_and_parse_json(response.content)
    ai_mod_desc = data.get("module_description")
    ai_fields = data.get("fields") or data.get("field_metadata") or {}
    ai_field_descs = data.get("field_descriptions", {})

    if ai_mod_desc and isinstance(ai_mod_desc, str) and ai_mod_desc.strip():
        module["description"] = ai_mod_desc.strip()

    _apply_field_metadata(fields, ai_fields, ai_field_descs)
    return module


async def map_relationships(
    new_modules: List[Dict[str, Any]],
    existing_db_modules: List[Dict[str, Any]],
    candidates: List[Dict[str, Any]],
    llm: Optional[ChatGoogleGenerativeAI],
) -> List[Dict[str, Any]]:
    """Sends 4 rows of the new table + 4 rows of each DB table directly to Gemini to discover relationships."""
    if not new_modules or (len(new_modules) < 2 and not existing_db_modules):
        return []
    if not llm:
        raise RuntimeError("LLM not available to evaluate candidate relationships")

    # Package 4 sample rows for the incoming table and each existing DB table
    new_tables_payload = [
        {
            "name": m.get("name"),
            "columns": [{"name": f.get("canonicalName") or f.get("sourceName"), "type": f.get("dataType")} for f in m.get("fields", [])],
            "sample_rows": [{k: v for k, v in r.items() if v not in (None, "", "null", "None")} for r in m.get("records", [])[:4] if isinstance(r, dict)]
        }
        for m in new_modules
    ]
    db_tables_payload = [
        {
            "name": m.get("name") or m.get("id"),
            "columns": [{"name": f.get("canonicalName") or f.get("sourceName"), "type": f.get("dataType")} for f in m.get("fields", [])],
            "sample_rows": [{k: v for k, v in r.items() if v not in (None, "", "null", "None")} for r in m.get("sample_records", [])[:4] if isinstance(r, dict)]
        }
        for m in existing_db_modules
    ]

    prompt_payload = {
        "new_tables": new_tables_payload,
        "database_tables": db_tables_payload,
        "candidate_hints": candidates or []
    }
    prompt = json.dumps(prompt_payload, indent=2, default=str)
    logger.info("Invoking Gemini Agent to discover relationships between %d new table(s) and %d DB table(s)...", len(new_modules), len(existing_db_modules))
    response = await llm.ainvoke([
        SystemMessage(content=ANALYZE_SYSTEM_PROMPT),
        HumanMessage(content=f"Compare every table in new_tables against each other AND against each table in database_tables using their 4 sample rows and columns. Return all verified enterprise relationships in 'relationships':\n{prompt}"),
    ])
    data = _clean_and_parse_json(response.content)
    raw_relationships = data.get("relationships", [])

    def _norm(val: Any) -> str:
        return re.sub(r"[^a-z0-9]", "", str(val or "").lower())

    all_mods_combined = new_modules + existing_db_modules

    def _resolve_mod_and_fld(mod_val: str, fld_val: str):
        norm_m = _norm(mod_val)
        norm_f = _norm(fld_val)
        m = next((mod for mod in all_mods_combined if _norm(mod.get("name")) == norm_m or _norm(mod.get("id")) == norm_m), None)
        if not m:
            return None
        m_id = str(m.get("id") or m.get("name"))
        m_name = str(m.get("name") or m.get("id"))

        f = next((fld for fld in m.get("fields", []) if _norm(fld.get("canonicalName")) == norm_f or _norm(fld.get("sourceName")) == norm_f or _norm(fld.get("id")) == norm_f), None)
        if not f:
            return None
        f_id = str(f.get("id") or f.get("sourceName") or fld_val)
        f_name = str(f.get("sourceName") or f.get("canonicalName") or fld_val)
        return m_id, m_name, f_id, f_name

    MIN_RELATIONSHIP_CONFIDENCE = 0.50
    seen_edges = set()
    formatted_relationships: List[Dict[str, Any]] = []
    for rel in raw_relationships:
        if not isinstance(rel, dict):
            continue

        raw_conf = rel.get("confidence")
        try:
            conf = float(raw_conf) if raw_conf is not None else 0.0
        except (TypeError, ValueError):
            continue
        if conf < MIN_RELATIONSHIP_CONFIDENCE:
            continue

        raw_from_m = str(rel.get("from_module", ""))
        raw_from_f = str(rel.get("from_field", ""))
        raw_to_m = str(rel.get("to_module", ""))
        raw_to_f = str(rel.get("to_field", ""))

        from_resolved = _resolve_mod_and_fld(raw_from_m, raw_from_f)
        to_resolved = _resolve_mod_and_fld(raw_to_m, raw_to_f)
        if not from_resolved or not to_resolved:
            continue
        from_mod_id, from_mod_name, from_fld_id, from_fld_name = from_resolved
        to_mod_id, to_mod_name, to_fld_id, to_fld_name = to_resolved

        if from_mod_id == to_mod_id and from_fld_id == to_fld_id:
            continue
        edge_key = (from_mod_id, from_fld_id, to_mod_id, to_fld_id)
        if edge_key in seen_edges:
            continue
        seen_edges.add(edge_key)

        # Normalize type for frontend dropdown compatibility ('many-to-one')
        rel_type = str(rel.get("type", "many-to-one")).replace("_", "-")

        formatted_relationships.append({
            "id": f"rel_{uuid.uuid4().hex[:10]}",
            "fromModuleId": from_mod_id,
            "fromModuleName": from_mod_name,
            "fromFieldId": from_fld_id,
            "fromFieldName": from_fld_name,
            "toModuleId": to_mod_id,
            "toModuleName": to_mod_name,
            "toFieldId": to_fld_id,
            "toFieldName": to_fld_name,
            "type": rel_type,
            "description": rel.get("description", ""),
            "confidence": conf,
            "status": str(rel.get("status", "CONFIRMED")),
            "aiSuggested": True,
        })
    logger.info("Gemini Agent evaluated %d verified relationship(s):", len(formatted_relationships))
    for r in formatted_relationships:
        logger.info(
            "  -> %s.%s -> %s.%s (%s, confidence=%.2f)",
            r.get("fromModuleName"), r.get("fromFieldName"),
            r.get("toModuleName"), r.get("toFieldName"),
            r.get("type"), r.get("confidence", 0.0),
        )
    return formatted_relationships


async def run_description_agent(
    modules: List[Dict[str, Any]],
    client_name: Optional[str] = None,
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Processes all modules through the AI description agent, scoped to client_name and user_id."""
    if not modules:
        return {"ok": True, "modules": [], "relationships": []}

    llm = _get_llm()
    if not llm:
        raise RuntimeError("Google Gemini LLM could not be initialized. Check GOOGLE_API_KEY configuration.")

    enriched_modules: List[Dict[str, Any]] = []

    # Detect cross-table candidates against existing database tables (scoped to this client & user)
    existing_db_modules: List[Dict[str, Any]] = []
    all_candidates: List[Dict[str, Any]] = []
    try:
        existing_db_modules = fetch_existing_db_modules(client_name=client_name, user_id=user_id)
        logger.info("Fetched %d existing DB modules for relationship mapping (client=%s, user_id=%s)", len(existing_db_modules), client_name, user_id)
        for mod in modules:
            other_new_mods = [m for m in modules if m.get("name") != mod.get("name")]
            cands = detect_candidate_relationships(mod, other_new_mods + existing_db_modules, client_name=client_name)
            all_candidates.extend(cands)
    except Exception as e:
        logger.warning("Could not fetch DB modules for relationship detection: %s", e)

    for mod in modules:
        mod_candidates = [
            c for c in all_candidates
            if c.get("from_module") == mod.get("name") or c.get("to_module") == mod.get("name")
        ]
        enriched = await generate_descriptions_for_module(mod, llm, candidate_relationships=mod_candidates)
        enriched_modules.append(enriched)

    verified_relationships: List[Dict[str, Any]] = []
    if len(modules) >= 2 or existing_db_modules:
        verified_relationships = await map_relationships(modules, existing_db_modules, all_candidates, llm)

    return {
        "ok": True,
        "modules": enriched_modules,
        "relationships": verified_relationships,
        "dbModules": existing_db_modules,
        "agentUsed": True,
    }
