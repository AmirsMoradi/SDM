"""Input validation utilities."""

from urllib.parse import urlsplit


def validate_http_url(url: str) -> str:
    parsed = urlsplit(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Enter a valid HTTP or HTTPS URL.")
    if parsed.username or parsed.password:
        raise ValueError("Credentials embedded in URLs are not accepted.")
    return parsed.geturl()
