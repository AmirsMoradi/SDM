"""HTTP header parsing helpers."""

from __future__ import annotations

import re
from email.message import Message
from urllib.parse import unquote, urlsplit

from app.utils.filesystem import sanitize_filename

CONTENT_RANGE = re.compile(r"bytes\s+\d+-\d+/(\d+|\*)", re.IGNORECASE)


def filename_from_headers(headers: object, url: str) -> str:
    disposition = headers.get("content-disposition", "")  # type: ignore[attr-defined]
    if disposition:
        message = Message()
        message["content-disposition"] = disposition
        filename = message.get_filename()
        if filename:
            return sanitize_filename(unquote(filename))
    path_name = unquote(urlsplit(url).path.rsplit("/", 1)[-1])
    return sanitize_filename(path_name or "download")


def total_from_content_range(value: str | None) -> int | None:
    if not value:
        return None
    match = CONTENT_RANGE.fullmatch(value.strip())
    if not match or match.group(1) == "*":
        return None
    return int(match.group(1))
