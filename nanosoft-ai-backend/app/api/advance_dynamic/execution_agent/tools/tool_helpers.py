"""
Execution Agent — Internal Helpers

  _is_unresolved_ref        — guard against unresolved $step_N strings in tool args
  _strip_markdown           — clean markdown code fences from LLM JSON responses
  _err                      — shorthand for a consistent error return dict
  _insufficient             — shorthand for a "not enough usable data" return dict — distinct
                               from _err so shape_resolver can tell "the data itself was
                               insufficient" apart from "a real bug / bad argument"
  load_records_as_dataframe — load one module's preprocessed records into a DataFrame
  resolve_column            — case-insensitive column name lookup in a DataFrame
  get_numeric_column        — get a column as a clean numeric Series
  _apply_conditions         — apply a list of {field, value} filters to a DataFrame
  _safe_apply               — apply filters, catching ValueError and returning _err dict
  _clean_records            — convert NaN/NaT/inf values to None in a list of record dicts (keys kept)
  _nan_to_none              — convert NaN/NaT scalar to None for JSON serialization
  _sparsity_note            — build a data-quality caveat when a field is too sparse/blank
                               to trust (a key identifier field, or an aggregated metric)
"""
import math
import re
from datetime import datetime
import pandas as pd
from typing import Any


# =============================================================================
# _is_unresolved_ref
# =============================================================================

def _is_unresolved_ref(val) -> bool:
    """
    Returns True when val is a string that still contains an unresolved
    $step_N reference.  Used as a defensive guard in tools.
    """
    if isinstance(val, str):
        stripped = val.strip()
        if stripped.startswith("$step_") or "$step_" in stripped:
            return True
    return False


# =============================================================================
# _strip_markdown
# =============================================================================

def _strip_markdown(raw: str) -> str:
    """Strip markdown code fences (e.g. ```json ... ```) from LLM output before JSON parsing."""
    raw = raw.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-z]*\n?", "", raw, flags=re.IGNORECASE)
        raw = raw.rstrip("`").strip()
    return raw


# =============================================================================
# load_records_as_dataframe
# =============================================================================

def load_records_as_dataframe(state_or_data, module: str) -> pd.DataFrame:
    """
    Load one module's records from the preprocessed data dict into a DataFrame.

    Accepts either:
      - The raw execution context dict: {"filtered_records": {"bdm": {"p_list": [...]}}}
      - The preprocessed data dict directly: {"bdm": {"p_list": [...]}}

    The preprocessing layer outputs:
        {
            "bdm":  {"p_list": [record_dict, ...], "p_count": 120},
            "ppm":  {"p_list": [record_dict, ...], "p_count": 80},
            ...
        }

    Args:
        state_or_data: execution context dict (has "filtered_records" key) or
                       preprocessed data dict directly
        module:        the module name to load (e.g. "bdm", "ppm")

    Returns:
        pd.DataFrame — one row per record, columns = field names
    """
    # Unwrap execution context if passed
    if "filtered_records" in state_or_data:
        preprocessed_data = state_or_data["filtered_records"]
    else:
        preprocessed_data = state_or_data

    # A malformed plan can put a list/dict where a single module name string
    # belongs (e.g. a hallucinated or mis-resolved $step_N reference). dict.get()
    # requires a hashable key, so an unvalidated list here fails deep inside
    # pandas/dict internals with "unhashable type: 'list'" — meaningless to
    # whoever reads the log or the eventual user-facing message. Every tool that
    # loads a module goes through this one function, so catching it here with a
    # clear, specific message covers all of them at the source instead of each
    # tool needing its own guard.
    if not isinstance(module, str):
        raise ValueError(
            f"Module name must be a single string, got {type(module).__name__}: {module!r}."
        )

    module_data = preprocessed_data.get(module, {})
    records = module_data.get("p_list", [])

    if not records:
        return pd.DataFrame()

    df = pd.DataFrame(records)
    # Normalize missing-value encodings across every module field, not only
    # staff assignment columns. This keeps empty strings and UI/source
    # sentinels such as "(EMPTY)" consistent with SQL NULL for all tools.
    for column in df.select_dtypes(include=["object", "string"]).columns:
        text_values = df[column].astype("string").str.strip().str.casefold()
        df.loc[text_values.isin({"", "null", "none", "nan", "(empty)"}), column] = pd.NA
    return df


