"""Windows named-pipe single-instance messaging."""

from __future__ import annotations

import queue
import threading
from multiprocessing.connection import Client, Listener
from typing import Any

PIPE = r"\\.\pipe\SurenaDownloadManager-1.0"
AUTHKEY = b"sdm-native-messaging-v1"


def send_to_running(message: dict[str, Any]) -> bool:
    try:
        connection = Client(PIPE, family="AF_PIPE", authkey=AUTHKEY)
        connection.send(message)
        connection.close()
        return True
    except (OSError, EOFError):
        return False


class InstanceServer:
    def __init__(self) -> None:
        self.messages: queue.Queue[dict[str, Any]] = queue.Queue()
        self._stopped = threading.Event()
        self._thread = threading.Thread(target=self._serve, name="sdm-instance", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def _serve(self) -> None:
        try:
            with Listener(PIPE, family="AF_PIPE", authkey=AUTHKEY) as listener:
                while not self._stopped.is_set():
                    connection = listener.accept()
                    try:
                        message = connection.recv()
                        if isinstance(message, dict):
                            self.messages.put(message)
                    finally:
                        connection.close()
        except OSError:
            return

    def stop(self) -> None:
        self._stopped.set()
