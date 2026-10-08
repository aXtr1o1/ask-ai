"""
Strawberry GraphQL types for the schemabreakdown schema.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

import strawberry
from strawberry.scalars import JSON


# =============================================================================
# LEAF TYPES
# =============================================================================

@strawberry.type
class EnumType:
    id: int
    value: str
    description: Optional[str] = None


@strawberry.type
class MandatoryFieldType:
    id: int
    reason: Optional[str] = None


# =============================================================================
# FIELD METADATA
# =============================================================================

@strawberry.type
class FieldMetadataType:
    id: int
    module_id: int
    source_name: str
    source_path: Optional[str] = None
    canonical_name: str
    data_type: str
    semantic_type: Optional[str] = None
    description: Optional[str] = None
    is_nullable: bool = True

    @strawberry.field
    def enums(self) -> list[EnumType]:
        from app.schemabreakdown import repository as repo
        rows = repo.get_enums_by_field(self.id)
        return [
            EnumType(
                id=r["id"],
                value=r["value"],
                description=r.get("description"),
            )
            for r in rows
        ]

    @strawberry.field
    def mandatory(self) -> Optional[MandatoryFieldType]:
        from app.schemabreakdown import repository as repo
        row = repo.get_mandatory_by_field(self.id)
        if row is None:
            return None
        return MandatoryFieldType(
            id=row["id"],
            reason=row.get("reason"),
        )


# =============================================================================
# MODULE METADATA
# =============================================================================

@strawberry.type
class ModuleMetadataType:
    id: int
    source_id: int
    name: str
    description: Optional[str] = None

    @strawberry.field
    def fields(self) -> list[FieldMetadataType]:
        from app.schemabreakdown import repository as repo
        rows = repo.get_fields_by_module(self.id)
        return [
            FieldMetadataType(
                id=r["id"],
                module_id=r["module_id"],
                source_name=r["source_name"],
                source_path=r.get("source_path"),
                canonical_name=r["canonical_name"],
                data_type=r["data_type"],
                semantic_type=r.get("semantic_type"),
                description=r.get("description"),
                is_nullable=r.get("is_nullable", True),
            )
            for r in rows
        ]


# =============================================================================
# RELATIONSHIP
# =============================================================================

@strawberry.type
class RelationshipFieldRef:
    """Compact reference to one side of a relationship."""
    field_id: int
    source_name: str
    canonical_name: str
    module_name: str


@strawberry.type
class RelationshipType:
    id: int
    relationship_type: str
    description: Optional[str] = None
    from_field: RelationshipFieldRef
    to_field: RelationshipFieldRef


# =============================================================================
# SOURCE
# =============================================================================

@strawberry.type
class SourceType:
    id: int
    user_id: int
    name: str
    source_type: str
    status: str
    connection_config: JSON
    discovery_result: JSON
    semantic_draft: JSON
    created_at: datetime
    updated_at: datetime

    @strawberry.field
    def modules(self) -> list[ModuleMetadataType]:
        from app.schemabreakdown import repository as repo
        rows = repo.get_modules_by_source(self.id)
        return [
            ModuleMetadataType(
                id=r["id"],
                source_id=r["source_id"],
                name=r["name"],
                description=r.get("description"),
            )
            for r in rows
        ]

    @strawberry.field
    def relationships(self) -> list[RelationshipType]:
        from app.schemabreakdown import repository as repo
        rows = repo.get_relationships_by_source(self.id)
        return [
            RelationshipType(
                id=r["id"],
                relationship_type=r["relationship_type"],
                description=r.get("description"),
                from_field=RelationshipFieldRef(
                    field_id=r["from_field_id"],
                    source_name=r["from_source_name"],
                    canonical_name=r["from_canonical_name"],
                    module_name=r["from_module_name"],
                ),
                to_field=RelationshipFieldRef(
                    field_id=r["to_field_id"],
                    source_name=r["to_source_name"],
                    canonical_name=r["to_canonical_name"],
                    module_name=r["to_module_name"],
                ),
            )
            for r in rows
        ]


# =============================================================================
# DATA RECORDS
# =============================================================================

@strawberry.type
class DataRecordType:
    id: int
    source_id: int
    module_id: int
    data: JSON

    @strawberry.field
    def user_id(self) -> Optional[int]:
        """Parent source owner user_id."""
        from app.schemabreakdown import repository as repo
        source = repo.get_source(self.source_id)
        return source.get("user_id") if source else None


@strawberry.type
class DataRecordConnection:
    total_count: int
    items: list[DataRecordType]
