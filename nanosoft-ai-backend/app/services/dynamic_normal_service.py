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
from app.api.advance_dynamic.Understanding_Agent.conversation_memory import conversation_memory
from app.api.advance_dynamic.catalog import get_client_metadata, get_client_enum_block, get_client_module_fields_map
from app.tools.schemabreakdown_tool import query_dynamic_records
from app.services.session_service import get_chat_history_for_session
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

    @staticmethod
    def _extract_requested_limit(query: str) -> Optional[int]:
        """Extract an explicitly requested list size without relying on model interpretation."""
        match = re.search(
            r"\b(?:list|show|display|return|fetch|retrieve|get)\s+"
            r"(?:me\s+)?(?:the\s+)?(\d+)\b|\b(?:top|first)\s+(\d+)\b",
            query,
            re.IGNORECASE,
        )
        if not match:
            return None
        requested = next((value for value in match.groups() if value is not None), None)
        return int(requested) if requested and int(requested) > 0 else None

    def _generate_context_briefing(
        self,
        query: str,
        client_name: str,
        module: str,
        result_summary: str,
        records: List[Dict[str, Any]],
        is_graph: bool = False,
    ) -> str:
        """
        Synthesizes a concise operational briefing grounded in the query result,
        dataset purpose, field definitions, and sample retrieved records.
        """
        if not records:
            return f"No matching records found in **{module}**."

        catalog = get_client_module_fields_map(client_name)
        mod_info = catalog.get(module, {})
        module_desc = mod_info.get("description", "")
        field_descs = mod_info.get("fields") or {}

        fields_summary = "\n".join(f"  - {col}: {desc}" for col, desc in list(field_descs.items())[:15])
        sample_json = json.dumps(records[:5], default=str)
        sample_note = f"Showing {min(len(records), 5)} sample records out of {len(records)} retrieved records."

        detail_rule = (
            "1. Write 2 to 3 insightful sentences explaining what the chart represents, the dataset purpose, and notable highs, lows, or patterns visible in the sample.\n"
            "2. Do NOT repeat the exact result_summary sentence above.\n"
            if is_graph else
            "1. Write 1 to 2 insightful sentences explaining what the records represent, based on the dataset purpose, statuses, categories, or key attributes visible in the sample.\n"
            "2. Do NOT repeat or paraphrase the result already shown above. Do not state any counts or numeric totals.\n"
        )
        prompt = (
            f"You are Iqqra, an in-app data assistant.\n"
            f"Write concise, informative context about the query results, "
            f"strictly grounded in the retrieved dataset and its schema definitions.\n\n"
            f"USER QUESTION: \"{query}\"\n"
            f"DATASET: {module}\n"
            f"DATASET PURPOSE: {module_desc}\n"
            f"RESULT ALREADY SHOWN TO USER: {result_summary}\n\n"
            f"FIELD DEFINITIONS:\n{fields_summary}\n\n"
            f"SAMPLE SCOPE: {sample_note} The sample is truncated for context and is not the result count.\n"
            f"SAMPLE RETRIEVED RECORDS:\n{sample_json}\n\n"
            f"INSTRUCTIONS:\n"
            f"{detail_rule}"
            f"3. The sample is context only; do not infer facts about records that are not shown.\n"
            f"4. Output text only. No markdown bold (**), no markdown tables, no raw JSON, no preamble, no filler.\n"
        )

        ai_msg = self.model.invoke([HumanMessage(content=prompt)])
        content = ai_msg.content
        if isinstance(content, list):
            content = " ".join(str(c.get("text", c)) if isinstance(c, dict) else str(c) for c in content)
        context = str(content).strip()
        return f"{result_summary} {context}" if context else result_summary

    async def _sync_db_memory(self, session_id: str, owner: str) -> None:
        """DBMemorySync: for old/resumed chats only — restores the last 5 persisted turns from the database when session memory is empty."""
        if not owner or conversation_memory.get_history(session_id):
            return
        history = await get_chat_history_for_session(owner, session_id)
        recent = history[-5:]
        loaded = 0
        for item in recent:
            q = (item.get("query") or "").strip()
            if not q:
                continue
            conversation_memory.add_turn(
                session_id=session_id,
                user_query=q,
                query_summary=q,
                intent="general",
                general_response=item.get("assistant") or "",
            )
            loaded += 1
        if loaded:
            logger.info("🔄 [DBMemorySync] Loaded %d prior turn(s) from DB for session='%s'", loaded, session_id)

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
        await self._sync_db_memory(session_id, user_name or client_name)
        # 1. Understanding Agent
        ua_result = classify_dynamic_query(
            query=query,
            session_id=session_id,
            client_name=client_name,
        )

        intent = ua_result.get("intent", "general")
        if intent != "db_query":
            general_resp = ua_result.get("general_response") or "I am here to help you query your uploaded data."
            conversation_memory.add_turn(
                session_id=session_id,
                user_query=query,
                query_summary=ua_result.get("query_summary") or query,
                intent=intent,
                general_response=general_resp,
            )
            return general_resp, None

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
        limit = self._extract_requested_limit(query) or payload.get("limit")

        sort_by = payload.get("sort_by")
        sort_dir = payload.get("sort_dir") or "DESC"

        # 4. Fetch records via universal SP v2 (fetch full set before grouping/aggregating)
        is_agg_or_group = bool(payload.get("group_by") or payload.get("aggregate"))
        db_res = query_dynamic_records(
            client_name=client_name,
            service_key=target_mod,
            filters=filters,
            sort_by=sort_by,
            sort_dir=sort_dir,
            limit=None if is_agg_or_group else limit,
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

                source_count = len(df)
                records = _clean_records(grouped.to_dict(orient="records"))
                if limit and limit > 0:
                    records = records[:limit]
                total_count = len(records)
                if agg in ("SUM", "AVG", "MIN", "MAX") and resolved_agg_field:
                    result_summary = (
                        f"Grouped {source_count} {target_mod} records by {resolved_group} "
                        f"into {total_count} groups ({agg.lower()} of {resolved_agg_field})."
                    )
                else:
                    result_summary = f"Grouped {source_count} {target_mod} records by {resolved_group} into {total_count} groups."
                summary_text = self._generate_context_briefing(
                    query=query,
                    client_name=client_name,
                    module=target_mod,
                    result_summary=result_summary,
                    records=records,
                    is_graph=(payload.get("response_type") == "graph"),
                )
                data_payload = {
                    "type": "graph" if payload.get("response_type") == "graph" else "table",
                    "module": target_mod,
                    "total_count": total_count,
                    "records": records,
                }
                conversation_memory.add_turn(
                    session_id=session_id, user_query=query, query_summary=query_summary,
                    intent="db_query", modules=[target_mod],
                    filter_values={target_mod: filters} if filters else {},
                )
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
                    result_summary=f"There are {total_count} matching {target_mod} records.",
                    records=records,
                )
                data_payload = {
                    "type": "count",
                    "module": target_mod,
                    "total_count": total_count,
                    "records": [],
                }
                conversation_memory.add_turn(
                    session_id=session_id, user_query=query, query_summary=query_summary,
                    intent="db_query", modules=[target_mod],
                    filter_values={target_mod: filters} if filters else {},
                )
                return summary_text, data_payload
            if resolved_agg_field and agg in ("SUM", "AVG", "MIN", "MAX"):
                try:
                    num_series = pd.to_numeric(df[resolved_agg_field], errors="coerce").dropna()
                    if num_series.empty:
                        return f"No valid numeric values found in {agg_field} for {target_mod}.", None
                    agg_ops = {
                        "SUM": ("total", num_series.sum),
                        "AVG": ("average", num_series.mean),
                        "MIN": ("minimum", num_series.min),
                        "MAX": ("maximum", num_series.max),
                    }
                    agg_label, agg_fn = agg_ops[agg]
                    val = round(float(agg_fn()), 2)
                    summary_text = self._generate_context_briefing(
                        query=query,
                        client_name=client_name,
                        module=target_mod,
                        result_summary=(
                            f"The {agg_label} {agg_field} across {len(num_series)} "
                            f"{target_mod} records is {val:,.2f}."
                        ),
                        records=records,
                    )
                    conversation_memory.add_turn(
                        session_id=session_id, user_query=query, query_summary=query_summary,
                        intent="db_query", modules=[target_mod],
                        filter_values={target_mod: filters} if filters else {},
                    )
                    return summary_text, None
                except Exception as e:
                    logger.warning("Scalar aggregate in python failed: %s", e)

        # Case C: Standard record list / table presentation
        limit_int = int(limit) if limit is not None and not isinstance(limit, bool) and str(limit).strip().isdigit() and int(limit) > 0 else None
        is_limited = limit_int is not None and len(records) < total_count
        context_count = len(records) if is_limited else total_count
        data_payload = {
            "type": "table",
            "module": target_mod,
            "total_count": total_count,
            "records": records,
        }
        summary_text = self._generate_context_briefing(
            query=query,
            client_name=client_name,
            module=target_mod,
            result_summary=(
                f"There are {context_count} {target_mod} records as requested."
                if is_limited
                else f"There are {context_count} total matching {target_mod} records."
            ),
            records=records,
        )
        conversation_memory.add_turn(
            session_id=session_id, user_query=query, query_summary=query_summary,
            intent="db_query", modules=[target_mod],
            filter_values={target_mod: filters} if filters else {},
        )
        return summary_text, data_payload


dynamic_normal_service = DynamicNormalService()
