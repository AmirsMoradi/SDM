"""Download segment model."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.core.enums import SegmentStatus


@dataclass(slots=True)
class Segment:
    index: int
    start_byte: int
    end_byte: int | None
    current_byte: int
    temp_path: Path
    status: SegmentStatus = SegmentStatus.PENDING
    retry_count: int = 0

    @property
    def downloaded_bytes(self) -> int:
        return max(0, self.current_byte - self.start_byte)

    @property
    def expected_size(self) -> int | None:
        if self.end_byte is None:
            return None
        return self.end_byte - self.start_byte + 1
