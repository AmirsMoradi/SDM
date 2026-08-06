"""System tray controller with an explicit Exit command."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

from app.core.i18n import Language, tr


class TrayService:
    def __init__(
        self, show: Callable[[], None], add: Callable[[], None], pause_all: Callable[[], None],
        resume_all: Callable[[], None], exit_app: Callable[[], None], language: Language = "en",
    ) -> None:
        self.show = show
        self.add = add
        self.pause_all = pause_all
        self.resume_all = resume_all
        self.exit_app = exit_app
        self.language = language
        self.icon: Any | None = None

    def start(self) -> None:
        try:
            import pystray
            from PIL import Image, ImageDraw

            image = Image.new("RGBA", (64, 64), "#5B5FEF")
            draw = ImageDraw.Draw(image)
            draw.polygon(
                [(19, 12), (45, 12), (45, 34), (54, 34), (32, 55), (10, 34), (19, 34)],
                fill="white",
            )
            self.icon = pystray.Icon(
                "SDM", image, tr("app_name", self.language),
                pystray.Menu(
                    pystray.MenuItem(tr("show_sdm", self.language), lambda: self.show()),
                    pystray.MenuItem(tr("add_download", self.language), lambda: self.add()),
                    pystray.MenuItem(tr("pause_all", self.language), lambda: self.pause_all()),
                    pystray.MenuItem(tr("resume_all", self.language), lambda: self.resume_all()),
                    pystray.MenuItem(tr("exit", self.language), lambda: self.exit_app()),
                ),
            )
            threading.Thread(target=self.icon.run, name="sdm-tray", daemon=True).start()
        except Exception:
            self.icon = None

    def stop(self) -> None:
        if self.icon:
            self.icon.stop()
