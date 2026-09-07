import pytest

from app.core.config import AppSettings
from app.network.client import create_client
from app.network.metadata import MetadataResolver


@pytest.mark.asyncio
async def test_metadata_detects_filename_redirect_and_range(http_server: str) -> None:
    async with create_client(AppSettings()) as client:
        metadata = await MetadataResolver(client).resolve(f"{http_server}/redirect")
    assert metadata.filename == "fixture file.bin"
    assert str(metadata.final_url).endswith("/file")
    assert metadata.supports_ranges is True
    assert metadata.total_size == 4_194_304


@pytest.mark.asyncio
async def test_metadata_unknown_length_and_no_range(http_server: str) -> None:
    async with create_client(AppSettings()) as client:
        metadata = await MetadataResolver(client).resolve(f"{http_server}/unknown")
    assert metadata.total_size is None
    assert metadata.supports_ranges is False


@pytest.mark.asyncio
async def test_metadata_no_range_fallback(http_server: str) -> None:
    async with create_client(AppSettings()) as client:
        metadata = await MetadataResolver(client).resolve(f"{http_server}/no-range")
    assert metadata.total_size == 4_194_304
    assert metadata.supports_ranges is False


@pytest.mark.asyncio
async def test_metadata_404_is_friendly(http_server: str) -> None:
    async with create_client(AppSettings()) as client:
        with pytest.raises(Exception, match="HTTP 404"):
            await MetadataResolver(client).resolve(f"{http_server}/missing")


@pytest.mark.asyncio
async def test_metadata_falls_back_when_head_is_rejected(http_server: str) -> None:
    async with create_client(AppSettings()) as client:
        metadata = await MetadataResolver(client).resolve(f"{http_server}/head-rejected")
    assert metadata.total_size is not None
    assert metadata.filename == "fixture file.bin"
