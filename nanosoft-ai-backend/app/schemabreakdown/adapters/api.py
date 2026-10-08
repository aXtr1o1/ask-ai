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
import json
from typing import Any, Iterator
from urllib.parse import urlparse

import httpx

from app.schemabreakdown.adapters.base import SourceAdapter
from app.schemabreakdown.adapters.csv import infer_data_type
from app.schemabreakdown.security import ensure_public_http_url
from app.schemabreakdown.schemas.discovery import (
    DiscoveredEndpoint,
    DiscoveredField,
    DiscoveredModule,
    DiscoveredSource,
)

logger = logging.getLogger("schemabreakdown.adapters.api")
MAX_API_RESPONSE_BYTES = 50 * 1024 * 1024
MAX_API_ERROR_BYTES = 64 * 1024


def _resolve_data_path(data: Any, path: str | None) -> list[dict]:
    """
    Traverse a dot-separated path into the JSON response to find the data array.

    Examples:
        path="data.items"  →  response["data"]["items"]
        path=None           →  auto-detect common response envelopes, including
                              {"Output": {"status": ..., "data": [...]}}
    """
    if path is None:
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            # APIs often wrap their payload in one or more objects, for
            # example {"Output": {"status": {...}, "data": [...]}}. Search
            # known record keys at each envelope level, case-insensitively.
            list_keys = ("data", "results", "items", "records", "rows")
            envelope_keys = (
                "output", "response", "result", "payload", "data",
                "results", "items", "records", "rows",
            )

            def find_records(value: Any, current_path: str = "", depth: int = 0):
                if depth > 8 or not isinstance(value, dict):
                    return None

                by_lower = {str(key).lower(): key for key in value}
                for wanted in list_keys:
                    actual = by_lower.get(wanted)
                    if actual is not None and isinstance(value[actual], list):
                        return value[actual], f"{current_path}.{actual}".strip(".")

                for wanted in envelope_keys:
                    actual = by_lower.get(wanted)
                    if actual is None or not isinstance(value[actual], dict):
                        continue
                    next_path = f"{current_path}.{actual}".strip(".")
                    found = find_records(value[actual], next_path, depth + 1)
                    if found is not None:
                        return found
                return None

            found = find_records(data)
            if found is not None:
                records, detected_path = found
                logger.info(
                    "[API Adapter] Auto-detected data array at '%s'",
                    detected_path,
                )
                return records

            # A status-only API envelope is not itself a data record.
            lowered_keys = {str(key).lower() for key in data}
            if "output" in lowered_keys or (
                "status" in lowered_keys
                and lowered_keys.intersection({"code", "message"})
            ):
                return []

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

        if method not in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}:
            raise ValueError(f"Unsupported HTTP method: {method}")

        # This connector performs requests from the backend. Reject private,
        # loopback, and link-local destinations to prevent SSRF into internal
        # services or cloud metadata endpoints.
        ensure_public_http_url(url)

        # Send only headers configured by the caller. In particular, do not
        # fabricate browser Origin/Referer headers: some APIs use these when
        # applying authorization rules, and a server-side client is not a
        # browser. httpx adds the standard transport headers itself.
        request_headers = dict(headers or {})

        async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
            async with client.stream(
                method,
                url,
                headers=request_headers,
                json=body if method not in {"GET", "HEAD"} else None,
            ) as response:
                if response.status_code >= 400:
                    # Keep only a bounded error body for useful status details.
                    error_body = bytearray()
                    async for chunk in response.aiter_bytes():
                        error_body.extend(chunk[: MAX_API_ERROR_BYTES - len(error_body)])
                        if len(error_body) >= MAX_API_ERROR_BYTES:
                            break
                    error_response = httpx.Response(
                        status_code=response.status_code,
                        headers=response.headers,
                        content=bytes(error_body),
                        request=response.request,
                    )
                    logger.error(
                        "[API Adapter] Upstream returned HTTP %d",
                        response.status_code,
                    )
                    error_response.raise_for_status()

                content_length = response.headers.get("content-length")
                if content_length and int(content_length) > MAX_API_RESPONSE_BYTES:
                    raise ValueError("API response exceeds the 50 MB limit")

                response_body = bytearray()
                async for chunk in response.aiter_bytes():
                    response_body.extend(chunk)
                    if len(response_body) > MAX_API_RESPONSE_BYTES:
                        raise ValueError("API response exceeds the 50 MB limit")

                try:
                    return json.loads(response_body)
                except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                    raise ValueError("API response must contain valid JSON") from exc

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

        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                records = pool.submit(asyncio.run, self.extract_data()).result()
        else:
            records = asyncio.run(self.extract_data())

        for record in records:
            if isinstance(record, dict):
                yield module_name, record
