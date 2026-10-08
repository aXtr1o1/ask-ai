"""
Excel source adapter.

Discovers sheets (each sheet = one module), columns, types, and sample data.
Supports streaming row iteration for bulk ingestion.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Iterator

from openpyxl import load_workbook

from app.schemabreakdown.adapters.base import SourceAdapter
from app.schemabreakdown.adapters.csv import infer_data_type
from app.schemabreakdown.schemas.discovery import (
    DiscoveredField,
    DiscoveredModule,
    DiscoveredSource,
)


class ExcelAdapter(SourceAdapter):
    async def discover(self) -> DiscoveredSource:
        path = Path(self.source_config["path"])

        if not path.exists():
            raise FileNotFoundError(f"Excel file not found: {path}")

        workbook = load_workbook(
            filename=path,
            read_only=True,
            data_only=True,
        )

        modules: list[DiscoveredModule] = []

        for sheet in workbook.worksheets:
            rows = sheet.iter_rows(values_only=True)

            try:
                headers = next(rows)
            except StopIteration:
                continue

            headers = [
                str(header).strip() if header is not None else f"column_{i}"
                for i, header in enumerate(headers)
            ]

            records: list[dict[str, Any]] = []

            for row in rows:
                record = {
                    headers[index]: value
                    for index, value in enumerate(row)
                    if index < len(headers)
                }

                if any(value is not None for value in record.values()):
                    records.append(record)

            sample_rows = records[:20]

            fields: list[DiscoveredField] = []

            for field_name in headers:
                all_values = [
                    record.get(field_name)
                    for record in records
                    if record.get(field_name) is not None
                ]
                unique_values = list(dict.fromkeys(all_values))

                inferred_type = "string"

                if unique_values:
                    inferred_type = infer_data_type(unique_values[0])

                nullable = len(all_values) < len(records)

                if len(unique_values) <= 30:
                    final_samples = unique_values
                else:
                    sample_values = [
                        record.get(field_name)
                        for record in sample_rows
                        if record.get(field_name) is not None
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

            modules.append(
                DiscoveredModule(
                    name=sheet.title,
                    source_object=sheet.title,
                    fields=fields,
                    sample_records=sample_rows,
                )
            )

        workbook.close()

        return DiscoveredSource(
            source_type="excel",
            source_name=path.name,
            modules=modules,
            metadata={
                "file_path": str(path),
                "sheet_count": len(modules),
            },
        )

    async def extract_data(self) -> list[dict[str, Any]]:
        path = Path(self.source_config["path"])

        workbook = load_workbook(
            filename=path,
            read_only=True,
            data_only=True,
        )

        all_records: list[dict[str, Any]] = []

        for sheet in workbook.worksheets:
            rows = sheet.iter_rows(values_only=True)

            try:
                headers = next(rows)
            except StopIteration:
                continue

            headers = [
                str(header).strip() if header is not None else f"column_{i}"
                for i, header in enumerate(headers)
            ]

            for row in rows:
                record = {
                    headers[index]: value
                    for index, value in enumerate(row)
                    if index < len(headers)
                }

                if any(value is not None for value in record.values()):
                    record["_sheet"] = sheet.title
                    all_records.append(record)

        workbook.close()

        return all_records

    def iter_records(self) -> Iterator[tuple[str, dict[str, Any]]]:
        """
        Stream rows one at a time for memory-efficient bulk ingestion.

        Each row is yielded as (sheet_title, record_dict).
        """
        path = Path(self.source_config["path"])

        workbook = load_workbook(
            filename=path,
            read_only=True,
            data_only=True,
        )

        try:
            for sheet in workbook.worksheets:
                rows = sheet.iter_rows(values_only=True)

                try:
                    headers = next(rows)
                except StopIteration:
                    continue

                headers = [
                    str(header).strip() if header is not None else f"column_{i}"
                    for i, header in enumerate(headers)
                ]

                for row in rows:
                    record = {
                        headers[index]: value
                        for index, value in enumerate(row)
                        if index < len(headers)
                    }

                    if any(value is not None for value in record.values()):
                        yield sheet.title, record
        finally:
            workbook.close()