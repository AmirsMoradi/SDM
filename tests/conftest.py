"""Deterministic local HTTP server fixtures."""

from __future__ import annotations

import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

PAYLOAD = bytes(range(256)) * 16_384


class FixtureHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    failures = 0

    def log_message(self, _format: str, *_args: object) -> None:
        return

    def do_HEAD(self) -> None:
        if self.path == "/head-rejected":
            self.send_error(400)
            return
        if self.path == "/unknown":
            self.send_error(405)
            return
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/file")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path in {"/file", "/slow", "/no-range", "/slow-no-range", "/retry"}:
            self._headers(200, len(PAYLOAD), ranges=self.path in {"/file", "/slow"})
            return
        self.send_error(404)

    def do_GET(self) -> None:
        if self.path == "/head-rejected":
            self._write(PAYLOAD)
            return
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/file")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path == "/retry":
            if self.headers.get("Range"):
                self._write(PAYLOAD)
                return
            type(self).failures += 1
            if type(self).failures < 3:
                self.send_response(500)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self._write(PAYLOAD)
            return
        if self.path == "/unknown":
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(PAYLOAD[:10000])
            self.close_connection = True
            return
        if self.path in {"/no-range", "/slow-no-range"}:
            self._write(PAYLOAD, slow=self.path == "/slow-no-range")
            return
        if self.path not in {"/file", "/slow"}:
            self.send_error(404)
            return
        range_value = self.headers.get("Range")
        if range_value:
            start_text, end_text = range_value.removeprefix("bytes=").split("-", 1)
            start = int(start_text)
            end = int(end_text) if end_text else len(PAYLOAD) - 1
            body = PAYLOAD[start:end + 1]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(PAYLOAD)}")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("ETag", '"fixture-v1"')
            self.end_headers()
            self._stream(body, slow=self.path == "/slow")
            return
        self._write(PAYLOAD, slow=self.path == "/slow")

    def _headers(self, status: int, length: int, ranges: bool) -> None:
        self.send_response(status)
        self.send_header("Content-Length", str(length))
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", "attachment; filename*=UTF-8''fixture%20file.bin")
        self.send_header("ETag", '"fixture-v1"')
        self.send_header("Last-Modified", "Wed, 21 Oct 2015 07:28:00 GMT")
        if ranges:
            self.send_header("Accept-Ranges", "bytes")
        self.end_headers()

    def _write(self, body: bytes, slow: bool = False) -> None:
        self._headers(200, len(body), ranges=False)
        self._stream(body, slow)

    def _stream(self, body: bytes, slow: bool = False) -> None:
        try:
            for index in range(0, len(body), 8192):
                self.wfile.write(body[index:index + 8192])
                self.wfile.flush()
                if slow:
                    time.sleep(0.004)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return


@pytest.fixture
def http_server() -> Iterator[str]:
    FixtureHandler.failures = 0
    server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    yield f"http://{host}:{port}"
    server.shutdown()
    server.server_close()
    thread.join(timeout=2)
