"""Deterministic inclusive byte-range calculation."""

from __future__ import annotations

from pathlib import Path

from app.models.segment import Segment
from app.utils.filesystem import segment_path


def create_segments(total_size: int | None, connections: int, temp_path: Path) -> list[Segment]:
    if total_size is None or connections <= 1:
        return [Segment(0, 0, total_size - 1 if total_size is not None else None, 0, segment_path(temp_path, 0))]
    count = min(connections, total_size)
    base, remainder = divmod(total_size, count)
    segments: list[Segment] = []
    start = 0
    for index in range(count):
        size = base + (1 if index < remainder else 0)
        end = start + size - 1
        segments.append(Segment(index, start, end, start, segment_path(temp_path, index)))
        start = end + 1
    return segments
