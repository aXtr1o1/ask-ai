"""
REST API source adapter.

Connects to an external REST API, discovers its structure from
the response JSON, and extracts records.

Expected source_config keys:
  - url:          str   (required)  — API endpoint URL
  - method:       str   (optional)  — GET or POST (default: GET)
  - headers:      dict  (optional)  — Custom headers (e.g. Authorization)
  - body:         dict  (optional)  — Request body for POST
  - data_path:    str   (optional)  — Dot-separated path to the data array
                                      in the response JSON (e.g. "data.items")
  - module_name:  str   (optional)  — Name for the discovered module
                                      (default: derived from URL path)
"""
from __future__ import annotations

import logging
from typing import Any, Iterator
from urllib.parse import urlparse

import httpx

from app.schemabreakdown.adapters.base import SourceAdapter
from app.schemabreakdown.adapters.csv import infer_data_type
from app.schemabreakdown.schemas.discovery import (
    DiscoveredEndpoint,
    DiscoveredField,
    DiscoveredModule,
    DiscoveredSource,
)

logger = logging.getLogger("schemabreakdown.adapters.api")


def _resolve_data_path(data: Any, path: str | None) -> list[dict]:
    """
    Traverse a dot-separated path into the JSON response to find the data array.

    Examples:
        path="data.items"  →  response["data"]["items"]
        path=None           →  response (must be a list)
    """
    if path is None:
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            # Try common patterns
            for key in ("data", "results", "items", "records", "rows"):
                if key in data and isinstance(data[key], list):
                    logger.info(
                        "[API Adapter] Auto-detected data array at key '%s'",
                        key,
                    )
                    return data[key]
            # Single-record response
            return [data]
        return []

    current = data
    for segment in path.split("."):
        if isinstance(current, dict) and segment in current:
            current = current[segment]
        else:
            raise ValueError(
                f"Could not resolve data_path segment '{segment}' "
                f"in response. Available keys: "
                f"{list(current.keys()) if isinstance(current, dict) else 'N/A'}"
            )

    if isinstance(current, list):
        return current
    return [current]


def _derive_module_name(url: str, config_name: str | None) -> str:
    """Derive a readable module name from the URL or config."""
    if config_name:
        return config_name

    parsed = urlparse(url)
    path_parts = [p for p in parsed.path.strip("/").split("/") if p]

    if path_parts:
        return path_parts[-1]

    return parsed.hostname or "api_source"


class APIAdapter(SourceAdapter):
    async def _fetch(self) -> Any:
        """Execute the HTTP request and return the JSON response."""
        url = self.source_config["url"]
        method = self.source_config.get("method", "GET").upper()
        headers = self.source_config.get("headers", {})
        body = self.source_config.get("body")
        timeout = self.source_config.get("timeout", 30)

        async with httpx.AsyncClient(timeout=timeout) as client:
            if method == "POST":
                response = await client.post(
                    url,
                    headers=headers,
                    json=body,
                )
            else:
                response = await client.get(
                    url,
                    headers=headers,
                )

            response.raise_for_status()
            return response.json()

    async def discover(self) -> DiscoveredSource:
        url = self.source_config["url"]
        data_path = self.source_config.get("data_path")
        module_name = _derive_module_name(
            url, self.source_config.get("module_name")
        )

        raw_response = await self._fetch()
        records = _resolve_data_path(raw_response, data_path)

        if not records:
            raise ValueError(
                f"API returned no records. "
                f"URL: {url}, data_path: {data_path}"
            )

        sample_rows = records[:20]

        # Collect all unique field names across samples
        all_field_names: list[str] = []
        seen: set[str] = set()
        for record in sample_rows:
            if isinstance(record, dict):
                for key in record:
                    if key not in seen:
                        seen.add(key)
                        all_field_names.append(key)

        fields: list[DiscoveredField] = []

        for field_name in all_field_names:
            values = [
                record.get(field_name)
                for record in sample_rows
                if isinstance(record, dict)
                and record.get(field_name) is not None
            ]

            inferred_type = "string"
            if values:
                inferred_type = infer_data_type(values[0])

            nullable = len(values) < len(sample_rows)

            fields.append(
                DiscoveredField(
                    name=field_name,
                    data_type=inferred_type,
                    nullable=nullable,
                    sample_values=values[:10],
                )
            )

        module = DiscoveredModule(
            name=module_name,
            source_object=url,
            fields=fields,
            sample_records=sample_rows,
        )

        method = self.source_config.get("method", "GET").upper()

        return DiscoveredSource(
            source_type="api",
            source_name=module_name,
            modules=[module],
            endpoints=[
                DiscoveredEndpoint(
                    method=method,
                    path=url,
                    response_sample=sample_rows[0] if sample_rows else None,
                )
            ],
            metadata={
                "url": url,
                "method": method,
                "record_count": len(records),
                "data_path": data_path,
            },
        )

    async def extract_data(self) -> list[dict[str, Any]]:
        data_path = self.source_config.get("data_path")
        raw_response = await self._fetch()
        return _resolve_data_path(raw_response, data_path)

    def iter_records(self) -> Iterator[tuple[str, dict[str, Any]]]:
        """
        Yield (module_name, record) pairs from the API response.

        For APIs, records are typically fetched in one shot,
        so this loads all records into memory.
        """
        import asyncio

        url = self.source_config["url"]
        module_name = _derive_module_name(
            url, self.source_config.get("module_name")
        )

        loop = asyncio.new_event_loop()
        try:
            records = loop.run_until_complete(self.extract_data())
        finally:
            loop.close()

        for record in records:
            if isinstance(record, dict):
                yield module_name, record
