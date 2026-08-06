"""Reusable download list row."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit

import customtkinter as ctk

from app.core.i18n import Language, status_text, tr
from app.models.download import Download
from app.ui.theme import ACCENT, CARD, MUTED
from app.utils.formatters import format_bytes, format_eta


class DownloadRow(ctk.CTkFrame):
    def __init__(
        self, master: Any, item: Download, select: Callable[[str], None],
        open_details: Callable[[str | None], None], language: Language = "en",
    ) -> None:
        super().__init__(master, fg_color=CARD, corner_radius=12, border_width=1)
        self.item = item
        self.select = select
        self.language = language
        self.grid_columnconfigure(1, weight=1)
        self.icon = ctk.CTkLabel(
            self, text=self._icon(), width=44, height=44,
            fg_color=("#EEF2FF", "#25284A"), corner_radius=10,
        )
        self.icon.grid(row=0, column=0, rowspan=3, padx=(14, 12), pady=14)
        self.name = ctk.CTkLabel(
            self, text=item.filename, anchor="w", font=ctk.CTkFont(size=14, weight="bold"),
        )
        self.name.grid(row=0, column=1, sticky="ew", pady=(12, 1))
        host = urlsplit(item.final_url or item.url).hostname or ""
        self.host = ctk.CTkLabel(
            self, text=host, anchor="w", text_color=MUTED, font=ctk.CTkFont(size=11),
        )
        self.host.grid(row=1, column=1, sticky="ew")
        self.progress = ctk.CTkProgressBar(self, height=8, progress_color=ACCENT)
        self.progress.grid(row=2, column=1, sticky="ew", pady=(7, 13))
        self.progress.set(item.progress or 0)
        self.stats = ctk.CTkLabel(self, width=250, anchor="e", text="")
        self.stats.grid(row=0, column=2, rowspan=3, padx=14)
        self.refresh(item)
        for widget in (self, self.icon, self.name, self.host, self.stats):
            widget.bind("<Button-1>", lambda _event: select(item.id))
            widget.bind("<Double-Button-1>", lambda _event: open_details(item.id))

    def _icon(self) -> str:
        return {
            "Video": "▶", "Audio": "♫", "Documents": "▤", "Programs": "⚙",
            "Compressed": "▣", "Images": "▧",
        }.get(self.item.category, "↓")

    def refresh(self, item: Download, metrics: dict[str, object] | None = None) -> None:
        self.item = item
        self.progress.set(item.progress or 0)
        speed_value = (metrics or {}).get("speed", 0)
        speed = float(speed_value) if isinstance(speed_value, (int, float)) else 0.0
        eta = (metrics or {}).get("eta")
        percent = f"{item.progress * 100:.1f}%" if item.progress is not None else "—"
        eta_value = format_eta(eta if isinstance(eta, (int, float)) else None)
        self.stats.configure(
            text=(
                f"{percent}  •  {status_text(item.status.value, self.language)}\n"
                f"{format_bytes(item.downloaded_size)} / {format_bytes(item.total_size)}\n"
                f"{format_bytes(speed)}/s  •  {tr('eta', self.language)} {eta_value}"
            ),
        )
