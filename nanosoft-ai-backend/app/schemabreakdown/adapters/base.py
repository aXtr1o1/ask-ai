"""
Base adapter interface for all source types (CSV, Excel, API).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Iterator

from app.schemabreakdown.schemas.discovery import DiscoveredSource


class SourceAdapter(ABC):
    def __init__(self, source_config: dict[str, Any]):
        self.source_config = source_config

    @abstractmethod
    async def discover(self) -> DiscoveredSource:
        """Discover structure and sample data from the source."""
        raise NotImplementedError

    @abstractmethod
    async def extract_data(self) -> list[dict[str, Any]]:
        """Extract actual source records (small sources)."""
        raise NotImplementedError

    def iter_records(self) -> Iterator[tuple[str, dict[str, Any]]]:
        """
        Yield (module_name, record_dict) pairs for streaming bulk ingestion.

        This avoids loading all rows into memory at once for large sources.
        Subclasses should override this for efficient streaming.
        Default implementation falls back to extract_data().
        """
        import asyncio

        loop = asyncio.new_event_loop()
        try:
            records = loop.run_until_complete(self.extract_data())
        finally:
            loop.close()

        # Default: yield with a generic module name
        module_name = self.source_config.get("name", "default")
        for record in records:
            yield module_name, record