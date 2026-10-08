"""
CSV source adapter.

Discovers columns, types, and sample data from a CSV file.
Supports streaming row iteration for bulk ingestion.
"""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Iterator

from app.schemabreakdown.adapters.base import SourceAdapter
from app.schemabreakdown.schemas.discovery import (
    DiscoveredField,
    DiscoveredModule,
    DiscoveredSource,
)


def infer_data_type(value: Any) -> str:
    """Infer the data type from a sample value."""
    if value is None or value == "":
        return "string"

    value = str(value).strip()

    try:
        int(value)
        return "integer"
    except ValueError:
        pass

    try:
        float(value)
        return "float"
    except ValueError:
        pass

    lowered = value.lower()

    if lowered in {"true", "false"}:
        return "boolean"

    return "string"


class CSVAdapter(SourceAdapter):
    async def discover(self) -> DiscoveredSource:
        path = Path(self.source_config["path"])

        if not path.exists():
            raise FileNotFoundError(f"CSV file not found: {path}")

        with path.open("r", encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)

            if not reader.fieldnames:
                raise ValueError("CSV file has no header row")

            rows = list(reader)

        sample_rows = rows[:20]

        fields: list[DiscoveredField] = []

        for field_name in reader.fieldnames:
            all_values = [
                row.get(field_name)
                for row in rows
                if row.get(field_name) not in (None, "")
            ]
            unique_values = list(dict.fromkeys(all_values))

            inferred_type = "string"

            if unique_values:
                inferred_type = infer_data_type(unique_values[0])

            nullable = len(all_values) < len(rows)

            if len(unique_values) <= 30:
                final_samples = unique_values
            else:
                sample_values = [
                    row.get(field_name)
                    for row in sample_rows
                    if row.get(field_name) not in (None, "")
                ]
                final_samples = sample_values[:10]

            fields.append(
                DiscoveredField(
                    name=field_name,
                    data_type=inferred_type,
                    nullable=nullable,
                    sample_values=final_samples,
                )
            )

        module_name = path.stem

        module = DiscoveredModule(
            name=module_name,
            source_object=path.name,
            fields=fields,
            sample_records=sample_rows,
        )

        return DiscoveredSource(
            source_type="csv",
            source_name=path.name,
            modules=[module],
            metadata={
                "row_count": len(rows),
                "file_path": str(path),
            },
        )

    async def extract_data(self) -> list[dict[str, Any]]:
        path = Path(self.source_config["path"])

        with path.open("r", encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            return list(reader)

    def iter_records(self) -> Iterator[tuple[str, dict[str, Any]]]:
        """Stream rows one at a time for memory-efficient bulk ingestion."""
        path = Path(self.source_config["path"])
        module_name = path.stem

        with path.open("r", encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            for row in reader:
                yield module_name, dict(row)