# =============================================================================
# resolve_column
# =============================================================================

def resolve_column(df: pd.DataFrame, column: str) -> str | None:
    """
    Case-insensitive column name lookup in a DataFrame.

    The retrieval layer trims records to filter_fields, but column names from
    the DB may have different casing than what the LLM produces.

    Returns:
        The actual column name as it exists in df.columns, or None if not found.
    """
    if column in df.columns:
        return column
    col_lower = column.lower()
    for c in df.columns:
        if c.lower() == col_lower:
            return c
    return None


# =============================================================================
# get_numeric_column
# =============================================================================

def get_numeric_column(df: pd.DataFrame, column: str) -> pd.Series:
    """
    Return the specified column as a clean numeric Series with non-numeric
    and NaN values dropped.

    Args:
        df:     DataFrame containing the column
        column: Exact column name (use resolve_column first if needed)

    Returns:
        pd.Series of float/int values — empty if no usable values exist
    """
    return pd.to_numeric(df[column], errors="coerce").dropna()


# =============================================================================
# _try_parse_date  — attempt to parse a scalar string as a date
# =============================================================================

def _try_parse_date(value: str):
    """
    Try to parse `value` as a date.  Returns a datetime.date on success,
    None on failure.  Accepts DD-MM-YYYY, YYYY-MM-DD, and common variants.
    """
    parsed = _parse_date_value(value)
    return None if pd.isna(parsed) else parsed


def _parse_date_value(value):
    """Parse one date without interpreting ISO year-month-day as day-first."""
    if value is None or pd.isna(value):
        return pd.NaT
    if isinstance(value, (datetime, pd.Timestamp)):
        return value.date()

    value = str(value).strip()
    if not value:
        return pd.NaT

    # Synced date strings use ISO order, optionally followed by a time.
    if re.match(r"^\d{4}-\d{2}-\d{2}(?:$|[ T])", value):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
        except ValueError:
            return pd.NaT

    try:
        parsed = pd.to_datetime(value, dayfirst=True, errors="coerce")
        return pd.NaT if pd.isna(parsed) else parsed.date()
    except Exception:
        return pd.NaT


def _parse_date_series(values: pd.Series) -> pd.Series:
    """Parse mixed ISO and legacy day-first date values consistently."""
    # Always return a datetime64 series (never object-of-dates, which pandas
    # sometimes infers as datetime64 anyway, e.g. when every value is NaT) so
    # comparisons against a pd.Timestamp target never raise "Invalid
    # comparison between dtype=datetime64[ns] and date".
    return pd.to_datetime(values.map(_parse_date_value), errors="coerce")


# =============================================================================
# _apply_conditions
# =============================================================================

_DATE_OPERATORS = frozenset({"gt", "lt", "gte", "lte"})


