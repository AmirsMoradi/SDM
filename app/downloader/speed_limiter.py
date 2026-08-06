"""Cooperative average-rate bandwidth limiter."""

from __future__ import annotations

import asyncio
from time import monotonic


class SpeedLimiter:
    def __init__(self, bytes_per_second: int = 0) -> None:
        self.limit = bytes_per_second
        self._lock = asyncio.Lock()
        self._window_started = monotonic()
        self._transferred = 0

    async def consume(self, amount: int) -> None:
        if self.limit <= 0:
            return
        async with self._lock:
            self._transferred += amount
            expected = self._transferred / self.limit
            elapsed = monotonic() - self._window_started
            if expected > elapsed:
                await asyncio.sleep(expected - elapsed)
            if monotonic() - self._window_started > 2.0:
                self._window_started = monotonic()
                self._transferred = 0
