from __future__ import annotations

from pathlib import Path
from typing import Any

from app.schemabreakdown.adapters.api import APIAdapter
from app.schemabreakdown.adapters.base import SourceAdapter
from app.schemabreakdown.adapters.csv import CSVAdapter
from app.schemabreakdown.adapters.excel import ExcelAdapter


def get_source_adapter(
    source_type: str,
    source_config: dict[str, Any],
) -> SourceAdapter:

    normalized = source_type.lower().strip()

    if normalized == "api":
        return APIAdapter(source_config)

    if normalized == "csv":
        return CSVAdapter(source_config)

    if normalized in {"excel", "xlsx", "xls"}:
        return ExcelAdapter(source_config)

    raise ValueError(f"Unsupported source type: {source_type}")


def detect_file_type(filename: str) -> str:
    extension = Path(filename).suffix.lower()

    if extension == ".csv":
        return "csv"

    if extension in {".xlsx", ".xlsm", ".xltx", ".xltm"}:
        return "excel"

    raise ValueError(
        f"Unsupported file extension: {extension}"
    )