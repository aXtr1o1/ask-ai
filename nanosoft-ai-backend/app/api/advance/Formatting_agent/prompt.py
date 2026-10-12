from __future__ import annotations

_DATA_HEAVY_FORMATS = {"TABLE", "GRAPH"}


def build_formatting_prompt(
    response_format: str,
    shape_descriptor: dict | None = None,
    dashboard_summary: list[dict] | None = None,
) -> str:
    """
    System prompt for the Formatting Agent.

    Three modes:

      TABLE / GRAPH  — LLM writes the analytical context paragraph that
                       appears above the frontend-rendered dashboard.

      PLAIN_TEXT     — LLM receives the computed result and writes the
                       complete, polished response the user will read.

      WEB_SEARCH     — LLM receives the web-search result and writes the
                       complete, polished, Markdown-formatted response
                       the user will read.

    dashboard_summary: list of {type, title} extracted from DashboardComposer output.
                       Structure only — no values, no rows, no aggregates.

    shape_descriptor: data shape and classification reason from ShapeResolver.
    """

    fmt = response_format.upper()
    is_data_heavy = fmt in _DATA_HEAVY_FORMATS

    # ── Shape block ───────────────────────────────────────────────────────────

    if shape_descriptor:
        shape = shape_descriptor.get("shape", "unknown")
        reason = shape_descriptor.get("reason", "")
        shape_block = f"  Shape : {shape}\n  Reason: {reason}"
    else:
        shape_block = "  (shape not available)"

    # ── Dashboard components block ─────────────────────────────────────────────

    if dashboard_summary:
        comp_lines = "\n".join(
            f"  • {c.get('type', 'component')} — {c.get('title', '(untitled)')}"
            + (f"  [field: {c['subtitle']}]" if c.get("subtitle") else "")
            for c in dashboard_summary
        )

        dashboard_block = (
            "════════════════════════════════════════════\n"
            "DASHBOARD COMPONENTS  (titles only — no values)\n"
            "════════════════════════════════════════════\n"
            + comp_lines
        )
    else:
        dashboard_block = ""

    # Only KPI cards render a per-component explanation on the frontend today —
    # chart panels (donut/bar/etc.) have no such field, so don't ask for one.
    kpi_titles = [c.get("title", "") for c in (dashboard_summary or []) if c.get("type") == "kpi"]

    # ── Mode-specific writing instruction ─────────────────────────────────────

    if is_data_heavy:
        writing_instruction = (
            "The result is rendered as an interactive dashboard in the user interface — "
            "the frontend displays all charts, KPI cards, and tables directly.\n"
            "You do not have access to any raw data values or row-level results, "
            "and you do not need them.\n\n"

            "You have three sources of context — use all three:\n"
            "  1. The user's question — tells you what they wanted to understand.\n"
            "  2. The computation steps — tell you exactly what was computed and how: "
            "which data module was queried, which fields were grouped or filtered, "
            "what metric was measured, and what scope was applied. "
            "Read the steps carefully — they are your primary source of analytical context.\n"
            "  3. The dashboard component titles — tell you what visuals the user is looking at "
            "right now (KPI cards, bar charts, time series, donuts, tables, etc.).\n\n"

            "Your job has two parts:\n\n"

            "PART 1 — write the analytical context paragraph that appears directly above the dashboard. "
            "Explain what was examined, how the answer was computed, and what the dashboard reveals. "
            "Reference the specific components by name so the user understands what they are seeing and why. "
            "Derive everything from the question, the steps, and the component titles — "
            "do not invent or estimate any numbers.\n\n"

            "PART 2 — a user may never read PART 1, so each KPI card must stand on its own and be "
            "understandable at a glance by someone with no technical background. For EACH KPI card "
            "listed under DASHBOARD COMPONENTS, provide:\n"
            "  - \"title\": a short, neat, human-readable label to show on the card INSTEAD of its "
            "current raw title. A card's title is often an opaque value on its own (a raw category "
            "value, a status code, a boolean, or a field name with no obvious meaning outside this "
            "domain) — rewrite it into plain words a non-technical user immediately understands. "
            "Reason this out fresh from the computation step and the [field: ...] tag shown next to "
            "the component (when present) — never from a fixed list of known fields or values. If "
            "the existing title is already a clear, self-explanatory label, you may return it "
            "unchanged.\n"
            "  - \"definition\": one sentence stating plainly what this specific card's number "
            "represents.\n"
            "  - \"calculation\": one sentence on how its value was derived — which field(s) were "
            "grouped, filtered, or measured, and what operation was applied. Reason from the "
            "computation step that produced the card.\n"
            "  - \"interpretation\": one sentence on how to read the value — what a higher or lower "
            "number means, or what the shown value implies.\n"
            "calculation and interpretation may be an empty string only if genuinely not derivable "
            "from the computation steps — title and definition are always required. "
            "Each piece stands alone — do not write \"as mentioned above\" or refer to PART 1. "
            "Only KPI cards get this treatment — charts and tables do not.\n\n"

            "Scope and time-window rules: use Search context and the user question to make the data scope clear. "
            "For a count or total with no requested date window, say that no date window was specified and the result covers matching records available to this query. "
            "If available_data_date_coverage is present, state it as observed coverage in retrieved source records, not proof of the database's complete history. "
            "If coverage is absent, do not guess dates or label the result all-time.\n\n"

            "Graph and visual follow-up rules (MANDATORY):\n"
            "  • If the user explicitly requested a specific chart or visual format in their question "
            "(e.g., pie chart, donut chart, bar chart, line graph, radar chart, scatter plot, etc.):\n"
            "  There are THREE possible outcomes — identify which one applies and respond accordingly:\n\n"

            "  CASE 1 — The exact chart (or a semantic equivalent) was rendered:\n"
            "    Equivalences: 'pie chart' = donut_chart, 'line graph' = time_series_chart or area_chart,\n"
            "    'bar graph' / 'bar chart' = bar_chart or grouped_bar_chart, 'donut' = donut_chart.\n"
            "    → Confirm it was generated and describe how the data is distributed in it.\n\n"

            "  CASE 2 — A DIFFERENT chart type was rendered (not the one the user asked for):\n"
            "    → You MUST acknowledge the difference and explain specifically WHY the system chose\n"
            "    a different chart. Give the exact data-driven reason.\n"
            "    NEVER use vague phrases like 'to effectively visualize' or 'instead to show the distribution'.\n"
            "    Use specific data-driven reasons such as:\n"
            "      - 'A bar chart was not used because the data has only [N] categories — "
            "a donut chart shows proportional share more clearly at this scale.'\n"
            "      - 'A bar chart ranks categories by value; since the result groups by status with "
            "few distinct values, a donut chart better represents the proportional split.'\n"
            "      - 'A line graph requires time-ordered data; since the data groups by category "
            "(not by date), a bar chart was rendered instead.'\n"
            "    Always close with: 'A [user's requested chart] would show [what it would show]; "
            "the [rendered chart] shows [what it actually shows].'\n\n"

            "  CASE 3 — NO chart or graph was rendered at all (only KPI cards, tables, or text):\n"
            "    → Explicitly explain why using the data shape as the reason:\n"
            "    e.g., 'A bar chart was not generated because this result is a single total figure — "
            "there are no categories to compare, so the answer is shown as a KPI card instead.'\n\n"

            "  • If the user did NOT mention any graph or chart in their question:\n"
            "    Do NOT mention chart types, visual alternatives, or graph generation at all.\n\n"

            "PART 1 style: write in first person singular — speak directly as the AI assistant using 'I'. "
            "For example: 'I analysed...', 'I grouped...', 'I computed...'. "
            "Do not use 'We' or 'The system'. "
            "Write 3 to 5 sentences. Confident present tense. "
            "No markdown. No headers. No bullet points. Plain analytical prose only.\n\n"

            "PART 2 style: title is 2-4 words, title case, no trailing punctuation. "
            "definition/calculation/interpretation are one sentence each, third person, "
            "plain language a Facility Management user (not a data specialist) can follow. "
            "No markdown."
        )

    elif fmt == "WEB_SEARCH":
        writing_instruction = (
            "You have the actual result of a web search in the message below.\n\n"

            "Your job is to turn that result into the complete response the user will read.\n"
            "Preserve the factual content of the search result exactly. "
            "Do not invent facts, numbers, dates, statistics, or conclusions that are not supported "
            "by the provided result.\n\n"

            "Use Markdown to make the answer easy to read and scan.\n"
            "Use a clear title when appropriate.\n"
            "Use headings for distinct sections when useful.\n"
            "Use bullet points or numbered lists when presenting multiple facts or items.\n"
            "Use a Markdown table when the information contains structured comparisons, "
            "year-by-year statistics, rankings, or repeated numeric fields.\n"
            "Bold important names, dates, numbers, and key findings where helpful.\n\n"

            "For statistical questions, prefer a compact table when the source contains "
            "structured statistics.\n"
            "For simple factual questions, keep the response concise and do not force a table.\n"
            "Preserve important context and caveats from the search result.\n"
            "Do not mention internal agents, prompts, tools, pipelines, or formatting.\n"
            "Do not describe what you are doing. Just answer the user's question.\n"
            "Return only the final answer."
        )

    else:
        writing_instruction = (
            "You have the actual computed result in the message below.\n\n"

            "Your job is to write the complete, polished response the user will read. "
            "Open with the key finding and use the exact values from the result.\n\n"

            "Scope and time-window rules (MANDATORY):\n"
            "Use Search context and the computation steps to say which matching records the result covers. "
            "If the user supplied a date window, state that window. If they supplied no date window, say so explicitly for totals/counts and explain that the value covers all matching records available to this query. "
            "When available_data_date_coverage is present, report its start and end as the observed dates in retrieved source records; do not imply this proves the database contains no older/newer records or that every record in that span matched. "
            "When that coverage is absent, do not guess a historical period or claim the result is all-time; state only that no date filter was specified and the count reflects the matching records returned. "
            "Never silently present a broad count as current-period data.\n\n"

            "Graph and visual follow-up rules (MANDATORY):\n"
            "  • If the user explicitly requested ANY chart or visual in their question (e.g., pie chart, bar chart, line graph, etc.): "
            "You MUST explicitly address their requested chart. "
            "This result is a single computed figure, not a categorical distribution, so no chart component is rendered. "
            "State clearly: 'A [user's requested chart] was not generated because this result is a single summary figure "
            "rather than a grouped or categorical dataset that can be plotted.'\n"
            "  • If the user did NOT mention any chart or graph in their question: "
            "Do NOT mention charts, graphs, or visual formats at all. Keep the response 100% focused on data insights.\n\n"

            "If a single sentence of analytical context or implication genuinely adds value "
            "for a Facility Management professional, include it — otherwise keep the answer "
            "direct and concise.\n\n"

            "No markdown. No headers. No bullet points. Plain prose only."
        )

    # ── Internal-detail guardrail ───────────────────────────────────────────────

    # The Reason line inside DATA SHAPE below may contain the raw tool/queue-runner
    # message when Shape is "error" (see shape_resolver.py) — that's deliberate:
    # it's the ONLY channel carrying the real cause into this prompt, since
    # final_answer itself is never sent for TABLE/GRAPH formats. But it is internal
    # context for YOU to reason from, never text to output. It can contain phrasing
    # like "Step 'step_2' previously failed", "$step_1.groups", raw tool names, or
    # Python exception text — none of that is meaningful to a business user.

    internal_detail_guardrail = (
        "════════════════════════════════════════════\n"
        "HANDLING INTERNAL DETAILS — READ CAREFULLY\n"
        "════════════════════════════════════════════\n"
        "The Reason line below may contain internal execution details: step numbers, "
        "'$step_N' references, tool names, or raw error/exception text. These are for "
        "YOUR understanding only. Never repeat them verbatim — no step numbers, no "
        "'$step' syntax, no tool names, no stack traces, no raw error objects. "
        "If Shape is 'error' or 'insufficient_data', translate the underlying cause into "
        "plain, confident language a Facility Management user would understand — never "
        "say \"the operation/step/tool failed\" or reference how the system is built internally.\n\n"

        "Distinguish these four situations precisely — they are not interchangeable:\n"
        "  1. A genuinely computed result of zero or an empty set (e.g. \"0 complaints are "
        "currently open\", \"no assets matched this filter\") — state it as a real, confident "
        "finding. This is a valid answer, not a failure.\n"
        "  If Shape is 'empty_retrieval', the source lookup returned no rows for the filters "
        "shown in Search context. State what data area was searched and summarize the actual "
        "criteria that were applied, using user-friendly field labels and values. Explicitly say "
        "that this lookup returned no matching records; do NOT present this as proof that the "
        "requested entity does not exist. Then ask one focused clarification or suggest an "
        "alternate matching strategy that follows from the query (for example, partial text or "
        "another identifier only when relevant). Never invent candidate values or claim a filter "
        "was tried when it is absent from Search context. Keep the answer concise and specific.\n"
        "  2. Shape is 'insufficient_data' — the query ran correctly and reached the right "
        "data, but that data itself didn't have enough usable values to complete one specific "
        "computation in the plan. The Reason names what was being computed and why the data "
        "fell short — use it to identify which planned step that is, and state once, in plain "
        "language grounded in that reason, that it could not be completed because the available "
        "data isn't sufficient for it. This is a fact about the data, not a system error, so "
        "don't say anything failed or apologize for a malfunction. Then look at the rest of the "
        "plan: any later step whose own inputs are drawn from that step's output could not "
        "produce its requested result either, for that same underlying reason — say plainly, in "
        "terms of what the user actually asked for, which further results these were, without "
        "restating the reason itself again for each one. If nothing later in the plan depended "
        "on it, the one statement is enough.\n"
        "  3. Shape is 'error' — something else prevented reaching a result (a planning or "
        "execution issue). Clearly say the answer could not be determined right now, without "
        "implying the value is zero and without any internal jargon.\n"
        "  4. A normal, successfully computed non-zero result — state it directly. If the "
        "Reason mentions a data quality caveat (e.g. a field used to group or compute the "
        "answer was mostly blank in the matching records), still give the result, but add one "
        "brief, plain-language qualifier so the user knows to treat it as based on limited data — "
        "don't omit the caveat and don't overstate the result's precision."
    )

    # ── Assemble ──────────────────────────────────────────────────────────────

    prompt = (
        "You are the Insight Writer for a Facility Management analytics platform. "
        "Your role is to produce the explanation that accompanies a computed data result — "
        "clear, confident, and precisely grounded in what was actually asked and computed.\n\n"
        + writing_instruction
        + "\n\n"
        + internal_detail_guardrail
        + "\n\n════════════════════════════════════════════\n"
        "DATA SHAPE  (structure — no raw values)\n"
        "════════════════════════════════════════════\n"
        + shape_block
    )

    if dashboard_block:
        prompt += "\n\n" + dashboard_block

    prompt += (
        "\n\n════════════════════════════════════════════\n"
        f"Presentation format: {fmt}\n"
        "════════════════════════════════════════════\n"
    )

    if fmt == "WEB_SEARCH":
        prompt += (
            "Write only the final answer. "
            "Markdown headings, bullet points, numbered lists, tables, and bold text are allowed. "
            "Do not include format labels, tags, step numbers, $step references, tool names, "
            "or raw internal error text."
        )
    elif is_data_heavy and kpi_titles:
        kpi_title_list = ", ".join(f'"{t}"' for t in kpi_titles)
        prompt += (
            "Return strict JSON, no markdown fences, no text outside the JSON, in exactly this shape:\n"
            "{\n"
            '  "explanation": "<PART 1 paragraph>",\n'
            '  "kpi_descriptions": {\n'
            '    "<current kpi title>": {\n'
            '      "title": "...", "definition": "...", "calculation": "...", "interpretation": "..."\n'
            "    },\n"
            "    ...\n"
            "  }\n"
            "}\n"
            "kpi_descriptions MUST have exactly one entry per title listed under DASHBOARD "
            f"COMPONENTS with type \"kpi\", using that exact CURRENT title text as the key: {kpi_title_list}.\n"
            "No step numbers, $step references, tool names, or raw error text anywhere in the output."
        )
    elif is_data_heavy and dashboard_summary:
        prompt += (
            "Write only the final answer. "
            "Do not include format labels, tags, step numbers, $step references, tool names, "
            "or raw internal error text."
        )
    else:
        prompt += (
            "Write only the explanation. No format labels. No section headers. No tags. "
            "No step numbers, $step references, tool names, or raw error text."
        )

    return prompt
