"""
Service layer for the Schema Breakdown pipeline.

Orchestrates: discovery → semantic analysis → persistence → data ingestion.
This is a standalone system — no Ask AI dependencies.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from app.schemabreakdown.agent import SchemaBreakdownAgent
from app.schemabreakdown.discovery import get_source_adapter
from app.schemabreakdown import repository as repo
from app.schemabreakdown.schemas.semantic import SemanticAnalysis

logger = logging.getLogger("schemabreakdown.service")


class SchemaBreakdownService:
    def __init__(
        self,
        agent: SchemaBreakdownAgent | None = None,
    ):
        self.agent = agent or SchemaBreakdownAgent()

    # =========================================================================
    # 1. CREATE SOURCE
    # =========================================================================

    def create_source(
        self,
        user_id: int,
        name: str,
        source_type: str,
        connection_config: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Register a new source in the database.

        Returns the created source row.
        """
        source = repo.create_source(
            user_id=user_id,
            name=name,
            source_type=source_type,
            connection_config=connection_config,
        )

        logger.info(
            "[Service] Created source id=%d name='%s' type=%s for user=%d",
            source["id"], source["name"], source["source_type"], user_id,
        )

        return source

    # =========================================================================
    # 2. DISCOVER
    # =========================================================================

    async def discover_source(
        self,
        source_id: int,
    ) -> dict[str, Any]:
        """
        Run adapter discovery on a source and store the result.

        Returns the discovered structure.
        """
        source = repo.get_source(source_id)
        if source is None:
            raise ValueError(f"Source {source_id} not found")

        adapter = get_source_adapter(
            source["source_type"],
            source["connection_config"],
        )

        discovered = await adapter.discover()
        discovered_dict = discovered.model_dump(mode="json")

        # Persist discovery result on the source row
        repo.update_source_discovery(source_id, discovered_dict)
        repo.update_source_status(source_id, "structure_confirmed")

        logger.info(
            "[Service] Discovery complete for source %d — %d modules",
            source_id, len(discovered.modules),
        )

        return discovered_dict

    # =========================================================================
    # 3. SEMANTIC ANALYSIS
    # =========================================================================

    def analyze_source(
        self,
        source_id: int,
        discovery_overrides: dict[str, Any] | None = None,
        thought_callback=None,
    ) -> dict[str, Any]:
        """
        Run the AI agent to semantically understand the discovered structure.

        Stores the semantic draft on the source row (status → 'understood').
        Returns the analysis result.
        """
        source = repo.get_source(source_id)
        if source is None:
            raise ValueError(f"Source {source_id} not found")

        discovery_result = source.get("discovery_result", {})
        if discovery_overrides:
            if isinstance(discovery_overrides, dict):
                if "modules" in discovery_overrides:
                    discovery_result = discovery_overrides
                elif "discovery" in discovery_overrides:
                    discovery_result = discovery_overrides["discovery"]
            repo.update_source_discovery(source_id, discovery_result)
            logger.info("[Service] Updated source %d discovery from Human Confirmation 1", source_id)

        if not discovery_result:
            raise ValueError(
                f"Source {source_id} has no discovery result. "
                "Run discover_source first."
            )

        # Re-hydrate the DiscoveredSource from stored JSON
        from app.schemabreakdown.schemas.discovery import DiscoveredSource
        discovered = DiscoveredSource.model_validate(discovery_result)

        # Run the agent
        result = self.agent.analyze(discovered, thought_callback)
        analysis: SemanticAnalysis = result["analysis"]

        # Store semantic draft
        semantic_dict = analysis.model_dump(mode="json")
        repo.update_source_semantic_draft(source_id, semantic_dict)

        logger.info(
            "[Service] Semantic analysis complete for source %d — "
            "modules=%d fields=%d enums=%d mandatory=%d relationships=%d",
            source_id,
            len(analysis.modules),
            len(analysis.fields),
            len(analysis.enums),
            len(analysis.mandatory_fields),
            len(analysis.relationships),
        )

        return {
            "source": repo.get_source(source_id),
            "analysis": semantic_dict,
            "thought": result.get("thought", ""),
            "latency": result.get("latency", {}),
            "token_usage": result.get("token_usage", {}),
        }

    # =========================================================================
    # 4. CONFIRM & PERSIST METADATA
    # =========================================================================

    def confirm_and_persist(
        self,
        source_id: int,
        user_overrides: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Confirm the semantic analysis and persist all metadata tables.

        Optionally accepts user_overrides to merge corrections before persisting.
        Updates status to 'semantic_confirmed'.

        Returns summary counts.
        """
        source = repo.get_source(source_id)
        if source is None:
            raise ValueError(f"Source {source_id} not found")

        semantic_draft = source.get("semantic_draft") or {}
        if not semantic_draft and user_overrides:
            semantic_draft = user_overrides
        elif not semantic_draft:
            raise ValueError(
                f"Source {source_id} has no semantic draft. "
                "Run analyze_source first."
            )

        # Apply user overrides if provided
        if user_overrides:
            semantic_draft = _apply_overrides(semantic_draft, user_overrides)
            repo.update_source_semantic_draft(source_id, semantic_draft)

        # Persist into all metadata tables
        counts = repo.persist_semantic_metadata(source_id, semantic_draft)

        logger.info(
            "[Service] Persisted metadata for source %d — %s",
            source_id, counts,
        )

        return counts

    # =========================================================================
    # 5. INGEST DATA RECORDS
    # =========================================================================

    def ingest_data_records(
        self,
        source_id: int,
    ) -> dict[str, Any]:
        """
        Bulk ingest all source records into schemabreakdown.data_records.

        Each actual source record becomes one data_records row with JSONB data.
        Even if a module has 10k, 100k, or more records — they all go in.

        Returns ingestion summary.
        """
        source = repo.get_source(source_id)
        if source is None:
            raise ValueError(f"Source {source_id} not found")

        if source["status"] != "semantic_confirmed":
            raise ValueError(
                f"Source {source_id} must be in 'semantic_confirmed' status "
                f"before data ingestion. Current: {source['status']}"
            )

        # Get module_name -> module_id mapping from persisted metadata
        module_id_map = repo.get_module_id_map(source_id)
        if not module_id_map:
            raise ValueError(
                f"No modules found for source {source_id}. "
                "Run confirm_and_persist first."
            )

        # Get the adapter for streaming records
        adapter = get_source_adapter(
            source["source_type"],
            source["connection_config"],
        )

        # Clear existing data records for this source
        repo.clear_data_records(source_id)

        # Stream records and batch insert by module
        module_buffers: dict[int, list[dict[str, Any]]] = {}
        module_counts: dict[str, int] = {}
        total_inserted = 0
        batch_size = 2000

        for module_name, record in adapter.iter_records():
            module_id = module_id_map.get(module_name)
            if module_id is None:
                logger.warning(
                    "[Service] Skipping record — module '%s' not in metadata",
                    module_name,
                )
                continue

            if module_id not in module_buffers:
                module_buffers[module_id] = []

            module_buffers[module_id].append(record)
            module_counts[module_name] = module_counts.get(module_name, 0) + 1

            # Flush when batch is full
            if len(module_buffers[module_id]) >= batch_size:
                inserted = repo.bulk_insert_data_records(
                    source_id, module_id, module_buffers[module_id],
                )
                total_inserted += inserted
                module_buffers[module_id] = []

        # Flush remaining records
        for module_id, buffer in module_buffers.items():
            if buffer:
                inserted = repo.bulk_insert_data_records(
                    source_id, module_id, buffer,
                )
                total_inserted += inserted

        logger.info(
            "[Service] Data ingestion complete for source %d — "
            "total=%d records | modules=%s",
            source_id, total_inserted, module_counts,
        )

        return {
            "total_records": total_inserted,
            "modules": module_counts,
        }

    # =========================================================================
    # 6. FULL PIPELINE (all-in-one helper)
    # =========================================================================

    async def process_pipeline(
        self,
        user_id: int,
        name: str,
        source_type: str,
        connection_config: dict[str, Any],
        auto_confirm: bool = False,
        thought_callback=None,
    ) -> dict[str, Any]:
        """
        Run the complete pipeline: create → discover → analyze.

        If auto_confirm=True, also persist metadata and ingest data records.
        """
        # Step 1: Create source
        source = self.create_source(
            user_id=user_id,
            name=name,
            source_type=source_type,
            connection_config=connection_config,
        )
        source_id = source["id"]

        # Step 2: Discover
        discovered = await self.discover_source(source_id)

        # Step 3: Analyze
        analysis = self.analyze_source(source_id, thought_callback)

        result = {
            "source": repo.get_source(source_id),
            "discovery": discovered,
            "analysis": analysis,
        }

        if auto_confirm:
            # Step 4: Confirm & persist
            counts = self.confirm_and_persist(source_id)
            result["metadata_counts"] = counts

            # Step 5: Ingest data
            ingestion = self.ingest_data_records(source_id)
            result["ingestion"] = ingestion

        return result


# =============================================================================
# HELPERS
# =============================================================================

def _apply_overrides(
    draft: dict[str, Any],
    overrides: dict[str, Any],
) -> dict[str, Any]:
    """
    Merge user corrections into the semantic draft.

    Supports both top-level key replacement and nested {'overrides': {...}} wrappers.
    """
    merged = dict(draft)

    if "overrides" in overrides and isinstance(overrides["overrides"], dict):
        overrides = overrides["overrides"]

    for key in ("modules", "fields", "enums", "mandatory_fields", "relationships"):
        if key in overrides:
            merged[key] = overrides[key]

    return merged