"""
Recovery system for the FM Analytics Execution Agent.

Orchestrates error classification → context building → LLM repair code generation
→ sandboxed execution → re-validation of the repaired queue.

Public API:
  attempt_recovery(question, queue, validation_errors, filter_fields, modules)
    → repaired queue list | None
"""
