"""Thread-safe UI event payloads."""

from __future__ import annotations

from dataclasses import dataclass, field
from time import monotonic
from typing import Any


@dataclass(frozen=True, slots=True)
class AppEvent:
    kind: str
    download_id: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)
    emitted_at: float = field(default_factory=monotonic)
