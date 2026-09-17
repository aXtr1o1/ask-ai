"""
FM Analytics Execution Agent — Router Re-export

Re-exports router capabilities from tool_router.py.
"""
from app.api.advance.execution_agent.prompt.tool_router import (
    ALL_TOOLS,
    CROSS_MODULE_TOOLS,
    DATE_DEPENDENT_TOOLS,
    MODE_FALLBACK_CAPABILITIES,
    MODE_OPERATIONS_MAP,
    NUMERIC_DEPENDENT_TOOLS,
    TOOL_CAPABILITIES,
    get_candidate_capabilities,
    has_date_capability,
    has_date_fields,
    has_numeric_capability,
    has_numeric_fields,
    route_tools,
)

__all__ = [
    "ALL_TOOLS",
    "CROSS_MODULE_TOOLS",
    "DATE_DEPENDENT_TOOLS",
    "MODE_FALLBACK_CAPABILITIES",
    "MODE_OPERATIONS_MAP",
    "NUMERIC_DEPENDENT_TOOLS",
    "TOOL_CAPABILITIES",
    "get_candidate_capabilities",
    "has_date_capability",
    "has_date_fields",
    "has_numeric_capability",
    "has_numeric_fields",
    "route_tools",
]
