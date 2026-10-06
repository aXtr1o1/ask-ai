"""
Pydantic schemas for Schema Breakdown.
"""

from app.schemabreakdown.schemas.discovery import (
    DiscoveredEndpoint,
    DiscoveredField,
    DiscoveredModule,
    DiscoveredSource,
)

from app.schemabreakdown.schemas.semantic import (
    EnumValue,
    FieldMetadata,
    MandatoryField,
    ModuleMetadata,
    Relationship,
    SemanticAnalysis,
)

from app.schemabreakdown.schemas.source import (
    SourceCreate,
    SourceResponse,
    SourceStatus,
    SourceType,
    SourceUpdate,
)

__all__ = [
    # Discovery
    "DiscoveredEndpoint",
    "DiscoveredField",
    "DiscoveredModule",
    "DiscoveredSource",
    # Semantic
    "EnumValue",
    "FieldMetadata",
    "MandatoryField",
    "ModuleMetadata",
    "Relationship",
    "SemanticAnalysis",
    # Source
    "SourceCreate",
    "SourceResponse",
    "SourceStatus",
    "SourceType",
    "SourceUpdate",
]