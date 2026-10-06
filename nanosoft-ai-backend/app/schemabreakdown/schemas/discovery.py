from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class DiscoveredField(BaseModel):
    name: str
    data_type: str
    nullable: bool = True
    sample_values: list[Any] = Field(default_factory=list)


class DiscoveredModule(BaseModel):
    name: str
    source_object: str | None = None
    fields: list[DiscoveredField] = Field(default_factory=list)
    sample_records: list[dict[str, Any]] = Field(default_factory=list)


class DiscoveredEndpoint(BaseModel):
    method: str
    path: str
    response_sample: Any = None


class DiscoveredSource(BaseModel):
    source_type: str
    source_name: str
    modules: list[DiscoveredModule] = Field(default_factory=list)
    endpoints: list[DiscoveredEndpoint] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)