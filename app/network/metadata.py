"""HEAD/fallback metadata and byte-range capability detection."""

from __future__ import annotations

import httpx

from app.core.exceptions import MetadataError
from app.models.metadata import RemoteMetadata
from app.network.headers import filename_from_headers, total_from_content_range
from app.utils.validation import validate_http_url


class MetadataResolver:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    async def resolve(self, raw_url: str) -> RemoteMetadata:
        url = validate_http_url(raw_url)
        response: httpx.Response | None = None
        try:
            head = await self.client.head(url)
            # HEAD is only an optimization. A surprising number of otherwise
            # valid download endpoints reject it, so let the GET probe be the
            # authoritative check.
            if 200 <= head.status_code < 300:
                response = head

            range_headers = {"Range": "bytes=0-0"}
            async with self.client.stream("GET", url, headers=range_headers) as probe:
                if probe.status_code not in {200, 206}:
                    probe.raise_for_status()
                supports_ranges = probe.status_code == 206 and total_from_content_range(probe.headers.get("content-range")) is not None
                selected = response or probe
                total = total_from_content_range(probe.headers.get("content-range"))
                if total is None:
                    value = selected.headers.get("content-length")
                    total = int(value) if value and value.isdigit() else None
                final_url = str(probe.url if response is None else response.url)
                merged_headers = dict(selected.headers)
                if supports_ranges:
                    merged_headers.update(dict(probe.headers))
                return RemoteMetadata.model_validate({
                    "original_url": url, "final_url": final_url,
                    "filename": filename_from_headers(selected.headers, final_url),
                    "total_size": total, "mime_type": selected.headers.get("content-type", "").partition(";")[0] or None,
                    "etag": selected.headers.get("etag"), "last_modified": selected.headers.get("last-modified"),
                    "supports_ranges": supports_ranges, "headers": merged_headers,
                })
        except (httpx.HTTPError, ValueError) as exc:
            raise MetadataError(self._friendly_error(exc)) from exc

    @staticmethod
    def _friendly_error(exc: Exception) -> str:
        if isinstance(exc, httpx.HTTPStatusError):
            code = exc.response.status_code
            return f"The server returned HTTP {code} {exc.response.reason_phrase}. The link may have expired or require authentication."
        if isinstance(exc, httpx.TimeoutException):
            return "The server did not respond before the configured timeout."
        if isinstance(exc, httpx.RequestError):
            return "SDM could not connect to the server. Check the address and network connection."
        return str(exc)
