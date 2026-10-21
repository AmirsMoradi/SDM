from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from conftest import PAYLOAD

from app.core.config import AppSettings
from app.core.enums import DownloadStatus, SegmentStatus
from app.database.engine import Database
from app.database.repositories.downloads import DownloadRepository
from app.downloader.task import HttpDownloader
from app.models.download import Download
from app.models.events import AppEvent
from app.network.client import create_client
from app.network.metadata import MetadataResolver


async def make_item(server: str, endpoint: str, tmp_path: Path, connections: int = 8) -> tuple[Download, AppSettings, Database, DownloadRepository]:
    settings = AppSettings(default_download_dir=tmp_path, default_connections=connections, retry_base_delay=0.1)
    async with create_client(settings) as client:
        metadata = await MetadataResolver(client).resolve(f"{server}/{endpoint}")
    database = Database(tmp_path / f"{endpoint}.db")
    database.initialize()
    repository = DownloadRepository(database)
    item = Download(
        id=f"test-{endpoint}", url=str(metadata.original_url), final_url=str(metadata.final_url),
        filename=f"{endpoint}.bin", destination=tmp_path / f"{endpoint}.bin",
        temp_path=tmp_path / f"{endpoint}.part", total_size=metadata.total_size,
        mime_type=metadata.mime_type, etag=metadata.etag, last_modified=metadata.last_modified,
        supports_ranges=metadata.supports_ranges, connections=connections,
    )
    repository.save(item)
    return item, settings, database, repository


@pytest.mark.asyncio
async def test_segmented_download_completes_with_correct_bytes(http_server: str, tmp_path: Path) -> None:
    item, settings, database, repository = await make_item(http_server, "file", tmp_path, 8)
    events: list[AppEvent] = []
    await HttpDownloader(item, settings, repository, events.append).run()
    assert item.status == DownloadStatus.COMPLETED
    assert item.destination.read_bytes() == PAYLOAD
    assert len(item.segments) == 8
    assert any(event.kind == "completed" for event in events)
    database.close()


@pytest.mark.asyncio
async def test_no_range_download_uses_one_connection(http_server: str, tmp_path: Path) -> None:
    item, settings, database, repository = await make_item(http_server, "no-range", tmp_path, 8)
    await HttpDownloader(item, settings, repository, lambda _event: None).run()
    assert item.status == DownloadStatus.COMPLETED
    assert len(item.segments) == 1
    assert item.destination.read_bytes() == PAYLOAD
    database.close()


@pytest.mark.asyncio
async def test_pause_resume_and_restart_recovery(http_server: str, tmp_path: Path) -> None:
    item, settings, database, repository = await make_item(http_server, "slow", tmp_path, 4)
    worker = HttpDownloader(item, settings, repository, lambda _event: None)
    running = asyncio.create_task(worker.run())
    for _ in range(100):
        if item.downloaded_size > 0:
            break
        await asyncio.sleep(0.01)
    worker.pause()
    await running
    assert item.status == DownloadStatus.PAUSED
    assert 0 < item.downloaded_size < len(PAYLOAD)
    restored = repository.get(item.id)
    assert restored is not None and restored.status == DownloadStatus.PAUSED
    await HttpDownloader(restored, settings, repository, lambda _event: None).run()
    assert restored.status == DownloadStatus.COMPLETED
    assert restored.destination.read_bytes() == PAYLOAD
    database.close()


@pytest.mark.asyncio
async def test_failed_download_resumes_from_saved_segments(http_server: str, tmp_path: Path) -> None:
    item, settings, database, repository = await make_item(http_server, "slow", tmp_path, 4)
    worker = HttpDownloader(item, settings, repository, lambda _event: None)
    running = asyncio.create_task(worker.run())
    for _ in range(100):
        if item.downloaded_size > 0:
            break
        await asyncio.sleep(0.01)
    worker.pause()
    await running
    saved_bytes = item.downloaded_size
    assert saved_bytes > 0

    item.status = DownloadStatus.FAILED
    repository.save(item)
    restored = repository.get(item.id)
    assert restored is not None and restored.downloaded_size == saved_bytes
    assert sum(segment.temp_path.stat().st_size for segment in restored.segments) == saved_bytes

    await HttpDownloader(restored, settings, repository, lambda _event: None).run()
    assert restored.status == DownloadStatus.COMPLETED
    assert restored.destination.read_bytes() == PAYLOAD
    database.close()


@pytest.mark.asyncio
async def test_no_range_resume_restarts_without_duplicate_bytes(http_server: str, tmp_path: Path) -> None:
    item, settings, database, repository = await make_item(http_server, "slow-no-range", tmp_path, 8)
    worker = HttpDownloader(item, settings, repository, lambda _event: None)
    running = asyncio.create_task(worker.run())
    for _ in range(100):
        if item.downloaded_size > 0:
            break
        await asyncio.sleep(0.01)
    worker.pause()
    await running
    assert item.status == DownloadStatus.PAUSED
    await HttpDownloader(item, settings, repository, lambda _event: None).run()
    assert item.status == DownloadStatus.COMPLETED
    assert item.destination.read_bytes() == PAYLOAD
    database.close()


@pytest.mark.asyncio
async def test_transient_server_failures_are_retried(http_server: str, tmp_path: Path) -> None:
    item, settings, database, repository = await make_item(http_server, "retry", tmp_path, 1)
    events: list[AppEvent] = []
    await HttpDownloader(item, settings, repository, events.append).run()
    assert item.status == DownloadStatus.COMPLETED
    assert item.destination.read_bytes() == PAYLOAD
    assert sum(event.kind == "retry" for event in events) == 2
    database.close()


@pytest.mark.asyncio
async def test_unknown_length_streams_to_completion(http_server: str, tmp_path: Path) -> None:
    item, settings, database, repository = await make_item(http_server, "unknown", tmp_path, 8)
    await HttpDownloader(item, settings, repository, lambda _event: None).run()
    assert item.status == DownloadStatus.COMPLETED
    assert item.total_size is None
    assert item.destination.stat().st_size == 10_000
    database.close()


@pytest.mark.asyncio
async def test_segments_marked_complete_but_missing_on_disk_are_downloaded_again(http_server: str, tmp_path: Path) -> None:
    item, settings, database, repository = await make_item(http_server, "slow", tmp_path, 4)
    worker = HttpDownloader(item, settings, repository, lambda _event: None)
    running = asyncio.create_task(worker.run())
    for _ in range(200):
        if item.downloaded_size > 0:
            break
        await asyncio.sleep(0.01)
    worker.pause()
    await running
    # Simulate a cleaned temp folder after the database recorded progress.
    for segment in item.segments:
        segment.status = SegmentStatus.COMPLETED
        segment.temp_path.unlink(missing_ok=True)
    repository.save(item)
    restored = repository.get(item.id)
    assert restored is not None
    await HttpDownloader(restored, settings, repository, lambda _event: None).run()
    assert restored.status == DownloadStatus.COMPLETED, restored.error_message
    assert restored.destination.read_bytes() == PAYLOAD
    database.close()


def test_empty_file_finalizes_without_segment_file(tmp_path: Path) -> None:
    from app.downloader.merge import finalize_segments
    from app.downloader.range_support import create_segments

    segments = create_segments(0, 1, tmp_path / "empty.part")
    finalize_segments(segments, tmp_path / "empty.bin", 0)
    assert (tmp_path / "empty.bin").read_bytes() == b""
