"""Download aggregate and progress calculations."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from app.core.enums import DownloadStatus, validate_transition
from app.models.segment import Segment


@dataclass(slots=True)
class Download:
    id: str
    url: str
    filename: str
    destination: Path
    temp_path: Path
    status: DownloadStatus = DownloadStatus.QUEUED
    final_url: str | None = None
    mime_type: str | None = None
    total_size: int | None = None
    downloaded_size: int = 0
    etag: str | None = None
    last_modified: str | None = None
    supports_ranges: bool = False
    connections: int = 8
    category: str = "Other"
    error_message: str | None = None
    created_at: datetime = field(default_factory=datetime.now)
    started_at: datetime | None = None
    completed_at: datetime | None = None
    scheduled_at: datetime | None = None
    updated_at: datetime = field(default_factory=datetime.now)
    queue_position: int = 0
    request_headers: dict[str, str] = field(default_factory=dict)
    segments: list[Segment] = field(default_factory=list)

    def transition(self, new: DownloadStatus) -> None:
        validate_transition(self.status, new)
        self.status = new
        self.updated_at = datetime.now()

    @property
    def progress(self) -> float | None:
        if not self.total_size:
            return None
        return min(1.0, self.downloaded_size / self.total_size)