def _apply_conditions(df: pd.DataFrame, conditions: list) -> pd.DataFrame:
    """
    Apply a list of {field, value, operator} filter conditions to a DataFrame
    using AND logic.

    Each condition is a dict: {"field": "WoStatus", "value": "Open"}

    gt/lt/gte/lte compare value as a literal date (the Planner always sources
    these from the real CURRENT DATE REFERENCE block — see prompts.py). The
    one exception needing no operator at all: {"field": ..., "value": "current_year"},
    resolved against the real execution-time clock.

    Matching is otherwise case-insensitive and normalises internal whitespace
    (collapses runs of spaces to one), so "Mail  Building" (double space, as
    DB may store it) matches a filter value of "Mail Building" (single space)
    — consistent with how the stored procedure's word-boundary regex finds records.

    Args:
        df:         DataFrame to filter
        conditions: list of {"field": str, "value": str, "operator": str} dicts

    Returns:
        Filtered DataFrame — subset of rows where ALL conditions match.

    Raises:
        ValueError: if a field name is not found in df.columns.
    """
    # Field names some intelligence tools add to their OWN output records
    # (e.g. add_duration_to_date's "days_remaining"/"expected_end_date") — these
    # are never real module columns, so a filter on one here always means the
    # plan re-fetched the module instead of chaining from that step's own list.
    _KNOWN_COMPUTED_ONLY_FIELDS = {"days_remaining", "expected_end_date"}

    if df.empty and len(df.columns) == 0:
        return df

    today = datetime.now().date()

    for cond in conditions:
        if not isinstance(cond, dict):
            raise ValueError(
                f"Filter condition must be a {{'field': str, 'value': str}} object, got {cond!r}."
            )
        field = cond.get("field", "")
        value = str(cond.get("value", ""))
        operator = str(cond.get("operator") or "").strip().lower()

        actual = resolve_column(df, field)
        if actual is None:
            hint = (
                f" '{field}' is a value computed by a prior step, not a database column — "
                f"chain from that step's own output list (e.g. flag_by_threshold or "
                f"sort_and_limit with data=$step_N.records) instead of filtering here."
                if field.strip().lower() in _KNOWN_COMPUTED_ONLY_FIELDS else ""
            )
            raise ValueError(
                f"Filter field '{field}' not found. "
                f"Available columns: {sorted(df.columns.tolist())}.{hint}"
            )

        normalized_value = value.strip().upper()
        # Upstream BDM records can encode missing assignments as actual NULLs,
        # blank strings, or display sentinels such as "(EMPTY)". Normalize
        # these consistently so a null filter does not miss unassigned rows.
        missing_text = df[actual].fillna("").astype(str).str.strip().str.casefold()
        is_missing = df[actual].isna() | missing_text.isin(
            {"", "null", "none", "nan", "(empty)"}
        )
        if normalized_value == "IS NOT NULL" or operator == "is not null":
            df = df[~is_missing]
            continue
        if normalized_value == "IS NULL" or operator == "is null":
            df = df[is_missing]
            continue

        if value.strip().lower() == "current_year":
            date_col = _parse_date_series(df[actual])
            df = df[date_col.map(lambda parsed: parsed.year if not pd.isna(parsed) else None) == today.year]
            continue

        # Single-day equality ("eq", or no operator at all) against a value
        # that parses as a real date: compare by calendar date, not raw string
        # — the column's own stored format (DD-MM-YYYY, with/without a time
        # component, ...) will otherwise never literal-match a YYYY-MM-DD value.
        if operator in ("eq", ""):
            target = _try_parse_date(value)
            if target is not None:
                date_col = _parse_date_series(df[actual])
                if date_col.notna().any():
                    df = df[date_col == pd.Timestamp(target)]
                    continue

        if operator in _DATE_OPERATORS:
            # gt/lt/gte/lte are used for both date comparisons (per DATE & YEAR
            # FILTERING) and plain numeric thresholds (e.g. a computed group
            # "value" >= 5) — the value itself decides which. A real date
            # string never parses as a float, so trying numeric first never
            # misreads one; a plain number is never mistaken for a date either.
            try:
                numeric_target = float(value)
            except (TypeError, ValueError):
                numeric_target = None

            if numeric_target is not None:
                numeric_col = pd.to_numeric(df[actual], errors="coerce")
                if operator == "gt":
                    df = df[numeric_col > numeric_target]
                elif operator == "lt":
                    df = df[numeric_col < numeric_target]
                elif operator == "gte":
                    df = df[numeric_col >= numeric_target]
                else:
                    df = df[numeric_col <= numeric_target]
                continue

            date_col = _parse_date_series(df[actual])
            target = _try_parse_date(value)
            if target is None:
                raise ValueError(
                    f"Filter field '{field}': operator '{operator}' requires a parseable date or number, got {value!r}."
                )
            # Whole-day comparison (not full datetime) — a date value carries
            # no time component, so "lte 06-10-2026" must mean "on or before
            # that whole day", not "on or before midnight that day" (which
            # would exclude every record with any later time-of-day).
            target = pd.Timestamp(target)
            if operator == "gt":
                df = df[date_col > target]
            elif operator == "lt":
                df = df[date_col < target]
            elif operator == "gte":
                df = df[date_col >= target]
            else:
                df = df[date_col <= target]
            continue

        col = df[actual].fillna("").astype(str).str.strip().str.replace(r"\s+", " ", regex=True)
        norm_value = " ".join(value.split())
        if norm_value == "":
            df = df[col == ""]
        else:
            df = df[col.str.lower() == norm_value.lower()]

    return df


# =============================================================================
# _safe_apply
# =============================================================================

