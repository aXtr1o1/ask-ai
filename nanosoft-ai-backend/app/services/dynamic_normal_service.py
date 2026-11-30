# Dynamic Normal Iqqra service — Level 1 question answering (retrieval, filter, count, sum, avg, group, sort) on arbitrary uploaded datasets
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage

from app.config import settings
from app.api.advance_dynamic.Understanding_Agent.agent import classify_dynamic_query
from app.api.advance_dynamic.catalog import get_client_metadata, get_client_enum_block, get_client_module_fields_map
from app.tools.schemabreakdown_tool import query_dynamic_records
from app.api.advance_dynamic.execution_agent.tools.tool_helpers import _safe_apply, _clean_records
from app.prompts.dynamic_system_prompt import (
    get_dynamic_level_check_prompt,
    get_dynamic_payload_prompt,
)

logger = logging.getLogger("dynamic_normal_service")


# =============================================================================
# DYNAMIC NORMAL SERVICE CLASS
# =============================================================================

class DynamicNormalService:
    """Handles Level 1 conversational queries for user-uploaded arbitrary data sources."""

    def __init__(self):
        self.model = ChatGoogleGenerativeAI(
            model=settings.GOOGLE_AI_MODEL,
            google_api_key=settings.GOOGLE_API_KEY,
            temperature=0.0,
        )

    def _check_level(self, query_summary: str) -> int:
        """Determines if the query is Level 1 (retrieval) or Level 2+ (needs Advance pipeline)."""
        prompt = get_dynamic_level_check_prompt(query_summary)
        try:
            ai_msg = self.model.invoke([HumanMessage(content=prompt)])
            content = ai_msg.content
            if isinstance(content, list):
                content = " ".join(str(c.get("text", c)) if isinstance(c, dict) else str(c) for c in content)
            clean_str = re.sub(r"^```(?:json)?\s*", "", str(content).strip())
            clean_str = re.sub(r"\s*```$", "", clean_str).strip()
            data = json.loads(clean_str)
            return int(data.get("level", 1))
        except Exception as e:
            logger.warning("Level check parsing failed (%s), defaulting to Level 1", e)
            return 1

    def _extract_payload(self, query_summary: str, client_name: str, module: str) -> Dict[str, Any]:
        """Extracts column filters, sorting, grouping, and aggregations for the selected dynamic module."""
        meta = get_client_metadata(client_name, [module]).get(module, {})
        enum_block = get_client_enum_block(client_name, [module])
        columns_desc = "\n".join(f"  - {col}: {desc}" for col, desc in meta.items())

        prompt = get_dynamic_payload_prompt(
            query_summary=query_summary,
            module=module,
            metadata_block=columns_desc,
            enum_block=enum_block,
        )
        try:
            ai_msg = self.model.invoke([HumanMessage(content=prompt)])
            content = ai_msg.content
            if isinstance(content, list):
                content = " ".join(str(c.get("text", c)) if isinstance(c, dict) else str(c) for c in content)
            clean_str = re.sub(r"^```(?:json)?\s*", "", str(content).strip())
            clean_str = re.sub(r"\s*```$", "", clean_str).strip()
            return json.loads(clean_str)
        except Exception as e:
            logger.error("Failed to extract dynamic payload: %s", e)
            return {
                "filters": {}, "group_by": None, "aggregate": None,
                "agg_field": None, "sort_by": None, "sort_dir": "DESC",
                "limit": None, "response_type": "table"
            }

    def _generate_context_briefing(
        self,
        query: str,
        client_name: str,
        module: str,
        total_count: int,
        records: List[Dict[str, Any]],
    ) -> str:
        """
        Synthesizes a concise 3 to 4 line operational briefing explaining the query results
        grounded in the dataset purpose, field definitions, and sample retrieved records.
        """
        if total_count == 0 or not records:
            return f"No matching records found in **{module}**."

        catalog = get_client_module_fields_map(client_name)
        mod_info = catalog.get(module, {})
        module_desc = mod_info.get("description", "")
        field_descs = mod_info.get("fields") or {}

        fields_summary = "\n".join(f"  - {col}: {desc}" for col, desc in list(field_descs.items())[:15])
        sample_json = json.dumps(records[:5], default=str)

        prompt = (
            f"You are Iqqra, an in-app data assistant.\n"
            f"Synthesize a concise, informative, and naturally flowing operational briefing answering the user's question, "
            f"strictly grounded in the retrieved dataset and its schema definitions.\n\n"
            f"USER QUESTION: \"{query}\"\n"
            f"DATASET: {module}\n"
            f"DATASET PURPOSE: {module_desc}\n"
            f"TOTAL MATCHING RECORDS: {total_count}\n\n"
            f"FIELD DEFINITIONS:\n{fields_summary}\n\n"
            f"SAMPLE RETRIEVED RECORDS:\n{sample_json}\n\n"
            f"INSTRUCTIONS:\n"
            f"1. Write a single, cohesive paragraph (2 to 3 sentences total).\n"
            f"2. Begin by clearly stating the total matching records found (e.g. 'There are **{total_count}** {module} registered in the system.').\n"
            f"3. In the same paragraph, provide 1 to 2 insightful sentences explaining what these records represent based on the dataset purpose, common statuses, categories, or key attributes visible in the retrieved records.\n"
            f"4. Let the sentences flow naturally in one continuous paragraph—do NOT insert line breaks between sentences.\n"
            f"5. Output text only. No markdown tables, no raw JSON, no preamble, no filler.\n"
        )

        ai_msg = self.model.invoke([HumanMessage(content=prompt)])
        content = ai_msg.content
        if isinstance(content, list):
            content = " ".join(str(c.get("text", c)) if isinstance(c, dict) else str(c) for c in content)
        return str(content).strip()
        # Fallback hashed out to fail fast and surface real errors directly:
        # except Exception as e:
        #     return f"There are **{total_count}** matching records in **{module}**."

    async def process_dynamic_query(
        self,
        query: str,
        session_id: str,
        client_name: str,
        user_name: str = "",
        user_id: Optional[int] = None,
    ) -> Tuple[str, Optional[Dict[str, Any]]]:
        """
        Processes a dynamic Level 1 query:
        1. Classifies intent via Dynamic Understanding Agent.
        2. Scope check: redirects Level 2+ questions to Dynamic Advance.
        3. Retrieves records from schemabreakdown.sp_universal_query_v2.
        4. Applies in-memory aggregations / groupings / sorting.
        5. Returns natural language summary text + data payload.
        """
        if not client_name or client_name.strip() in ("", "anonymous", "null", "undefined"):
            return "Organization name is required to query data. Please log in to your account.", None
        # 1. Understanding Agent
        ua_result = classify_dynamic_query(
            query=query,
            session_id=session_id,
            client_name=client_name,
        )

        intent = ua_result.get("intent", "general")
        if intent != "db_query":
            return ua_result.get("general_response") or "I am here to help you query your uploaded data.", None

        modules = ua_result.get("modules") or []
        if not modules:
            return "I could not find any registered dataset matching your question. Please verify your uploaded sources.", None

        query_summary = ua_result.get("query_summary") or query

        # 2. Level Check Gate
        level = self._check_level(query_summary)
        logger.info(" [Dynamic Level Check] level=%d | query='%s'", level, query_summary[:60])
        if level > 1:
            redirect_msg = (
                "I can help with finding, filtering, counting, summing, and grouping records from your data. "
                "For deeper multi-dataset analytics, trend forecasts, or SLA calculations, please use Dynamic Advance Ask-AI."
            )
            return redirect_msg, None

        # 3. Process primary module
        target_mod = modules[0]
        payload = self._extract_payload(query_summary, client_name, target_mod)
        filters = payload.get("filters") or {}
        limit = payload.get("limit")

        sort_by = payload.get("sort_by")
        sort_dir = payload.get("sort_dir") or "DESC"

        # 4. Fetch records via universal SP v2
        db_res = query_dynamic_records(
            client_name=client_name,
            service_key=target_mod,
            filters=filters,
            sort_by=sort_by,
            sort_dir=sort_dir,
            limit=limit,
            user_id=user_id,
        )
        records = db_res.get("p_list") or []
        total_count = db_res.get("p_count") or len(records)

        # 4b. Post-filter by Date in Python (guarantees accurate date parsing & range comparison)
        date_filters = payload.get("date_filters") or []
        if date_filters and records:
            df_unfiltered = pd.DataFrame(records)
            df_filtered, err = _safe_apply(df_unfiltered, date_filters)
            if not err:
                records = _clean_records(df_filtered.to_dict("records"))
                total_count = len(records)
                logger.info("📅 [Dynamic Normal] Applied date_filters: %s | count before=%d after=%d",
                            date_filters, len(df_unfiltered), total_count)
            else:
                logger.warning("⚠️ [Dynamic Normal] Date filter application warning: %s", err)

        if not records:
            if date_filters:
                date_descs = [f"{df.get('field')} {df.get('operator')} {df.get('value')}" for df in date_filters]
                return f"No records found in **{target_mod}** matching the date criteria ({', '.join(date_descs)}).", None
            return f"No records found in **{target_mod}** matching the specified filters.", None

        # 5. Handle In-Memory Grouping / Aggregation / Sorting in Python
        group_by = payload.get("group_by")
        agg = (payload.get("aggregate") or "").upper()
        agg_field = payload.get("agg_field")

        df = pd.DataFrame(records)

        # Match column names case-insensitively
        def _find_col(col_name: Optional[str]) -> Optional[str]:
            if not col_name:
                return None
            lower_map = {c.lower(): c for c in df.columns}
            return lower_map.get(col_name.lower())

        resolved_group = _find_col(group_by)
        resolved_agg_field = _find_col(agg_field)

        # Case A: Grouped aggregation (e.g. count by category, sum of amount by department)
        if resolved_group:
            try:
                if agg in ("SUM", "AVG", "MIN", "MAX") and resolved_agg_field:
                    df[resolved_agg_field] = pd.to_numeric(df[resolved_agg_field], errors="coerce")
                    if agg == "SUM":
                        grouped = df.groupby(resolved_group, dropna=False)[resolved_agg_field].sum().reset_index()
                    elif agg == "AVG":
                        grouped = df.groupby(resolved_group, dropna=False)[resolved_agg_field].mean().round(2).reset_index()
                    elif agg == "MIN":
                        grouped = df.groupby(resolved_group, dropna=False)[resolved_agg_field].min().reset_index()
                    else:
                        grouped = df.groupby(resolved_group, dropna=False)[resolved_agg_field].max().reset_index()
                else:
                    grouped = df.groupby(resolved_group, dropna=False).size().reset_index(name="count")

                records = grouped.to_dict(orient="records")
                total_count = len(records)
                summary_text = f"Grouped **{target_mod}** by **{resolved_group}** ({total_count} groups):"
                data_payload = {
                    "type": "graph" if payload.get("response_type") == "graph" else "table",
                    "module": target_mod,
                    "total_count": total_count,
                    "records": records,
                }
                return summary_text, data_payload
            except Exception as e:
                logger.warning("Grouping in python failed: %s", e)

        # Case B: Total aggregation across dataset without grouping (e.g. total count, total revenue)
        if agg:
            if agg == "COUNT":
                summary_text = self._generate_context_briefing(
                    query=query,
                    client_name=client_name,
                    module=target_mod,
                    total_count=total_count,
                    records=records,
                )
                data_payload = {
                    "type": "count",
                    "module": target_mod,
                    "total_count": total_count,
                    "records": [],
                }
                return summary_text, data_payload
            if resolved_agg_field and agg in ("SUM", "AVG", "MIN", "MAX"):
                try:
                    num_series = pd.to_numeric(df[resolved_agg_field], errors="coerce").dropna()
                    if agg == "SUM":
                        val = round(num_series.sum(), 2)
                        return f"The total **{agg_field}** in **{target_mod}** is **{val:,.2f}**.", None
                    elif agg == "AVG":
                        val = round(num_series.mean(), 2)
                        return f"The average **{agg_field}** in **{target_mod}** is **{val:,.2f}**.", None
                    elif agg == "MIN":
                        val = round(num_series.min(), 2)
                        return f"The minimum **{agg_field}** in **{target_mod}** is **{val:,.2f}**.", None
                    elif agg == "MAX":
                        val = round(num_series.max(), 2)
                        return f"The maximum **{agg_field}** in **{target_mod}** is **{val:,.2f}**.", None
                except Exception as e:
                    logger.warning("Scalar aggregate in python failed: %s", e)

        # Case C: Standard record list / table presentation
        data_payload = {
            "type": "graph" if payload.get("response_type") == "graph" else "table",
            "module": target_mod,
            "total_count": total_count,
            "records": records,
        }
        summary_text = self._generate_context_briefing(
            query=query,
            client_name=client_name,
            module=target_mod,
            total_count=total_count,
            records=records,
        )
        return summary_text, data_payload


dynamic_normal_service = DynamicNormalService()
