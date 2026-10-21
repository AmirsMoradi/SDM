"""Resumable sequential and segmented HTTP downloader."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Mapping
from datetime import datetime
from time import monotonic

import httpx

from app.core.config import AppSettings
from app.core.enums import DownloadStatus, SegmentStatus
from app.core.exceptions import DownloadCanceled, DownloadPaused, RemoteFileChangedError
from app.database.repositories.downloads import DownloadRepository
from app.downloader.base import BaseDownloader
from app.downloader.merge import finalize_segments
from app.downloader.progress import ProgressTracker
from app.downloader.range_support import create_segments
from app.downloader.retry import RetryPolicy
from app.downloader.speed_limiter import SpeedLimiter
from app.models.download import Download
from app.models.events import AppEvent
from app.models.segment import Segment
from app.network.client import create_client
from app.network.metadata import MetadataResolver

LOGGER = logging.getLogger(__name__)
CHUNK_SIZE = 128 * 1024
EventSink = Callable[[AppEvent], None]


class HttpDownloader(BaseDownloader):
    def __init__(
        self,
        item: Download,
        settings: AppSettings,
        repository: DownloadRepository,
        event_sink: EventSink,
        global_limiter: SpeedLimiter | None = None,
        request_headers: dict[str, str] | None = None,
    ) -> None:
        self.item = item
        self.settings = settings
        self.repository = repository
        self.event_sink = event_sink
        self.global_limiter = global_limiter or SpeedLimiter(0)
        self.local_limiter = SpeedLimiter(settings.per_download_speed_limit_bps)
        self.request_headers = request_headers or {}
        self._pause_requested = False
        self._cancel_requested = False
        self._last_event = 0.0
        self._last_persist = 0.0
        self._tracker = ProgressTracker(item.downloaded_size)

    def pause(self) -> None:
        self._pause_requested = True

    def cancel(self) -> None:
        self._cancel_requested = True

    async def run(self) -> None:
        try:
            self.item.transition(DownloadStatus.CONNECTING)
            self.item.started_at = self.item.started_at or datetime.now()
            self.item.error_message = None
            await self._persist(force=True)
            self._emit("status")
            async with create_client(self.settings, self.request_headers) as client:
                metadata = await MetadataResolver(client).resolve(self.item.url)
                self._validate_resume(metadata.etag, metadata.last_modified, metadata.total_size)
                self.item.final_url = str(metadata.final_url)
                self.item.total_size = metadata.total_size
                self.item.mime_type = metadata.mime_type
                self.item.etag = metadata.etag
                self.item.last_modified = metadata.last_modified
                self.item.supports_ranges = metadata.supports_ranges
                self._prepare_segments()
                self.item.transition(DownloadStatus.DOWNLOADING)
                await self._persist(force=True)
                self._emit("status")
                segment_tasks = [
                    asyncio.create_task(
                        self._download_segment(client, segment),
                        name=f"segment-{self.item.id}-{segment.index}",
                    )
                    for segment in self.item.segments
                ]
                try:
                    await asyncio.gather(*segment_tasks)
                except BaseException:
                    # Stop sibling connections before offering Resume. Bytes
                    # already written remain in their segment files.
                    for task in segment_tasks:
                        if not task.done():
                            task.cancel()
                    await asyncio.gather(*segment_tasks, return_exceptions=True)
                    raise
            self._check_control()
            self.item.transition(DownloadStatus.MERGING)
            await self._persist(force=True)
            self._emit("status")
            await asyncio.to_thread(finalize_segments, self.item.segments, self.item.destination, self.item.total_size)
            self.item.transition(DownloadStatus.VERIFYING)
            self.item.downloaded_size = self.item.destination.stat().st_size
            self.item.transition(DownloadStatus.COMPLETED)
            self.item.completed_at = datetime.now()
            # Authentication headers are only needed while a transfer can be
            # resumed. Do not retain browser cookies after completion.
            self.item.request_headers.clear()
            await self._persist(force=True)
            self._emit("completed")
        except DownloadPaused:
            self._set_control_status(DownloadStatus.PAUSED, SegmentStatus.PAUSED)
            await self._persist(force=True)
            self._emit("status")
        except DownloadCanceled:
            self._set_control_status(DownloadStatus.CANCELED, SegmentStatus.PAUSED)
            await self._persist(force=True)
            self._emit("status")
        except Exception as exc:
            LOGGER.exception("Download %s failed", self.item.id)
            for segment in self.item.segments:
                if segment.status == SegmentStatus.DOWNLOADING:
                    segment.status = SegmentStatus.PAUSED
            if self.item.status not in {DownloadStatus.FAILED, DownloadStatus.COMPLETED}:
                try:
                    self.item.transition(DownloadStatus.FAILED)
                except ValueError:
                    self.item.status = DownloadStatus.FAILED
            self.item.error_message = str(exc)
            await self._persist(force=True)
            self._emit("failed", {"message": str(exc)})

    def _validate_resume(self, etag: str | None, modified: str | None, size: int | None) -> None:
        has_partial = any(segment.temp_path.exists() and segment.temp_path.stat().st_size for segment in self.item.segments)
        if not has_partial:
            return
        changed = (
            (self.item.etag and etag and self.item.etag != etag)
            or (self.item.last_modified and modified and self.item.last_modified != modified)
            or (self.item.total_size and size and self.item.total_size != size)
        )
        if changed:
            raise RemoteFileChangedError("The remote file changed since this download was paused. Restart is required.")

    def _prepare_segments(self) -> None:
        expected_count = self.item.connections if self.item.supports_ranges and self.item.total_size else 1
        if not self.item.segments or len(self.item.segments) != min(expected_count, self.item.total_size or 1):
            self.item.segments = create_segments(self.item.total_size, expected_count, self.item.temp_path)
        total = 0
        for segment in self.item.segments:
            on_disk = segment.temp_path.stat().st_size if segment.temp_path.exists() else 0
            if on_disk and not self.item.supports_ranges:
                segment.temp_path.unlink(missing_ok=True)
                on_disk = 0
            expected = segment.expected_size
            if expected is not None and on_disk > expected:
                raise RemoteFileChangedError("A partial segment is larger than its expected byte range.")
            segment.current_byte = segment.start_byte + on_disk
            total += on_disk
            # Trust the bytes on disk, not the stored status: temp files may
            # have been cleaned up since the segment was marked complete.
            if expected is not None and on_disk == expected:
                segment.status = SegmentStatus.COMPLETED
            elif segment.status == SegmentStatus.COMPLETED:
                segment.status = SegmentStatus.PENDING
        self.item.downloaded_size = total

    async def _download_segment(self, client: httpx.AsyncClient, segment: Segment) -> None:
        if segment.status == SegmentStatus.COMPLETED:
            return
        policy = RetryPolicy(self.settings.retry_count, self.settings.retry_base_delay)
        for retry_index in range(policy.attempts + 1):
            self._check_control()
            try:
                await self._transfer_once(client, segment)
                segment.status = SegmentStatus.COMPLETED
                await self._persist(force=True)
                return
            except (DownloadPaused, DownloadCanceled):
                raise
            except Exception as exc:
                if retry_index >= policy.attempts or not policy.is_transient(exc):
                    segment.status = SegmentStatus.FAILED
                    raise
                segment.retry_count += 1
                self._emit("retry", {"segment": segment.index, "attempt": retry_index + 1})
                await asyncio.sleep(policy.delay(retry_index))

    async def _transfer_once(self, client: httpx.AsyncClient, segment: Segment) -> None:
        headers = dict(self.request_headers)
        should_range = self.item.supports_ranges and (segment.start_byte > 0 or segment.end_byte is not None)
        if not self.item.supports_ranges and segment.current_byte > segment.start_byte:
            segment.temp_path.unlink(missing_ok=True)
            segment.current_byte = segment.start_byte
            self.item.downloaded_size = sum(value.downloaded_bytes for value in self.item.segments)
        if should_range:
            end = "" if segment.end_byte is None else str(segment.end_byte)
            headers["Range"] = f"bytes={segment.current_byte}-{end}"
            validator = self.item.etag or self.item.last_modified
            if validator:
                headers["If-Range"] = validator
        mode = "ab" if segment.current_byte > segment.start_byte else "wb"
        segment.temp_path.parent.mkdir(parents=True, exist_ok=True)
        segment.status = SegmentStatus.DOWNLOADING
        async with client.stream("GET", self.item.final_url or self.item.url, headers=headers) as response:
            if should_range and response.status_code == 200 and len(self.item.segments) == 1 and segment.start_byte == 0:
                # The server ignored Range/If-Range and sent the whole file;
                # start this single connection over instead of failing.
                mode = "wb"
                segment.current_byte = 0
                self.item.downloaded_size = 0
            elif should_range and response.status_code != 206:
                response.raise_for_status()
                raise RemoteFileChangedError(
                    "The server no longer honors the byte range needed to resume safely. "
                    "Refresh the download link or restart the download."
                )
            response.raise_for_status()
            with segment.temp_path.open(mode) as target:
                async for chunk in response.aiter_bytes(CHUNK_SIZE):
                    self._check_control()
                    await self.global_limiter.consume(len(chunk))
                    await self.local_limiter.consume(len(chunk))
                    target.write(chunk)
                    segment.current_byte += len(chunk)
                    self.item.downloaded_size = sum(value.downloaded_bytes for value in self.item.segments)
                    await self._progress()
                target.flush()
        if segment.end_byte is not None and segment.current_byte != segment.end_byte + 1:
            raise httpx.RemoteProtocolError("The server closed the response before the requested range was complete.")

    def _check_control(self) -> None:
        if self._cancel_requested:
            raise DownloadCanceled()
        if self._pause_requested:
            raise DownloadPaused()

    def _set_control_status(self, status: DownloadStatus, segment_status: SegmentStatus) -> None:
        try:
            self.item.transition(status)
        except ValueError:
            self.item.status = status
        for segment in self.item.segments:
            if segment.status == SegmentStatus.DOWNLOADING:
                segment.status = segment_status

    async def _progress(self) -> None:
        now = monotonic()
        if now - self._last_event >= 0.15:
            self._emit("progress", self._tracker.sample(self.item.downloaded_size, self.item.total_size))
            self._last_event = now
        if now - self._last_persist >= 1.0:
            await self._persist()

    async def _persist(self, force: bool = False) -> None:
        now = monotonic()
        if force or now - self._last_persist >= 1.0:
            await asyncio.to_thread(self.repository.save, self.item)
            self._last_persist = now

    def _emit(self, kind: str, payload: Mapping[str, object] | None = None) -> None:
        base: dict[str, object] = {"status": self.item.status.value, "filename": self.item.filename}
        base.update(payload or {})
        self.event_sink(AppEvent(kind, self.item.id, base))
