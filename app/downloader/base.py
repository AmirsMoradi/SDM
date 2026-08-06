"""Extensible downloader backend contract."""

from __future__ import annotations

from abc import ABC, abstractmethod


class BaseDownloader(ABC):
    @abstractmethod
    async def run(self) -> None:
        """Run or resume a download to a terminal/control state."""

    @abstractmethod
    def pause(self) -> None:
        """Request a cooperative pause."""

    @abstractmethod
    def cancel(self) -> None:
        """Request cancellation."""
