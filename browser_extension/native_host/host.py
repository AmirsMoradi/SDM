"""Chrome/Edge Native Messaging host for SDM."""

from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import tempfile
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


def main() -> int:
    if sys.platform == "win32":
        import msvcrt

        msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
        msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
    message = read_message()
    if not message:
        return 1
    try:
        safe_message = sanitize_message(message)
    except ValueError as error:
        write_message({"ok": False, "error": str(error)})
        return 2
    from app.services.instance_service import send_to_running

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
