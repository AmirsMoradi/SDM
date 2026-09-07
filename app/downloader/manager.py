"""Queue and top-level download concurrency manager."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime

from app.core.config import AppSettings
from app.core.enums import DownloadStatus, SegmentStatus
from app.database.repositories.downloads import DownloadRepository
from app.downloader.speed_limiter import SpeedLimiter
from app.downloader.task import HttpDownloader
from app.models.download import Download
from app.models.events import AppEvent


class DownloadManager:
    def __init__(self, settings: AppSettings, repository: DownloadRepository, event_sink: Callable[[AppEvent], None]) -> None:
        self.settings = settings
        self.repository = repository
        self.event_sink = event_sink
        self.items: dict[str, Download] = {item.id: item for item in repository.list_all()}
        self.workers: dict[str, HttpDownloader] = {}
        self.tasks: dict[str, asyncio.Task[None]] = {}
        self.semaphore = asyncio.Semaphore(settings.max_concurrent_downloads)
        self.global_limiter = SpeedLimiter(settings.speed_limit_bps)
        self.scheduler_task: asyncio.Task[None] | None = None
        self._recover_interrupted()

    def start_scheduler(self) -> None:
        if self.scheduler_task is None:
            self.scheduler_task = asyncio.create_task(self._scheduler_loop(), name="sdm-scheduler")

    async def _scheduler_loop(self) -> None:
        while True:
            now = datetime.now()
            for item in list(self.items.values()):
                if item.status == DownloadStatus.SCHEDULED and item.scheduled_at and item.scheduled_at <= now:
                    item.transition(DownloadStatus.QUEUED)
                    self.repository.save(item)
                    self.start(item.id)
            await asyncio.sleep(15)

    def _recover_interrupted(self) -> None:
        active = {DownloadStatus.CONNECTING, DownloadStatus.DOWNLOADING, DownloadStatus.MERGING, DownloadStatus.VERIFYING}
        for item in self.items.values():
            if item.status in active:
                item.status = DownloadStatus.PAUSED
                for segment in item.segments:
                    if segment.status == SegmentStatus.DOWNLOADING:
                        segment.status = SegmentStatus.PAUSED
                self.repository.save(item)

    def add(self, item: Download) -> None:
        self.items[item.id] = item
        self.repository.save(item)
        self.event_sink(AppEvent("added", item.id, {"filename": item.filename, "status": item.status.value}))

    def start(self, download_id: str) -> None:
        if download_id in self.tasks and not self.tasks[download_id].done():
            return
        item = self.items[download_id]
        if item.status not in {DownloadStatus.QUEUED, DownloadStatus.PAUSED, DownloadStatus.FAILED, DownloadStatus.CANCELED}:
            return
        worker = HttpDownloader(
            item, self.settings, self.repository, self.event_sink,
            self.global_limiter, item.request_headers,
        )
        self.workers[download_id] = worker
        self.tasks[download_id] = asyncio.create_task(self._run_guarded(worker), name=f"download-{download_id}")

    def resume(self, download_id: str) -> None:
        """Continue without deleting any partial segment data."""
        item = self.items[download_id]
        if item.status in {DownloadStatus.PAUSED, DownloadStatus.FAILED, DownloadStatus.CANCELED}:
            self.start(download_id)

    async def _run_guarded(self, worker: HttpDownloader) -> None:
        async with self.semaphore:
            await worker.run()

    def pause(self, download_id: str) -> None:
        worker = self.workers.get(download_id)
        if worker:
            worker.pause()

    def cancel(self, download_id: str) -> None:
        worker = self.workers.get(download_id)
        if worker:
            worker.cancel()
            return
        item = self.items.get(download_id)
        if item and item.status in {DownloadStatus.QUEUED, DownloadStatus.PAUSED, DownloadStatus.SCHEDULED, DownloadStatus.FAILED}:
            item.transition(DownloadStatus.CANCELED)
            self.repository.save(item)

    def start_all(self) -> None:
        for item in sorted(self.items.values(), key=lambda value: value.queue_position):
            self.start(item.id)

    def pause_all(self) -> None:
        for worker in self.workers.values():
            worker.pause()

    def restart(self, download_id: str) -> None:
        item = self.items[download_id]
        active = self.tasks.get(download_id)
        if download_id in self.workers and active and not active.done():
            self.workers[download_id].cancel()
            asyncio.create_task(self._restart_after(download_id, active), name=f"restart-{download_id}")
            return
        self._reset_and_start(item)

    async def _restart_after(self, download_id: str, active: asyncio.Task[None]) -> None:
        await asyncio.gather(active, return_exceptions=True)
        item = self.items.get(download_id)
        if item:
            self._reset_and_start(item)

    def _reset_and_start(self, item: Download) -> None:
        for segment in item.segments:
            segment.temp_path.unlink(missing_ok=True)
        item.segments.clear()
        item.downloaded_size = 0
        item.error_message = None
        item.completed_at = None
        item.status = DownloadStatus.QUEUED
        self.repository.save(item)
        self.start(item.id)

    def move(self, download_id: str, delta: int) -> None:
        ordered = sorted(self.items.values(), key=lambda value: (value.queue_position, value.created_at))
        current = next((index for index, item in enumerate(ordered) if item.id == download_id), None)
        if current is None:
            return
        target = max(0, min(len(ordered) - 1, current + delta))
        ordered[current], ordered[target] = ordered[target], ordered[current]
        for index, item in enumerate(ordered):
            item.queue_position = index
            self.repository.save(item)

    def schedule(self, download_id: str, when: datetime) -> None:
        item = self.items[download_id]
        if item.status not in {DownloadStatus.QUEUED, DownloadStatus.PAUSED}:
            raise ValueError("Only queued or paused downloads can be scheduled.")
        item.status = DownloadStatus.SCHEDULED
        item.scheduled_at = when
        self.repository.save(item)
        self.event_sink(AppEvent("status", item.id, {"status": item.status.value}))

    async def shutdown(self) -> None:
        self.pause_all()
        active = [task for task in self.tasks.values() if not task.done()]
        if active:
            await asyncio.gather(*active, return_exceptions=True)
        if self.scheduler_task:
            self.scheduler_task.cancel()
            await asyncio.gather(self.scheduler_task, return_exceptions=True)
