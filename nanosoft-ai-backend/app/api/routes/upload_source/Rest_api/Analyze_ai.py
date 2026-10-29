import json
import logging
import re
from typing import Any, Dict, List, Optional
from pydantic import BaseModel
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import SystemMessage, HumanMessage

from app.config import settings
from .analyze_prompts import ANALYZE_SYSTEM_PROMPT, format_analyze_user_prompt

logger = logging.getLogger("analyze_ai")


class GenerateDescriptionsRequest(BaseModel):
    modules: List[Dict[str, Any]]


def _get_llm() -> Optional[ChatGoogleGenerativeAI]:
    """Initializes Gemini model if credentials exist and are valid."""
    api_key = getattr(settings, "GOOGLE_API_KEY", "")
    if not api_key or api_key == "fake-api-key-for-testing":
        return None
    try:
        model_name = getattr(settings, "GOOGLE_AI_MODEL", "gemini-2.5-flash").strip()
        return ChatGoogleGenerativeAI(
            model=model_name,
            google_api_key=api_key,
            temperature=0.2,
        )
    except Exception as e:
        logger.warning("Could not initialize ChatGoogleGenerativeAI: %s", e)
        return None


def _fallback_descriptions(module: Dict[str, Any]) -> Dict[str, Any]:
    """Smart heuristic fallback when LLM is offline or unconfigured."""
    mod_name = module.get("name", "Entity")
    fields = module.get("fields", [])
    record_count = module.get("recordCount") or len(module.get("records", []))
    records_str = f" across {record_count:,} records" if record_count > 0 else ""

    if not module.get("description") or "imported from" in module.get("description", "").lower():
        module["description"] = f"Central enterprise repository for {mod_name.lower()} data, tracking {len(fields)} attributes{records_str} imported from {module.get('sourceRef', 'source')}."

    for f in fields:
        st = f.get("semanticType", "text")
        name = f.get("semanticName") or f.get("canonicalName") or "attribute"
        enums = f.get("enums", [])

        # Mandatory status defaults to False unless explicitly selected by the AI agent
        if "mandatory" not in f:
            f["mandatory"] = False
            f["mandatoryReason"] = ""

        if f.get("description") and f.get("description") != "No description":
            continue

        if st == "identifier":
            f["description"] = f"Unique identifier code used to track the {mod_name.lower()} record ({name.lower()})."
        elif st == "name":
            f["description"] = f"Primary human-readable label identifying the {mod_name.lower()}."
        elif st == "status":
            enum_str = f" (e.g. {', '.join([e['value'] for e in enums[:3]])})" if enums else ""
            f["description"] = f"Current operational or lifecycle status of the {mod_name.lower()}{enum_str}."
        elif st == "category":
            enum_str = f" (e.g. {', '.join([e['value'] for e in enums[:3]])})" if enums else ""
            f["description"] = f"Classification grouping defining the {mod_name.lower()} category{enum_str}."
        elif st == "currency":
            f["description"] = f"Monetary cost or valuation associated with the {mod_name.lower()} ({name.lower()})."
        elif st == "date":
            f["description"] = f"Timestamp or calendar date recording when this {mod_name.lower()} event occurred."
        elif st == "quantity":
            f["description"] = f"Numerical count or volume metric for the {mod_name.lower()}."
        elif st == "description":
            f["description"] = f"Detailed free-text comments or administrative remarks regarding the {mod_name.lower()}."
        else:
            f["description"] = f"Standard enterprise attribute storing {name.lower()} for the {mod_name.lower()}."

    return module


async def generate_descriptions_for_module(
    module: Dict[str, Any],
    llm: Optional[ChatGoogleGenerativeAI],
) -> Dict[str, Any]:
    """Uses LLM agent with full data inspection to generate module and field descriptions."""
    fields = module.get("fields", [])
    if not fields:
        return _fallback_descriptions(module)

    if not llm:
        logger.info("LLM not available; using smart heuristic descriptions for module '%s'", module.get("name"))
        return _fallback_descriptions(module)

    user_prompt = format_analyze_user_prompt(
        module_name=module.get("name", "Entity"),
        source_ref=module.get("sourceRef", "source"),
        record_count=module.get("recordCount") or len(module.get("records", [])),
        fields=fields,
        sample_records=module.get("records", [])[:4],
    )

    try:
        logger.info("Invoking Gemini Agent for descriptions on module '%s'...", module.get("name"))
        response = await llm.ainvoke([
            SystemMessage(content=ANALYZE_SYSTEM_PROMPT),
            HumanMessage(content=user_prompt),
        ])

        raw_content = response.content.strip()
        clean_json = re.sub(r"^```(?:json)?", "", raw_content, flags=re.MULTILINE)
        clean_json = re.sub(r"```$", "", clean_json, flags=re.MULTILINE).strip()

        data = json.loads(clean_json)
        ai_mod_desc = data.get("module_description")
        ai_fields = data.get("fields") or data.get("field_metadata") or {}
        ai_field_descs = data.get("field_descriptions", {})

        if ai_mod_desc and isinstance(ai_mod_desc, str) and ai_mod_desc.strip():
            module["description"] = ai_mod_desc.strip()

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
                elif f.get("mandatory") and not f.get("mandatoryReason"):
                    f["mandatoryReason"] = "Required enterprise record attribute."
            elif isinstance(field_data, str) and field_data.strip():
                f["description"] = field_data.strip()
            elif fid in ai_field_descs and isinstance(ai_field_descs[fid], str) and ai_field_descs[fid].strip():
                f["description"] = ai_field_descs[fid].strip()

        # Apply fallback for any fields that were missed by the LLM
        return _fallback_descriptions(module)

    except Exception as e:
        logger.error("LLM description generation encountered error: %s. Using heuristic fallbacks.", e)
        return _fallback_descriptions(module)


async def run_description_agent(modules: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Processes all modules through the AI description agent."""
    if not modules:
        return {"ok": True, "modules": []}

    llm = _get_llm()
    enriched_modules: List[Dict[str, Any]] = []

    for mod in modules:
        enriched = await generate_descriptions_for_module(mod, llm)
        enriched_modules.append(enriched)

    return {
        "ok": True,
        "modules": enriched_modules,
        "agentUsed": llm is not None,
    }
