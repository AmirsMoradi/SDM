"""Remote file metadata and byte-range capability detection."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import AsyncIterator

import httpx

from app.core.exceptions import MetadataError
from app.models.metadata import RemoteMetadata
from app.network.headers import filename_from_headers, total_from_content_range
from app.utils.validation import validate_http_url

LOGGER = logging.getLogger(__name__)
# "connect" covers DNS + TCP + TLS. On congested/filtered networks that alone
# can stall for 20-30 s and then recover, so allow 30 s and retry once, but cap
# the whole check so a dead server still fails in bounded time.
PROBE_TIMEOUT = httpx.Timeout(30.0, connect=30.0)
PROBE_DEADLINE = 75.0
HEAD_GRACE = 2.0


class MetadataResolver:
    def __init__(self, client: httpx.AsyncClient, deadline: float = PROBE_DEADLINE) -> None:
        self.client = client
        self.deadline = deadline

    async def _head(self, url: str) -> httpx.Response | None:
        # HEAD is only a hint (some servers omit headers on 206 answers); many
        # endpoints reject it or drop the connection, so failures are ignored.
        try:
            response = await self.client.head(url, timeout=PROBE_TIMEOUT)
        except httpx.HTTPError:
            return None
        return response if 200 <= response.status_code < 300 else None

    @contextlib.asynccontextmanager
    async def _probe(self, url: str) -> AsyncIterator[httpx.Response]:
        """GET the first byte; retry once when the connection itself stalls."""
        yielded = False
        for attempt in range(2):
            try:
                async with self.client.stream("GET", url, headers={"Range": "bytes=0-0"}, timeout=PROBE_TIMEOUT) as probe:
                    yielded = True
                    yield probe
                    return
            except (httpx.ConnectTimeout, httpx.ConnectError) as error:
                if attempt or yielded:
                    raise
                LOGGER.info("Connecting to %s stalled (%s); retrying once", url[:120], type(error).__name__)

    async def resolve(self, raw_url: str) -> RemoteMetadata:
        url = validate_http_url(raw_url)
        started = time.monotonic()
        head_task = asyncio.create_task(self._head(url))
        try:
            async with asyncio.timeout(self.deadline):
                async with self._probe(url) as probe:
                    if probe.status_code not in {200, 206}:
                        probe.raise_for_status()
                    content_type = probe.headers.get("content-type", "").split(";", 1)[0].lower()
                    if content_type in {"text/html", "application/xhtml+xml", "application/json"} and "attachment" not in probe.headers.get("content-disposition", "").lower():
                        raise ValueError("This address returned a web page or API response, not a downloadable file. Use the site's download button and browser integration.")
                    # Run HEAD alongside the probe, but never wait long for it.
                    try:
                        response = await asyncio.wait_for(asyncio.shield(head_task), HEAD_GRACE)
                    except TimeoutError:
                        response = None
                    metadata = self._build(url, probe, response)
            LOGGER.info("Checked %s in %.1fs (size=%s, resumable=%s)", url[:120], time.monotonic() - started,
                        metadata.total_size, metadata.supports_ranges)
            return metadata
        except TimeoutError as exc:
            LOGGER.warning("Link check for %s gave up after %.0fs", url[:120], time.monotonic() - started)
            raise MetadataError(f"The server did not answer within {self.deadline:.0f} seconds.") from exc
        except (httpx.HTTPError, ValueError) as exc:
            LOGGER.warning("Link check for %s failed after %.1fs: %r", url[:120], time.monotonic() - started, exc)
            raise MetadataError(self._friendly_error(exc)) from exc
        finally:
            if not head_task.done():
                head_task.cancel()
            with contextlib.suppress(BaseException):
                await head_task

    @staticmethod
    def _build(url: str, probe: httpx.Response, head: httpx.Response | None) -> RemoteMetadata:
        supports_ranges = probe.status_code == 206 and total_from_content_range(probe.headers.get("content-range")) is not None
        selected = head or probe
        total = total_from_content_range(probe.headers.get("content-range"))
        if total is None:
            # A full 200 answer to the GET probe is authoritative; HEAD answers
            # from some servers report 0 or a wrong length.
            source = probe if probe.status_code == 200 else selected
            value = source.headers.get("content-length")
            total = int(value) if value and value.isdigit() else None
            if total == 0 and source is not probe:
                total = None
        final_url = str(probe.url)
        merged_headers = dict(selected.headers)
        if supports_ranges:
            merged_headers.update(dict(probe.headers))
        return RemoteMetadata.model_validate({
            "original_url": url, "final_url": final_url,
            "filename": filename_from_headers(
                probe.headers if "content-disposition" in probe.headers else selected.headers, final_url),
            "total_size": total,
            "mime_type": (probe.headers.get("content-type") or selected.headers.get("content-type", "")).partition(";")[0] or None,
            "etag": probe.headers.get("etag") or selected.headers.get("etag"),
            "last_modified": probe.headers.get("last-modified") or selected.headers.get("last-modified"),
            "supports_ranges": supports_ranges, "headers": merged_headers,
        })

    @staticmethod
    def _friendly_error(exc: Exception) -> str:
        if isinstance(exc, httpx.HTTPStatusError):
            code = exc.response.status_code
            return f"The server returned HTTP {code} {exc.response.reason_phrase}. The link may have expired or require authentication."
        if isinstance(exc, httpx.ConnectTimeout):
            return "Could not connect to the server (connection timed out). The site may be filtered or down."
        if isinstance(exc, httpx.TimeoutException):
            return "The server did not respond before the timeout."
        if isinstance(exc, httpx.RequestError):
            text = str(exc)
            if "CERTIFICATE_VERIFY_FAILED" in text:
                return f"The server's security certificate could not be verified: {text}"
            return f"SDM could not connect to the server ({type(exc).__name__}: {text or 'no details'})."
        return str(exc)
