"""
recovery/prompt.py — System prompt for the recovery LLM.

Single constant: RECOVERY_SYSTEM_PROMPT

Assembled from named section constants in prompt_helpers.py.
To edit any section, open prompt_helpers.py and change the
corresponding constant. This file only joins them.
"""
from app.api.advance.execution_agent.recovery.prompt_helpers import (
    ROLE_HEADER,
    CONTEXT_KEYS_SECTION,
    CONTEXT_USAGE_SECTION,
    DATE_RULES_SECTION,
    DATA_ARG_RULES_SECTION,
    CAPABILITY_BOUNDARIES_SECTION,
    CORE_RULES_SECTION,
    ERROR_TYPES_SECTION,
    FUNCTION_SIGNATURE_SECTION,
    VERIFICATION_SECTION,
    OUTPUT_FORMAT_SECTION,
)

RECOVERY_SYSTEM_PROMPT = "\n\n".join([
    ROLE_HEADER,
    CONTEXT_KEYS_SECTION,
    CONTEXT_USAGE_SECTION,
    DATE_RULES_SECTION,
    DATA_ARG_RULES_SECTION,
    CAPABILITY_BOUNDARIES_SECTION,
    CORE_RULES_SECTION,
    ERROR_TYPES_SECTION,
    FUNCTION_SIGNATURE_SECTION,
    VERIFICATION_SECTION,
    OUTPUT_FORMAT_SECTION,
]).strip()
