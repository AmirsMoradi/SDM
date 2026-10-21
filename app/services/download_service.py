"""Thread-safe bridge between the Tk main loop and asyncio engine."""

from __future__ import annotations

import asyncio
import concurrent.futures
import queue
import threading
import uuid
from datetime import datetime
from pathlib import Path

from app.core.config import AppSettings
from app.core.enums import DownloadStatus
from app.core.paths import AppPaths
from app.database.repositories.downloads import DownloadRepository
from app.downloader.manager import DownloadManager
from app.models.download import Download
from app.models.events import AppEvent
from app.models.metadata import RemoteMetadata
from app.network.client import create_client
from app.network.metadata import MetadataResolver
from app.services.category_service import detect_category
from app.utils.filesystem import sanitize_filename, unique_path


class DownloadService:
    def __init__(self, paths: AppPaths, settings: AppSettings, repository: DownloadRepository) -> None:
        self.paths = paths
        self.settings = settings
        self.repository = repository
        self.events: queue.Queue[AppEvent] = queue.Queue()
        self.loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run_loop, name="sdm-async", daemon=True)
        self._thread.start()
        future = asyncio.run_coroutine_threadsafe(self._initialize(), self.loop)
        self.manager = future.result(timeout=10)

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    async def _initialize(self) -> DownloadManager:
        manager = await asyncio.to_thread(DownloadManager, self.settings, self.repository, self.events.put)
        manager.start_scheduler()
        return manager

    def resolve_metadata(
        self, url: str, request_headers: dict[str, str] | None = None,
    ) -> concurrent.futures.Future[RemoteMetadata]:
        async def resolve() -> RemoteMetadata:
            async with create_client(self.settings, request_headers) as client:
                return await MetadataResolver(client).resolve(url)

        return asyncio.run_coroutine_threadsafe(resolve(), self.loop)

    def add(
        self,
        metadata: RemoteMetadata,
        directory: Path,
        filename: str | None = None,
        connections: int | None = None,
        start_now: bool = True,
        request_headers: dict[str, str] | None = None,
    ) -> str:
        download_id = str(uuid.uuid4())
        directory.mkdir(parents=True, exist_ok=True)
        safe_name = sanitize_filename(filename or metadata.filename)
        destination = directory.resolve() / safe_name
        if self.settings.overwrite_behavior == "rename":
            destination = unique_path(directory, safe_name)
        item = Download(
            id=download_id, url=str(metadata.original_url), final_url=str(metadata.final_url),
            filename=destination.name, destination=destination,
            temp_path=self.paths.temporary / f"{download_id}.part",
            mime_type=metadata.mime_type, total_size=metadata.total_size,
            etag=metadata.etag, last_modified=metadata.last_modified,
            supports_ranges=metadata.supports_ranges,
            connections=connections or self.settings.default_connections,
            category=detect_category(destination.name, metadata.mime_type),
            status=DownloadStatus.QUEUED,
            request_headers=dict(request_headers or {}),
        )

        registered: concurrent.futures.Future[None] = concurrent.futures.Future()

        def register() -> None:
            try:
                self.manager.add(item)
                if start_now:
                    self.manager.start(item.id)
                registered.set_result(None)
            except Exception as error:
                self.manager.items.pop(item.id, None)
                registered.set_exception(error)

        self.loop.call_soon_threadsafe(register)
        registered.result(timeout=15)
        return download_id

    def command(self, name: str, download_id: str | None = None) -> None:
        def invoke() -> None:
            method = getattr(self.manager, name)
            method(download_id) if download_id else method()

        self.loop.call_soon_threadsafe(invoke)

    def move(self, download_id: str, delta: int) -> None:
        self.loop.call_soon_threadsafe(self.manager.move, download_id, delta)

    def schedule(self, download_id: str, when: datetime) -> None:
        self.loop.call_soon_threadsafe(self.manager.schedule, download_id, when)

    def items(self) -> list[Download]:
        return list(self.manager.items.values())

    def delete(self, download_id: str, delete_file: bool = False) -> None:
        async def remove() -> None:
            self.manager.cancel(download_id)
            active = self.manager.tasks.get(download_id)
            if active and not active.done():
                await asyncio.gather(active, return_exceptions=True)
            item = self.manager.items.pop(download_id, None)
            if not item:
                return
            def delete_files_and_record() -> None:
                for segment in item.segments:
                    segment.temp_path.unlink(missing_ok=True)
                if delete_file:
                    item.destination.unlink(missing_ok=True)
                self.repository.delete(download_id)

            await asyncio.to_thread(delete_files_and_record)
            self.events.put(AppEvent("removed", download_id))

        asyncio.run_coroutine_threadsafe(remove(), self.loop)

    def shutdown(self) -> None:
        future = asyncio.run_coroutine_threadsafe(self.manager.shutdown(), self.loop)
        try:
            future.result(timeout=15)
        finally:
            self.loop.call_soon_threadsafe(self.loop.stop)
            self._thread.join(timeout=5)
