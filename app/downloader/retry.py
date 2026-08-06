"""Bounded retry policy."""

from dataclasses import dataclass

import httpx


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    attempts: int = 4
    base_delay: float = 1.0
    maximum_delay: float = 15.0

    def delay(self, retry_index: int) -> float:
        return min(self.maximum_delay, self.base_delay * (2 ** retry_index))

    @staticmethod
    def is_transient(exc: Exception) -> bool:
        if isinstance(exc, (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError)):
            return True
        if isinstance(exc, httpx.HTTPStatusError):
            return exc.response.status_code in {408, 425, 429} or 500 <= exc.response.status_code < 600
        return False
