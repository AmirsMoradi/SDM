"""Chrome/Edge Native Messaging host for SDM."""

from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ALLOWED_HEADERS = {"Cookie", "Referer", "Origin", "User-Agent", "Accept-Language"}


def read_message() -> dict[str, object] | None:
    raw_length = sys.stdin.buffer.read(4)
    if len(raw_length) != 4:
        return None
    length = struct.unpack("<I", raw_length)[0]
    if length > 1024 * 1024:
        return None
    payload = sys.stdin.buffer.read(length)
    return json.loads(payload.decode("utf-8"))


def write_message(message: dict[str, object]) -> None:
    payload = json.dumps(message).encode("utf-8")
    sys.stdout.buffer.write(struct.pack("<I", len(payload)))
    sys.stdout.buffer.write(payload)
    sys.stdout.buffer.flush()


def sanitize_message(message: dict[str, object]) -> dict[str, object]:
    url = str(message.get("url", ""))
    if not url.startswith(("http://", "https://")) or len(url) > 65536:
        raise ValueError("Unsupported or excessively long URL")
    raw_headers = message.get("headers", {})
    headers: dict[str, str] = {}
    if isinstance(raw_headers, dict):
        for key, value in raw_headers.items():
            name = str(key)
            text_value = str(value)
            if name in ALLOWED_HEADERS and "\r" not in text_value and "\n" not in text_value:
                headers[name] = text_value[:131072]
    return {
        "url": url,
        "auto_start": bool(message.get("auto_start", False)),
        "referrer": str(message.get("referrer", ""))[:65536],
        "title": str(message.get("title", ""))[:4096],
        "headers": headers,
    }


def save_message(message: dict[str, object]) -> Path:
    root = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "SurenaDownloadManager" / "browser"
    root.mkdir(parents=True, exist_ok=True)
    handle, raw_path = tempfile.mkstemp(prefix="message-", suffix=".json", dir=root)
    path = Path(raw_path)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(message, stream, ensure_ascii=True)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return path


def record_extension(message: dict[str, object], origin: str) -> Path:
    """Write browser/extension.json: which extension last reached SDM, and when."""
    root = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "SurenaDownloadManager" / "browser"
    root.mkdir(parents=True, exist_ok=True)
    marker = root / "extension.json"
    record = {
        "version": str(message.get("version", ""))[:32],
        "browser": str(message.get("browser", ""))[:64],
        "origin": origin[:128],
        "at": time.time(),
    }
    staging = marker.with_suffix(".tmp")
    staging.write_text(json.dumps(record), encoding="utf-8")
    os.replace(staging, marker)
    return marker


def desktop_executable() -> Path | None:
    """The Electron SDM.exe this host belongs to, or None for the legacy/dev app.

    Installed layout: <app>/SDM.exe and <app>/resources/backend/SDMNativeHost.exe.
    The app may also record its path in sdm-launch.json next to this host.
    """
    if not getattr(sys, "frozen", False):
        return None
    here = Path(sys.executable).resolve()
    launch_config = here.with_name("sdm-launch.json")
    if launch_config.is_file():
        try:
            return Path(json.loads(launch_config.read_text(encoding="utf-8"))["executable"])
        except (OSError, ValueError, KeyError):
            pass
    if here.parent.name.lower() == "backend" and here.parent.parent.name.lower() == "resources":
        return here.parents[2] / "SDM.exe"
    return None


def main() -> int:
    if sys.platform == "win32":
        import msvcrt

        msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
        msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
    message = read_message()
    if not message:
        return 1
    if message.get("type") == "ping":
        write_message({"ok": True, "version": "2.0.0"})
        return 0
    if message.get("type") == "hello":
        # The extension announces itself on install/reload/browser start so the
        # SDM setup wizard can show that the browser is really connected.
        try:
            record_extension(message, sys.argv[1] if len(sys.argv) > 1 else "")
        except OSError as error:
            write_message({"ok": False, "error": str(error)})
            return 2
        write_message({"ok": True})
        return 0
    try:
        safe_message = sanitize_message(message)
    except ValueError as error:
        write_message({"ok": False, "error": str(error)})
        return 2
    from app.services.instance_service import send_to_running

    target = desktop_executable()
    if target is not None:
        if not target.is_file():
            write_message({"ok": False, "error": "SDM executable is missing; reinstall SDM or repair browser integration."})
            return 2
        message_path = save_message(safe_message)
        try:
            # One token: Chromium reorders switches before handing argv to an
            # already-running instance, which would separate flag and path.
            subprocess.Popen([str(target), f"--browser-message-file={message_path}"], close_fds=True)
        except OSError as error:
            message_path.unlink(missing_ok=True)
            write_message({"ok": False, "error": str(error)})
            return 2
        result_path = message_path.with_suffix(".result")
        deadline = time.monotonic() + 150
        while time.monotonic() < deadline:
            if result_path.is_file():
                try:
                    result = json.loads(result_path.read_text(encoding="utf-8"))
                    write_message(result)
                    return 0 if result.get("ok") else 2
                finally:
                    result_path.unlink(missing_ok=True)
            time.sleep(0.15)
        message_path.unlink(missing_ok=True)
        write_message({"ok": False, "error": "SDM did not confirm the download. Continue in the browser."})
        return 2
    delivered = send_to_running(safe_message)
    if not delivered:
        executable = Path(sys.executable).with_name("SDM.exe") if getattr(sys, "frozen", False) else Path(sys.executable)
        message_path = save_message(safe_message)
        arguments = (
            [str(executable), "--browser-message-file", str(message_path)]
            if getattr(sys, "frozen", False)
            else [str(executable), "-m", "app.main", "--browser-message-file", str(message_path)]
        )
        try:
            subprocess.Popen(arguments, close_fds=True)
        except OSError:
            message_path.unlink(missing_ok=True)
            raise
    write_message({"ok": True})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
