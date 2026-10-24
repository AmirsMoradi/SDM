"""JSON-lines bridge for the Electron UI over private child-process pipes; no HTTP port.

Requests are handled concurrently so a slow link check never blocks progress
updates. Each line on stdin is ``{"id", "method", "params"}``; each answer on
stdout is ``{"id", "result"}`` or ``{"id", "error"}``.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import json
import logging
import queue
import sys
import threading
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from app.core.config import AppSettings
from app.core.enums import DownloadStatus
from app.core.logging_config import configure_logging
from app.core.paths import AppPaths
from app.database.engine import Database
from app.database.repositories.downloads import DownloadRepository
from app.database.repositories.settings import SettingsRepository
from app.models.download import Download
from app.models.metadata import RemoteMetadata
from app.network.client import create_client
from app.network.routing import PLANNER
from app.services.category_service import detect_category
from app.services.download_service import DownloadService
from app.services.settings_service import SettingsService
from app.utils.validation import validate_http_url

COMMANDS = {"start", "resume", "pause", "cancel", "restart", "start_all", "pause_all"}
EDITABLE_SETTINGS = {
    "default_download_dir", "default_connections", "max_concurrent_downloads", "speed_limit_bps",
    "theme", "language", "proxy_mode", "proxy_url", "connect_timeout", "read_timeout", "retry_count",
}
PROBE_TTL = 10 * 60.0
ACTIVE = {DownloadStatus.CONNECTING, DownloadStatus.DOWNLOADING, DownloadStatus.MERGING, DownloadStatus.VERIFYING}
WAITING = {DownloadStatus.QUEUED, DownloadStatus.PAUSED, DownloadStatus.SCHEDULED}
# A browser hand-off of a link finished this recently is a repeat, not a new download.
BROWSER_REPEAT_WINDOW = timedelta(minutes=2)
LOGGER = logging.getLogger(__name__)


def safe_headers(raw: object) -> dict[str, str]:
    from browser_extension.native_host.host import ALLOWED_HEADERS

    headers: dict[str, str] = {}
    if isinstance(raw, dict):
        for key, value in raw.items():
            text = str(value)
            if key in ALLOWED_HEADERS and "\r" not in text and "\n" not in text:
                headers[str(key)] = text[:131072]
    return headers


class DesktopBackend:
    def __init__(self, paths: AppPaths):
        paths.create()
        self.paths = paths
        self.db = Database(paths.database)
        self.db.initialize()
        self.settings = SettingsService(SettingsRepository(self.db))
        self.downloads = DownloadService(paths, self.settings.settings, DownloadRepository(self.db))
        self.progress: dict[str, dict[str, Any]] = {}
        self.routes: dict[str, str] = {}
        self.probes: dict[str, tuple[RemoteMetadata, dict[str, str], float]] = {}
        self._lock = threading.Lock()
        self._url_locks: dict[str, threading.Lock] = {}
        # Detect VPN/proxy now so the first link check does not pay for it.
        threading.Thread(target=PLANNER.environment, name="sdm-netenv-warmup", daemon=True).start()

    # -- helpers -----------------------------------------------------------
    def _run(self, coroutine: Any, timeout: float = 10) -> Any:
        return asyncio.run_coroutine_threadsafe(coroutine, self.downloads.loop).result(timeout)

    def _drain_events(self) -> None:
        while True:
            try:
                event = self.downloads.events.get_nowait()
            except queue.Empty:
                return
            if event.kind == "progress" and event.download_id:
                self.progress[event.download_id] = dict(event.payload)
            elif event.download_id and event.kind in {"completed", "failed", "removed"}:
                self.progress.pop(event.download_id, None)

    def _row(self, item: Download) -> dict[str, Any]:
        progress = self.progress.get(item.id, {}) if item.status in ACTIVE else {}
        host = urlsplit(item.final_url or item.url).hostname or ""
        route = PLANNER.remembered(self.settings.settings.proxy_mode, host)
        return {
            "id": item.id, "filename": item.filename, "url": item.url, "destination": str(item.destination),
            "status": item.status.value, "total": item.total_size, "downloaded": item.downloaded_size,
            "category": item.category, "error": item.error_message, "connections": item.connections,
            "resumable": item.supports_ranges, "host": host, "route": route.name if route else None,
            "segments": [
                {"start": s.start_byte, "end": s.end_byte, "done": s.downloaded_bytes} for s in item.segments
            ],
            "created": item.created_at.isoformat(), "completed": item.completed_at.isoformat() if item.completed_at else None,
            "scheduled": item.scheduled_at.isoformat() if item.scheduled_at else None,
            "speed": progress.get("speed", 0) or 0, "eta": progress.get("eta"),
        }

    def _metadata(self, url: str, headers: dict[str, str]) -> RemoteMetadata:
        return self.downloads.resolve_metadata(url, headers).result(150)

    # -- methods -----------------------------------------------------------
    def snapshot(self, _params: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self._drain_events()
        items = sorted(self.downloads.manager.items.values(), key=lambda d: d.created_at, reverse=True)
        return {
            "settings": self.settings.settings.model_dump(mode="json"),
            "downloads": [self._row(item) for item in items],
        }

    def probe(self, params: dict[str, Any]) -> dict[str, Any]:
        url = validate_http_url(str(params.get("url", "")).strip())
        headers = safe_headers(params.get("headers", {}))
        metadata = self._metadata(url, headers)
        token = uuid.uuid4().hex
        now = time.monotonic()
        with self._lock:
            self.probes = {key: value for key, value in self.probes.items() if now - value[2] < PROBE_TTL}
            self.probes[token] = (metadata, headers, now)
        host = urlsplit(str(metadata.final_url)).hostname or ""
        route = PLANNER.remembered(self.settings.settings.proxy_mode, host)
        return {
            "token": token, "filename": metadata.filename, "total": metadata.total_size,
            "resumable": metadata.supports_ranges, "mime": metadata.mime_type,
            "category": detect_category(metadata.filename, metadata.mime_type),
            "route": route.name if route else None, "final_url": str(metadata.final_url),
        }

    def _existing_browser_download(self, url: str) -> str | None:
        now = datetime.now()
        for item in self.downloads.manager.items.values():
            if url not in (item.url, item.final_url):
                continue
            if item.status in ACTIVE or item.status in WAITING:
                return item.id
            if item.status == DownloadStatus.COMPLETED and item.completed_at and now - item.completed_at < BROWSER_REPEAT_WINDOW:
                return item.id
        return None

    def add(self, params: dict[str, Any]) -> str:
        if params.get("source") != "browser":
            return self._add(params)
        # A double click, or a site firing the same download twice, sends the link
        # twice. Serialize per URL so the second hand-off finds the first instead
        # of starting a duplicate while the first is still checking the link.
        url = validate_http_url(str(params.get("url", "")).strip())
        with self._lock:
            url_lock = self._url_locks.setdefault(url, threading.Lock())
        with url_lock:
            existing = self._existing_browser_download(url)
            if existing:
                LOGGER.info("Browser sent %s again; reusing download %s", url[:120], existing)
                return existing
            return self._add(params)

    def _add(self, params: dict[str, Any]) -> str:
        token = params.get("token")
        cached = self.probes.pop(token, None) if token else None
        if cached:
            metadata, headers, _ = cached
        else:
            url = validate_http_url(str(params.get("url", "")).strip())
            headers = safe_headers(params.get("headers", {}))
            metadata = self._metadata(url, headers)
        directory = Path(params.get("directory") or self.settings.settings.default_download_dir)
        connections = params.get("connections")
        return self.downloads.add(
            metadata, directory, filename=params.get("filename") or None,
            connections=int(connections) if connections else None,
            start_now=bool(params.get("start", True)), request_headers=headers,
        )

    def command(self, params: dict[str, Any]) -> None:
        name = params.get("name")
        if name not in COMMANDS:
            raise ValueError("Unsupported command")
        manager = self.downloads.manager

        async def invoke() -> None:
            function = getattr(manager, str(name))
            function() if str(name).endswith("_all") else function(params["id"])

        self._run(invoke())

    def delete(self, params: dict[str, Any]) -> bool:
        self.downloads.delete(params["id"], delete_file=bool(params.get("delete_file", False)))
        return True

    def schedule(self, params: dict[str, Any]) -> None:
        when = datetime.fromisoformat(params["when"])

        async def schedule() -> None:
            self.downloads.manager.schedule(params["id"], when)

        self._run(schedule())

    def update_url(self, params: dict[str, Any]) -> None:
        """Point an unfinished download at a fresh link, keeping the bytes already received."""
        url = validate_http_url(str(params.get("url", "")).strip())
        manager = self.downloads.manager
        item = manager.items[params["id"]]
        if item.status in ACTIVE:
            raise ValueError("Pause the download before changing its link.")
        if item.status == DownloadStatus.COMPLETED:
            raise ValueError("This download is already complete.")
        headers = safe_headers(params.get("headers", {})) or dict(item.request_headers)
        metadata = self._metadata(url, headers)
        if item.total_size and metadata.total_size and item.total_size != metadata.total_size:
            raise ValueError("The new link points to a different file (size does not match).")

        async def apply() -> None:
            item.url = str(metadata.original_url)
            item.final_url = str(metadata.final_url)
            # Validators of the old link would make the resume check fail.
            item.etag = metadata.etag
            item.last_modified = metadata.last_modified
            item.request_headers = headers
            item.error_message = None
            manager.repository.save(item)

        self._run(apply())

    def settings_update(self, params: dict[str, Any]) -> dict[str, Any]:
        if set(params) - EDITABLE_SETTINGS:
            raise ValueError("Unsupported setting")
        manager = self.downloads.manager

        async def update() -> dict[str, Any]:
            current = self.settings.settings
            if "max_concurrent_downloads" in params and params["max_concurrent_downloads"] != current.max_concurrent_downloads:
                if any(not task.done() for task in manager.tasks.values()):
                    raise ValueError("Pause downloads before changing how many run at once.")
                manager.semaphore = asyncio.Semaphore(int(params["max_concurrent_downloads"]))
            settings = self.settings.update(**params)
            manager.global_limiter.limit = settings.speed_limit_bps
            if {"proxy_mode", "proxy_url"} & set(params):
                PLANNER.reset()
            return settings.model_dump(mode="json")

        result: dict[str, Any] = self._run(update())
        return result

    def network(self, params: dict[str, Any]) -> dict[str, Any]:
        environment = PLANNER.environment(refresh=bool(params.get("refresh")))
        return environment.as_dict()

    def test_url(self, params: dict[str, Any]) -> dict[str, Any]:
        """Report which route reaches a URL with the current settings."""
        url = validate_http_url(str(params.get("url", "")).strip())
        settings: AppSettings = self.settings.settings

        async def check() -> dict[str, Any]:
            started = time.monotonic()
            async with create_client(settings) as client, client.stream("GET", url, headers={"Range": "bytes=0-0"}) as response:
                return {"status": response.status_code, "route": response.extensions.get("sdm_route"),
                        "ms": round((time.monotonic() - started) * 1000)}

        result: dict[str, Any] = self._run(check(), timeout=120)
        return result

    def selftest(self, _params: dict[str, Any]) -> dict[str, Any]:
        """Used by the build to prove the packaged engine can do TLS."""
        import ssl

        from app.network.client import bundled_ssl_context, system_ssl_context

        bundled_ssl_context()
        system_ssl_context()
        return {"ok": True, "openssl": ssl.OPENSSL_VERSION, "python": sys.version.split()[0]}

    def dispatch(self, method: str, params: dict[str, Any]) -> Any:
        handlers = {
            "snapshot": self.snapshot, "probe": self.probe, "add": self.add, "command": self.command,
            "delete": self.delete, "schedule": self.schedule, "update_url": self.update_url,
            "settings": self.settings_update, "network": self.network, "test_url": self.test_url,
            "selftest": self.selftest,
        }
        handler = handlers.get(method)
        if handler is None:
            raise ValueError("Unknown request")
        return handler(params)

    def close(self) -> None:
        self.downloads.shutdown()
        self.db.close()


def main() -> None:
    sys.stdin.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    paths = AppPaths.discover()
    paths.create()
    configure_logging(paths, False)
    backend = DesktopBackend(paths)
    output = threading.Lock()
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=16, thread_name_prefix="sdm-rpc")

    def respond(request: dict[str, Any]) -> None:
        try:
            result = backend.dispatch(request["method"], request.get("params") or {})
            response = {"id": request.get("id"), "result": result}
        except Exception as error:
            response = {"id": request.get("id"), "error": str(error) or error.__class__.__name__}
        with output:
            print(json.dumps(response, ensure_ascii=True), flush=True)

    try:
        for line in sys.stdin:
            try:
                request = json.loads(line)
            except ValueError:
                continue
            if request.get("method") == "shutdown":
                break
            pool.submit(respond, request)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
        backend.close()


if __name__ == "__main__":
    main()
