"""Smoothed speed and ETA sampling."""

from __future__ import annotations

from collections import deque
from time import monotonic


class ProgressTracker:
    def __init__(self, initial_bytes: int = 0) -> None:
        self.started = monotonic()
        self.initial = initial_bytes
        self.samples: deque[tuple[float, int]] = deque(maxlen=30)
        self.samples.append((self.started, initial_bytes))

    def sample(self, downloaded: int, total: int | None) -> dict[str, float | int | None]:
        now = monotonic()
        self.samples.append((now, downloaded))
        while len(self.samples) > 2 and now - self.samples[0][0] > 5:
            self.samples.popleft()
        first_time, first_bytes = self.samples[0]
        current_speed = (downloaded - first_bytes) / max(0.001, now - first_time)
        average_speed = (downloaded - self.initial) / max(0.001, now - self.started)
        remaining = max(0, total - downloaded) if total is not None else None
        eta = remaining / current_speed if remaining is not None and current_speed > 0 else None
        return {"downloaded": downloaded, "total": total, "speed": current_speed, "average_speed": average_speed, "eta": eta}
