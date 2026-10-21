"""Streaming and atomic download finalization."""

from __future__ import annotations

import os
from pathlib import Path

from app.core.exceptions import IntegrityError
from app.models.segment import Segment

CHUNK_SIZE = 1024 * 1024


def finalize_segments(segments: list[Segment], destination: Path, expected_size: int | None) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = destination.with_name(f".{destination.name}.sdm-finalizing")
    with staging.open("wb") as target:
        for segment in sorted(segments, key=lambda value: value.index):
            if segment.expected_size == 0 and not segment.temp_path.exists():
                continue  # empty file: nothing was ever written for this segment
            with segment.temp_path.open("rb") as source:
                while chunk := source.read(CHUNK_SIZE):
                    target.write(chunk)
        target.flush()
        os.fsync(target.fileno())
    actual_size = staging.stat().st_size
    if expected_size is not None and actual_size != expected_size:
        staging.unlink(missing_ok=True)
        raise IntegrityError(f"Expected {expected_size} bytes, received {actual_size} bytes.")
    os.replace(staging, destination)
    for segment in segments:
        segment.temp_path.unlink(missing_ok=True)
