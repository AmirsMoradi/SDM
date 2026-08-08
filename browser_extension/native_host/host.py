"""Chrome/Edge Native Messaging host for SDM."""

from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
from pathlib import Path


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


def main() -> int:
    if sys.platform == "win32":
        import msvcrt

        msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
        msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
    message = read_message()
    if not message:
        return 1
    url = str(message.get("url", ""))
    auto_start = bool(message.get("auto_start", False))
    if not url.startswith(("http://", "https://")):
        write_message({"ok": False, "error": "Unsupported URL scheme"})
        return 2
    from app.services.instance_service import send_to_running

    delivered = send_to_running(message)
    if not delivered:
        executable = Path(sys.executable).with_name("SDM.exe") if getattr(sys, "frozen", False) else Path(sys.executable)
        arguments = (
            [str(executable), "--add-url", url]
            if getattr(sys, "frozen", False)
            else [str(executable), "-m", "app.main", "--add-url", url]
        )
        if auto_start:
            arguments.append("--browser-download")
        subprocess.Popen(arguments, close_fds=True)
    write_message({"ok": True})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
