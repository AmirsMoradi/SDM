"""Resolved remote resource metadata."""

from __future__ import annotations

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field


class RemoteMetadata(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    original_url: AnyHttpUrl
    final_url: AnyHttpUrl
    filename: str
    total_size: int | None = None
    mime_type: str | None = None
    etag: str | None = None
    last_modified: str | None = None
    supports_ranges: bool = False
    headers: dict[str, str] = Field(default_factory=dict)
