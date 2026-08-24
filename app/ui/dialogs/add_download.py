"""Asynchronous metadata-aware Add Download dialog."""

from __future__ import annotations

import concurrent.futures
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from app.core.i18n import is_rtl, tr
from app.models.metadata import RemoteMetadata
from app.services.download_service import DownloadService
from app.ui.theme import ACCENT, ACCENT_HOVER
from app.utils.formatters import format_bytes


class AddDownloadDialog(ctk.CTkToplevel):
    def __init__(self, master: object, service: DownloadService, initial_url: str = "") -> None:
        super().__init__(master)
        self.service = service
        self.language = service.settings.language
        self.metadata: RemoteMetadata | None = None
        self.future: concurrent.futures.Future[RemoteMetadata] | None = None
        self.title(tr("add_title", self.language))
        self.geometry("680x520")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self.grid_columnconfigure(1, weight=1)
        anchor = "e" if is_rtl(self.language) else "w"
        ctk.CTkLabel(
            self, text=tr("add_heading", self.language), anchor=anchor,
            font=ctk.CTkFont(size=22, weight="bold"),
        ).grid(row=0, column=0, columnspan=3, padx=28, pady=(24, 18), sticky="ew")
        self.url = self._entry(1, tr("url", self.language), initial_url)
        self.resolve_button = ctk.CTkButton(
            self, text=tr("detect", self.language), width=110, command=self.resolve,
        )
        self.resolve_button.grid(row=1, column=2, padx=(8, 28))
        self.filename = self._entry(2, tr("filename", self.language))
        self.directory = self._entry(3, tr("save_to", self.language), str(service.settings.default_download_dir))
        ctk.CTkButton(
            self, text=tr("browse", self.language), width=110, command=self.browse,
        ).grid(row=3, column=2, padx=(8, 28))
        self.connections = ctk.CTkOptionMenu(self, values=["1", "2", "4", "8", "16"])
        self.connections.set(str(service.settings.default_connections))
        ctk.CTkLabel(self, text=tr("connections", self.language), anchor=anchor).grid(
            row=4, column=0, padx=(28, 10), pady=9, sticky="ew",
        )
        self.connections.grid(row=4, column=1, sticky=anchor, pady=9)
        self.info = ctk.CTkLabel(
            self, text=tr("add_hint", self.language), anchor=anchor,
            justify="right" if is_rtl(self.language) else "left",
            text_color=("#64748B", "#94A3B8"),
        )
        self.info.grid(row=5, column=0, columnspan=3, padx=28, pady=18, sticky="ew")
        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.grid(row=6, column=0, columnspan=3, padx=28, pady=20, sticky="e")
        ctk.CTkButton(
            buttons, text=tr("cancel", self.language), fg_color="transparent", border_width=1,
            text_color=("#111827", "#F8FAFC"), command=self.destroy,
        ).pack(side="left", padx=6)
        self.queue_button = ctk.CTkButton(
            buttons, text=tr("add_queue", self.language), command=lambda: self.submit(False), state="disabled",
        )
        self.queue_button.pack(side="left", padx=6)
        self.start_button = ctk.CTkButton(
            buttons, text=tr("download_now", self.language), fg_color=ACCENT, hover_color=ACCENT_HOVER,
            command=lambda: self.submit(True), state="disabled",
        )
        self.start_button.pack(side="left", padx=6)
        self.bind("<Return>", lambda _event: self.resolve() if self.metadata is None else self.submit(True))
        self.after(120, self.url.focus_set)

    def _entry(self, row: int, label: str, value: str = "") -> ctk.CTkEntry:
        anchor = "e" if is_rtl(self.language) else "w"
        ctk.CTkLabel(self, text=label, anchor=anchor).grid(
            row=row, column=0, padx=(28, 10), pady=9, sticky="ew",
        )
        entry = ctk.CTkEntry(self, justify="right" if is_rtl(self.language) else "left")
        entry.grid(row=row, column=1, sticky="ew", pady=9)
        entry.insert(0, value)
        return entry

    def resolve(self) -> None:
        self.info.configure(text=tr("resolving", self.language))
        self.resolve_button.configure(state="disabled")
        self.future = self.service.resolve_metadata(self.url.get())
        self.after(100, self._check_resolution)

    def _check_resolution(self) -> None:
        if not self.winfo_exists():
            return
        if not self.future or not self.future.done():
            self.after(100, self._check_resolution)
            return
        self.resolve_button.configure(state="normal")
        try:
            self.metadata = self.future.result()
        except Exception as exc:
            message = tr("resolve_error", self.language, error=str(exc))
            self.info.configure(text=message, text_color="#E05263")
            return
        self.filename.delete(0, "end")
        self.filename.insert(0, self.metadata.filename)
        range_text = tr("segmented", self.language) if self.metadata.supports_ranges else tr("single_connection", self.language)
        mime = self.metadata.mime_type or tr("unknown_type", self.language)
        self.info.configure(
            text=f"{format_bytes(self.metadata.total_size)}  •  {mime}\n{range_text}",
            text_color=("#334155", "#CBD5E1"),
        )
        self.queue_button.configure(state="normal")
        self.start_button.configure(state="normal")

    def browse(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.directory.get(), parent=self)
        if chosen:
            self.directory.delete(0, "end")
            self.directory.insert(0, chosen)

    def submit(self, start_now: bool) -> None:
        if not self.metadata:
            return
        try:
            self.service.add(
                self.metadata, Path(self.directory.get()), self.filename.get(),
                int(self.connections.get()), start_now,
            )
        except (OSError, ValueError) as exc:
            self.info.configure(text=str(exc), text_color="#E05263")
            return
        self.destroy()
