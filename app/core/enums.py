"""Application enumerations and download state rules."""

from __future__ import annotations

from enum import StrEnum


class DownloadStatus(StrEnum):
    QUEUED = "queued"
    CONNECTING = "connecting"
    DOWNLOADING = "downloading"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELED = "canceled"
    SCHEDULED = "scheduled"
    VERIFYING = "verifying"
    MERGING = "merging"


class SegmentStatus(StrEnum):
    PENDING = "pending"
    DOWNLOADING = "downloading"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"


ALLOWED_TRANSITIONS: dict[DownloadStatus, frozenset[DownloadStatus]] = {
    DownloadStatus.QUEUED: frozenset({DownloadStatus.CONNECTING, DownloadStatus.CANCELED, DownloadStatus.SCHEDULED}),
    DownloadStatus.SCHEDULED: frozenset({DownloadStatus.QUEUED, DownloadStatus.CONNECTING, DownloadStatus.CANCELED}),
    DownloadStatus.CONNECTING: frozenset({DownloadStatus.DOWNLOADING, DownloadStatus.PAUSED, DownloadStatus.FAILED, DownloadStatus.CANCELED}),
    DownloadStatus.DOWNLOADING: frozenset({DownloadStatus.PAUSED, DownloadStatus.VERIFYING, DownloadStatus.MERGING, DownloadStatus.FAILED, DownloadStatus.CANCELED}),
    DownloadStatus.PAUSED: frozenset({DownloadStatus.QUEUED, DownloadStatus.CONNECTING, DownloadStatus.CANCELED}),
    DownloadStatus.VERIFYING: frozenset({DownloadStatus.MERGING, DownloadStatus.COMPLETED, DownloadStatus.FAILED}),
    DownloadStatus.MERGING: frozenset({DownloadStatus.VERIFYING, DownloadStatus.COMPLETED, DownloadStatus.FAILED}),
    DownloadStatus.FAILED: frozenset({DownloadStatus.QUEUED, DownloadStatus.CONNECTING, DownloadStatus.CANCELED}),
    DownloadStatus.CANCELED: frozenset({DownloadStatus.QUEUED}),
    DownloadStatus.COMPLETED: frozenset(),
}


def validate_transition(current: DownloadStatus, new: DownloadStatus) -> None:
    """Raise ValueError when a state transition is invalid."""
    if current == new:
        return
    if new not in ALLOWED_TRANSITIONS[current]:
        raise ValueError(f"Invalid download transition: {current.value} -> {new.value}")
