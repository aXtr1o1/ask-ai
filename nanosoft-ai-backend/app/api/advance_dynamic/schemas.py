# Dynamic pipeline schemas — same as static AdvancePipelineState with client_name added
from pydantic import BaseModel, Field
from typing import TypedDict, Optional


# ── API Request ───────────────────────────────────────────────────────────────
class DynamicAdvanceAskRequest(BaseModel):
    query:       str = Field(..., description="The user's question or query")
    session_id:  str = Field(..., description="Unique session identifier")
    client_name: str = Field(..., description="Client/organisation identifier (used to look up schema)")
    user_name:   str = Field(default="", description="The user's external ID from frontend")
    user_id:     str = Field(default="", description="The user's numeric ID from frontend")


# ── Internal Pipeline State ───────────────────────────────────────────────────
# LangGraph shared memory — carries ONLY what one node needs to pass to the next.
class DynamicAdvancePipelineState(TypedDict):

    # ── Input (set once by service.py) ───────────────────────────────────────
    query:       str
    session_id:  str
    client_name: str
    user_name:   str
    user_id:     str

    # ── Understanding Agent output ────────────────────────────────────────────
    intent:               str
    query_summary:        Optional[str]
    modules:              list
    response_format:      str
    user_specified_format: bool
    execution_mode:       Optional[str]
    execution_operations: list[str]
    general_response:     Optional[str]
    web_search_summary:   Optional[str]

    ua_token_usage: dict

    # ── Analysis Agent output ─────────────────────────────────────────────────
    filter_fields: dict
    filter_values: dict
    limit:         Optional[int]

    aa_token_usage: dict

    # ── Retrieval + Preprocessing output ─────────────────────────────────────
    retrieved_data: dict

    # ── Execution Agent output ────────────────────────────────────────────────
    execution_result:   Optional[dict]
    formatting_context: Optional[dict]

    ea_token_usage: dict

    # ── Formatting Agent output ───────────────────────────────────────────────
    formatted_result: Optional[dict]

    fa_token_usage: dict

    # ── Final usage / billing ─────────────────────────────────────────────────
    total_tokens:  int
    credits_used:  float

