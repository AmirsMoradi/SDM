"""Typed domain models."""

from app.models.download import Download
from app.models.metadata import RemoteMetadata
from app.models.segment import Segment

__all__ = ["Download", "RemoteMetadata", "Segment"]
