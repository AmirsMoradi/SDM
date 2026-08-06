"""Configured asynchronous HTTP client factory."""

import httpx

from app.core.config import AppSettings


def create_client(settings: AppSettings, headers: dict[str, str] | None = None) -> httpx.AsyncClient:
    safe_headers = {"User-Agent": settings.user_agent, "Accept-Encoding": "identity"}
    safe_headers.update(headers or {})
    timeout = httpx.Timeout(settings.read_timeout, connect=settings.connect_timeout)
    return httpx.AsyncClient(headers=safe_headers, timeout=timeout, follow_redirects=True, max_redirects=10)
