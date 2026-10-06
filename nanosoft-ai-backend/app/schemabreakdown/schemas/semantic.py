"""
Pydantic schemas for the semantic analysis output.

These models match the DB tables:
  - schemabreakdown.module_metadata
  - schemabreakdown.field_metadata
  - schemabreakdown.enums
  - schemabreakdown.mandatory_fields
  - schemabreakdown.relationships
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ModuleMetadata(BaseModel):
    module_name: str
    description: str | None = None


class FieldMetadata(BaseModel):
    module_name: str | None = None
    source_name: str
    source_path: str | None = None
    canonical_name: str = ""
    data_type: str = "string"
    semantic_type: str | None = None
    description: str | None = None
    is_nullable: bool = True


class EnumValue(BaseModel):
    module_name: str | None = None
    field_name: str          # References source_name of a FieldMetadata
    value: Any = None
    description: str | None = None


class MandatoryField(BaseModel):
    module_name: str | None = None
    field_name: str          # References source_name of a FieldMetadata
    reason: str | None = None


class Relationship(BaseModel):
    from_module: str
    from_field: str
    to_module: str
    to_field: str
    relationship_type: str = "many_to_one"
    description: str | None = None


class SemanticAnalysis(BaseModel):
    """
    Complete semantic analysis output from the Schema Breakdown Agent.

    This is what the LLM returns and what gets persisted into the DB tables.
    """
    modules: list[ModuleMetadata] = Field(default_factory=list)
    fields: list[FieldMetadata] = Field(default_factory=list)
    enums: list[EnumValue] = Field(default_factory=list)
    mandatory_fields: list[MandatoryField] = Field(default_factory=list)
    relationships: list[Relationship] = Field(default_factory=list)