def _safe_apply(df: pd.DataFrame, filters: list) -> tuple:
    """Apply a filter list to a DataFrame, converting ValueError to an _err dict.

    _apply_conditions raises ValueError when a filter field is not found in the
    DataFrame. _safe_apply catches that and returns it as an error dict so every
    tool can handle filter failures with a single clean check:

        df, err = _safe_apply(df, filters)
        if err:
            return err

    Returns:
        (filtered_df, None)          — on success
        (empty_df_like_df, error_dict) — on failure

    On failure an EMPTY DataFrame (same columns as df) is returned instead of the
    original unfiltered df, so a caller that forgets to check `err` before reusing
    `df` can never silently compute over unfiltered data.
    """
    try:
        return _apply_conditions(df, filters), None
    except (ValueError, TypeError) as exc:
        return df.iloc[0:0], _err(str(exc))


# =============================================================================
# _err
# =============================================================================

def _err(msg: str) -> dict:
    """Return a consistent error dict. Used by all tools to signal failure."""
    return {"_result_type": "error", "error": msg}


# =============================================================================
# _insufficient
# =============================================================================

def _insufficient(msg: str) -> dict:
    """
    Return a consistent "insufficient data" dict — used instead of _err() when
    the tool ran correctly but the underlying data has nothing usable to compute
    from (e.g. a numeric field is entirely null/unparseable after filtering).

    This is deliberately a different _result_type from _err(): a bad argument
    or a real bug (unknown field, invalid operator) is a defect to fix, while
    "the field genuinely has no usable values" is a fact about the data. Keeping
    them distinct lets shape_resolver route this to a calm "the data available
    isn't enough to answer this" explanation instead of a generic error, and
    lets run_queue's dependency-failure chain still short-circuit downstream
    steps (both share the "error" key so _step_failed() still catches them).
    """
    return {"_result_type": "insufficient_data", "error": msg}


# =============================================================================
# _sparsity_note
# =============================================================================

def _sparsity_note(df: pd.DataFrame, column: str, label: str, threshold: float = 0.2) -> "str | None":
    """
    Return a plain-language data-quality caveat when a field is populated in
    fewer than `threshold` (default 20%) of the rows it's being read from —
    None when the field is populated well enough to trust.

    Use for two situations:
      - A key identifier field used to name/group results (e.g. AssetTagNo) is
        mostly blank — the grouping/labels are technically correct but mostly
        unidentifiable.
      - A numeric field being aggregated (e.g. YearOfManuf) has so few real
        values that the aggregate is computed from a small, unrepresentative
        sample of the rows it appears to summarize.

    Args:
        df:        DataFrame the field was read from (row count = denominator)
        column:    Actual resolved column name in df
        label:     Human-readable field name to mention in the caveat
        threshold: Minimum acceptable non-blank ratio (0.0-1.0)
    """
    if df.empty or column not in df.columns:
        return None
    total = len(df)
    non_blank = df[column].apply(
        lambda v: v is not None and not (isinstance(v, float) and math.isnan(v)) and str(v).strip() != ""
    ).sum()
    ratio = non_blank / total if total else 0.0
    if ratio >= threshold:
        return None
    pct = round(ratio * 100, 1)
    return (
        f"Only {int(non_blank)} of {total} records ({pct}%) have a usable value for "
        f"'{label}' — treat results involving this field as based on a small, "
        f"possibly unrepresentative subset of the data."
    )


# =============================================================================
# _clean_records
# =============================================================================

def _clean_records(records: list[dict]) -> list[dict]:
    """
    Convert NaN/NaT/inf scalars to None in a list of record dicts, for safe
    JSON serialization.

    Keys are always kept, even when their value is None. Dropping a None key
    (as this used to do) makes that record's dict shorter than its siblings;
    when such dicts are later reloaded into a DataFrame (e.g. by a downstream
    tool), pandas fills the "missing" column with NaN for every row that had
    it dropped, so the column silently becomes all-NaN and numeric tools then
    fail with "no usable numeric values" even though the data was legitimately
    None, not absent.

    Args:
        records: list of dicts (typically rows from df.to_dict("records"))

    Returns:
        list of dicts with NaN/NaT/inf values converted to None, same keys as input
    """
    return [{k: _nan_to_none(v) for k, v in row.items()} for row in records]


# =============================================================================
# _nan_to_none
# =============================================================================

def _nan_to_none(val: Any) -> Any:
    """
    Convert a NaN, NaT, or +/-inf scalar to None for JSON serialization.
    All other values are returned unchanged.
    """
    if val is None:
        return None
    if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
        return None
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
    return val
