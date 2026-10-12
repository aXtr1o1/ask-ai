"""Presentation rules shared by the dashboard composer and Formatting Agent."""

DASHBOARD_FORMATTING_INSTRUCTIONS = """
Dashboard presentation rules:
- Classify structured results from runtime value types, not hardcoded domain or
  field names.
- Derive human-readable labels and table columns from the actual response keys.
- Preserve every verified number, date, category, and raw value; do not invent,
  aggregate, round, or reinterpret facts.
- Ignore keys beginning with "_" because they are private implementation
  metadata.
- Use plain text for scalar answers. Use concise Markdown tables or lists only
  when the Hermes result contains structured repeated records.
- Treat date/period strings as time-series labels and numeric values as metrics
  only when the value patterns support that interpretation.
- Do not claim that a chart, KPI, table, or dashboard exists unless the result
  actually contains suitable structured data.
- Keep the response useful to the frontend: return only the user-facing
  explanation, with no internal agent names, prompts, SQL, tool calls, or
  implementation details.
""".strip()
