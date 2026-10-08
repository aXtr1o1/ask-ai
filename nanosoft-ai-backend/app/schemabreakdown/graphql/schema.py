"""
Strawberry GraphQL schema — queries for the schemabreakdown system.
"""
from __future__ import annotations

from typing import Optional

import strawberry
from strawberry.scalars import JSON

from app.schemabreakdown.graphql.types import (
    DataRecordConnection,
    DataRecordType,
    ModuleMetadataType,
    RelationshipFieldRef,
    RelationshipType,
    SourceType,
)
from app.schemabreakdown.security import sanitize_source


@strawberry.type
class Query:
    """Root GraphQL query type for schemabreakdown."""

    @strawberry.field(description="Fetch all sources for a user.")
    def sources(self, user_id: int) -> list[SourceType]:
        from app.schemabreakdown import repository as repo

        rows = repo.get_sources_by_user(user_id)
        return [_source_dict_to_type(r) for r in rows]

    @strawberry.field(description="Fetch a single source by ID (full nested tree).")
    def source(self, id: int) -> Optional[SourceType]:
        from app.schemabreakdown import repository as repo

        row = repo.get_source(id)
        if row is None:
            return None
        return _source_dict_to_type(row)

    @strawberry.field(
        description=(
            "Query data records with optional JSONB filtering and pagination. "
            "filter is a JSON object of key-value pairs matched against data->>'key' = 'value'."
        )
    )
    def data_records(
        self,
        source_id: int,
        module_id: Optional[int] = None,
        limit: int = 50,
        offset: int = 0,
        filter: Optional[JSON] = None,
    ) -> DataRecordConnection:
        from app.schemabreakdown import repository as repo

        if limit < 1 or limit > 500:
            raise ValueError("limit must be between 1 and 500")
        if offset < 0:
            raise ValueError("offset must be non-negative")

        filters = dict(filter) if filter else None

        result = repo.query_data_records(
            source_id=source_id,
            module_id=module_id,
            filters=filters,
            limit=limit,
            offset=offset,
        )

        items = [
            DataRecordType(
                id=r["id"],
                source_id=r["source_id"],
                module_id=r["module_id"],
                data=r["data"],
            )
            for r in result["records"]
        ]

        return DataRecordConnection(
            total_count=result["total_count"],
            items=items,
        )


# =============================================================================
# SCHEMA
# =============================================================================

schema = strawberry.Schema(query=Query)


# =============================================================================
# HELPERS
# =============================================================================

def _source_dict_to_type(row: dict) -> SourceType:
    """Convert a repository source dict to a Strawberry SourceType."""
    row = sanitize_source(row) or row
    return SourceType(
        id=row["id"],
        user_id=row["user_id"],
        name=row["name"],
        source_type=row["source_type"],
        status=row["status"],
        connection_config=row.get("connection_config", {}),
        discovery_result=row.get("discovery_result", {}),
        semantic_draft=row.get("semantic_draft", {}),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )
