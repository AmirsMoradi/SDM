"""Rotating, privacy-conscious application logging."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from app.core.paths import AppPaths


def configure_logging(paths: AppPaths, debug: bool = False) -> None:
    paths.create()
    handler = RotatingFileHandler(paths.logs / "sdm.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.DEBUG if debug else logging.INFO)
