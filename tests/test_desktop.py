from pathlib import Path
from time import monotonic, sleep

import pytest
from conftest import PAYLOAD

from app.core.paths import AppPaths
from app.desktop_backend import DesktopBackend


def wait_for(backend: DesktopBackend, ident: str, states: set[str], timeout: float = 15) -> dict:
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        row = next(d for d in backend.dispatch("snapshot", {})["downloads"] if d["id"] == ident)
        if row["status"] in states:
            return row
        sleep(.05)
    raise AssertionError(row)


def test_desktop_download_persistence_and_commands(http_server, tmp_path):
    paths = AppPaths(tmp_path, tmp_path / "data.db", tmp_path / "logs", tmp_path / "temp", tmp_path / "downloads")
    backend = DesktopBackend(paths)
    try:
        backend.dispatch("settings", {"default_download_dir": str(paths.downloads), "proxy_mode": "direct"})
        ident = backend.dispatch("add", {"url": http_server + "/file", "start": False, "filename": "آزمایش.bin"})
        row = backend.dispatch("snapshot", {})["downloads"][0]
        assert row["status"] == "queued"
        assert "headers" not in row
        backend.dispatch("command", {"name": "start", "id": ident})
        row = wait_for(backend, ident, {"completed", "failed"})
        assert row["status"] == "completed", row
        assert Path(row["destination"]).read_bytes() == PAYLOAD
        with pytest.raises(ValueError):
            backend.dispatch("command", {"name": "__class__"})
        with pytest.raises(ValueError):
            backend.dispatch("settings", {"user_agent": "x"})
    finally:
        backend.close()
    reopened = DesktopBackend(paths)
    try:
        assert reopened.dispatch("snapshot", {})["downloads"][0]["status"] == "completed"
        assert reopened.settings.settings.proxy_mode == "direct"
    finally:
        reopened.close()


def test_probe_then_add_reuses_metadata_and_refresh_link(http_server, tmp_path):
    paths = AppPaths(tmp_path, tmp_path / "data.db", tmp_path / "logs", tmp_path / "temp", tmp_path / "downloads")
    backend = DesktopBackend(paths)
    try:
        backend.dispatch("settings", {"default_download_dir": str(paths.downloads)})
        preview = backend.dispatch("probe", {"url": http_server + "/file"})
        assert preview["filename"] == "fixture file.bin"
        assert preview["total"] == len(PAYLOAD) and preview["resumable"] is True
        ident = backend.dispatch("add", {"token": preview["token"], "start": False})
        backend.dispatch("update_url", {"id": ident, "url": http_server + "/redirect"})
        row = backend.dispatch("snapshot", {})["downloads"][0]
        assert row["url"].endswith("/redirect")
        with pytest.raises(ValueError):
            backend.dispatch("update_url", {"id": ident, "url": "ftp://example.com/x"})
        backend.dispatch("command", {"name": "start", "id": ident})
        assert wait_for(backend, ident, {"completed", "failed"})["status"] == "completed"
        assert backend.dispatch("test_url", {"url": http_server + "/file"})["status"] == 206
        assert "vpn_active" in backend.dispatch("network", {})
    finally:
        backend.close()
