from __future__ import annotations

import base64
import hashlib
import json
import sys
from pathlib import Path

import pytest

from app.main import parse_args

ROOT = Path(__file__).resolve().parents[1]
EXTENSION = ROOT / "browser_extension"


def chromium_extension_id(public_key: str) -> str:
    digest = hashlib.sha256(base64.b64decode(public_key)).digest()[:16]
    alphabet = "abcdefghijklmnop"
    return "".join(alphabet[nibble] for byte in digest for nibble in (byte >> 4, byte & 15))


def test_chromium_extension_and_native_host_ids_match() -> None:
    extension = json.loads((EXTENSION / "manifest.json").read_text(encoding="utf-8"))
    host = json.loads((EXTENSION / "native_host" / "chromium.json").read_text(encoding="utf-8"))
    extension_id = chromium_extension_id(extension["key"])
    assert host["allowed_origins"] == [f"chrome-extension://{extension_id}/"]
    assert "downloads" in extension["permissions"]
    assert "nativeMessaging" in extension["permissions"]
    assert "cookies" in extension["permissions"]
    assert extension["host_permissions"] == ["<all_urls>"]
    # The hand-off state machine lives in handoff.js, loaded by background.js.
    background = "".join((EXTENSION / name).read_text(encoding="utf-8") for name in ("background.js", "handoff.js"))
    assert "chrome.cookies.getAll" in background
    assert "item.referrer" in background


def test_firefox_extension_and_native_host_ids_match() -> None:
    extension = json.loads((EXTENSION / "firefox" / "manifest.json").read_text(encoding="utf-8"))
    host = json.loads((EXTENSION / "native_host" / "firefox.json").read_text(encoding="utf-8"))
    extension_id = extension["browser_specific_settings"]["gecko"]["id"]
    assert host["allowed_extensions"] == [extension_id]


def test_browser_confirmed_cli_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        sys, "argv", ["sdm", "--add-url", "https://example.test/file.zip", "--browser-download"],
    )
    args = parse_args()
    assert args.add_url == "https://example.test/file.zip"
    assert args.browser_download is True


def test_extension_hello_is_recorded_for_the_setup_wizard(tmp_path: Path) -> None:
    import os
    import struct
    import subprocess

    message = json.dumps({"type": "hello", "version": "2.1.2", "browser": "Google Chrome"}).encode()
    result = subprocess.run(
        [sys.executable, str(EXTENSION / "native_host" / "host.py"), "chrome-extension://kakebklddibdphkjnlpggjhdiclodpnh/"],
        input=struct.pack("<I", len(message)) + message, capture_output=True, timeout=30,
        env={**os.environ, "LOCALAPPDATA": str(tmp_path)}, cwd=ROOT,
    )
    assert json.loads(result.stdout[4:]) == {"ok": True}
    record = json.loads((tmp_path / "SurenaDownloadManager" / "browser" / "extension.json").read_text(encoding="utf-8"))
    assert record["version"] == "2.1.2" and record["browser"] == "Google Chrome"
    assert record["origin"].startswith("chrome-extension://")
