"""Best-effort native Windows notifications."""

from __future__ import annotations

import logging

LOGGER = logging.getLogger(__name__)


def notify(title: str, message: str) -> None:
    try:
        from winotify import Notification

        Notification(app_id="Surena Download Manager", title=title, msg=message).show()
    except Exception:
        LOGGER.debug("Windows notification unavailable", exc_info=True)
