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
    background = (EXTENSION / "background.js").read_text(encoding="utf-8")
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
