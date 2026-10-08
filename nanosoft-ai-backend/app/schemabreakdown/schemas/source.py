"""
Pydantic schemas for the schemabreakdown.source table.
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class SourceStatus(str, Enum):
    """Matches the CHECK constraint on schemabreakdown.source.status."""
    DISCOVERED = "discovered"
    STRUCTURE_CONFIRMED = "structure_confirmed"
    UNDERSTOOD = "understood"
    SEMANTIC_CONFIRMED = "semantic_confirmed"


class SourceType(str, Enum):
    """Matches the CHECK constraint on schemabreakdown.source.source_type."""
    API = "api"
    CSV = "csv"
    EXCEL = "excel"


class SourceCreate(BaseModel):
    """Payload to create a new source row."""
    user_id: int
    name: str
    source_type: SourceType
    connection_config: dict[str, Any] = Field(default_factory=dict)


class ConnectAPIRequest(BaseModel):
    """Payload to connect a REST API source and run discovery."""
    user_id: int
    name: str
    url: str
    method: str = "GET"
    headers: dict[str, str] | None = None
    body: dict[str, Any] | None = None
    data_path: str | None = None


class SourceUpdate(BaseModel):
    """Payload to update a source row."""
    name: str | None = None
    status: SourceStatus | None = None
    connection_config: dict[str, Any] | None = None
    discovery_result: dict[str, Any] | None = None
    semantic_draft: dict[str, Any] | None = None


class SourceResponse(BaseModel):
    """Read-model returned to clients."""
    id: int
    user_id: int
    name: str
    source_type: SourceType
    connection_config: dict[str, Any]
    status: SourceStatus
    discovery_result: dict[str, Any]
    semantic_draft: dict[str, Any]
    created_at: datetime
    updated_at: datetime
