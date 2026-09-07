"""Main SDM window and GUI-thread event dispatch."""

from __future__ import annotations

import logging
import os
import queue
import subprocess
from datetime import datetime
from tkinter import Menu, messagebox, simpledialog

import customtkinter as ctk

from app import __version__
from app.core.enums import DownloadStatus
from app.core.i18n import Language, is_rtl, tr
from app.models.download import Download
from app.services.download_service import DownloadService
from app.services.instance_service import InstanceServer
from app.services.notification_service import notify
from app.services.settings_service import SettingsService
from app.services.tray_service import TrayService
from app.ui.components.download_row import DownloadRow
from app.ui.dialogs.about import AboutDialog
from app.ui.dialogs.add_download import AddDownloadDialog
from app.ui.dialogs.details import DetailsDialog
from app.ui.dialogs.settings import SettingsDialog
from app.ui.theme import ACCENT, ACCENT_HOVER, DANGER, SIDEBAR
from app.utils.formatters import format_bytes

LOGGER = logging.getLogger(__name__)

FILTERS = [
    ("dashboard", "All Downloads"),
    ("all_downloads", "All Downloads"),
    ("downloading", "Downloading"),
    ("queued", "Queued"),
    ("completed", "Completed"),
    ("failed", "Failed"),
    ("video", "Video"),
    ("audio", "Audio"),
    ("documents", "Documents"),
    ("programs", "Programs"),
    ("compressed", "Compressed"),
    ("images", "Images"),
    ("other", "Other"),
    ("history", "History"),
]


class SDMApp(ctk.CTk):
    def __init__(
        self, downloads: DownloadService, settings: SettingsService, instance: InstanceServer,
    ) -> None:
        super().__init__()
        self.downloads = downloads
        self.settings_service = settings
        self.instance = instance
        self.language: Language = settings.settings.language
        self.selected_id: str | None = None
        self.active_filter = "All Downloads"
        self.active_filter_key = "all_downloads"
        self.rows: dict[str, DownloadRow] = {}
        self.metrics: dict[str, dict[str, object]] = {}
        self.last_clipboard = ""
        self._search_job: str | None = None
        self.geometry("1240x760")
        self.minsize(980, 640)
        ctk.set_appearance_mode(settings.settings.theme)
        ctk.set_default_color_theme("blue")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self._set_title()
        self._build()
        self._bind_shortcuts()
        self.refresh_list()
        self.tray = self._create_tray()
        self.tray.start()
        self.after(100, self._poll)
        self.after(1000, self._poll_clipboard)

    def _set_title(self) -> None:
        self.title(f"SDM — {tr('app_name', self.language)} {__version__}")

    def _create_tray(self) -> TrayService:
        return TrayService(
            lambda: self.after(0, self.show_window),
            lambda: self.after(0, self.open_add),
            lambda: self.downloads.command("pause_all"),
            lambda: self.downloads.command("start_all"),
            lambda: self.after(0, self.exit_app),
            self.language,
        )

    def _build(self) -> None:
        anchor = "e" if is_rtl(self.language) else "w"
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        sidebar = ctk.CTkFrame(self, width=220, corner_radius=0, fg_color=SIDEBAR)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)
        ctk.CTkLabel(
            sidebar, text="SDM", anchor=anchor, font=ctk.CTkFont(size=26, weight="bold"),
            text_color=ACCENT,
        ).pack(fill="x", padx=22, pady=(24, 2))
        ctk.CTkLabel(
            sidebar, text=tr("app_name", self.language), anchor=anchor,
            font=ctk.CTkFont(size=11),
        ).pack(fill="x", padx=22, pady=(0, 20))
        for key, value in FILTERS:
            ctk.CTkButton(
                sidebar, text=tr(key, self.language), anchor=anchor, height=32,
                fg_color="transparent", hover_color=("#E2E8F0", "#252938"),
                text_color=("#1E293B", "#E2E8F0"),
                command=lambda selected_key=key, selected_value=value: self.set_filter(
                    selected_key, selected_value,
                ),
            ).pack(fill="x", padx=10, pady=1)
        ctk.CTkButton(
            sidebar, text=tr("about", self.language), anchor=anchor, fg_color="transparent",
            text_color=("#1E293B", "#E2E8F0"),
            command=lambda: AboutDialog(self, self.language),
        ).pack(side="bottom", fill="x", padx=10, pady=(0, 16))
        ctk.CTkButton(
            sidebar, text=tr("settings", self.language), anchor=anchor, fg_color="transparent",
            text_color=("#1E293B", "#E2E8F0"), command=self.open_settings,
        ).pack(side="bottom", fill="x", padx=10, pady=1)
        ctk.CTkButton(
            sidebar, text=f"🌐  {tr('switch_language', self.language)}", anchor=anchor,
            fg_color=ACCENT, hover_color=ACCENT_HOVER, command=self.toggle_language,
        ).pack(side="bottom", fill="x", padx=10, pady=(8, 4))

        main = ctk.CTkFrame(self, fg_color=("#F8FAFC", "#0B0D13"), corner_radius=0)
        main.grid(row=0, column=1, sticky="nsew")
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(3, weight=1)
        header = ctk.CTkFrame(main, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 10))
        header.grid_columnconfigure(0, weight=1)
        self.heading = ctk.CTkLabel(
            header, text=tr(self.active_filter_key, self.language), anchor=anchor,
            font=ctk.CTkFont(size=24, weight="bold"),
        )
        self.heading.grid(row=0, column=0, sticky="ew")
        self.search = ctk.CTkEntry(
            header, width=280, placeholder_text=tr("search", self.language),
            justify="right" if is_rtl(self.language) else "left",
        )
        self.search.grid(row=0, column=1, sticky="e")
        self.search.bind("<KeyRelease>", self._debounced_search)
        self.sort_keys = ["created", "filename", "status", "progress", "size"]
        self.sort_display = {tr(key, self.language): key for key in self.sort_keys}
        self.sorting = ctk.CTkOptionMenu(
            header, width=160, values=list(self.sort_display),
            command=lambda _value: self.refresh_list(),
        )
        self.sorting.set(tr("created", self.language))
        self.sorting.grid(row=0, column=2, padx=(10, 0))

        self.summary = ctk.CTkLabel(main, text="", anchor=anchor)
        self.summary.grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 8))
        toolbar = ctk.CTkFrame(main, fg_color="transparent")
        toolbar.grid(row=2, column=0, sticky="ew", padx=20, pady=5)
        for column in range(6):
            toolbar.grid_columnconfigure(column, weight=1)
        actions = [
            ("add_url", self.open_add, ACCENT),
            ("start", lambda: self.command("start"), ACCENT),
            ("resume", lambda: self.command("resume"), ACCENT),
            ("pause", lambda: self.command("pause"), None),
            ("cancel", lambda: self.command("cancel"), None),
            ("restart", lambda: self.command("restart"), None),
            ("delete", self.delete_selected, DANGER),
            ("move_up", lambda: self.move(-1), None),
            ("move_down", lambda: self.move(1), None),
            ("start_all", lambda: self.downloads.command("start_all"), None),
            ("pause_all", lambda: self.downloads.command("pause_all"), None),
            ("open_folder", self.open_folder, None),
        ]
        for index, (key, callback, color) in enumerate(actions):
            options = (
                {"fg_color": color}
                if color
                else {
                    "fg_color": ("#E2E8F0", "#252938"),
                    "text_color": ("#1E293B", "#F8FAFC"),
                }
            )
            ctk.CTkButton(
                toolbar, text=tr(key, self.language), height=34,
                hover_color=ACCENT_HOVER if color == ACCENT else None,
                command=callback, **options,
            ).grid(row=index // 6, column=index % 6, padx=4, pady=3, sticky="ew")
        self.list_frame = ctk.CTkScrollableFrame(main, fg_color="transparent")
        self.list_frame.grid(row=3, column=0, sticky="nsew", padx=18, pady=(5, 18))
        self.list_frame.grid_columnconfigure(0, weight=1)

    def _bind_shortcuts(self) -> None:
        self.bind("<Control-n>", lambda _event: self.open_add())
        self.bind("<Control-p>", lambda _event: self.command("pause"))
        self.bind("<Control-r>", lambda _event: self.command("start"))
        self.bind("<Delete>", lambda _event: self.delete_selected())
        self.bind(
            "<Return>",
            lambda _event: self.open_details(self.selected_id) if self.selected_id else None,
        )

    def apply_language(self, language: Language) -> None:
        """Rebuild visible widgets immediately after the user changes language."""
        self.language = language
        self._set_title()
        self.tray.stop()
        for child in self.winfo_children():
            child.destroy()
        self.rows.clear()
        self._build()
        self.refresh_list()
        self.tray = self._create_tray()
        self.tray.start()

    def toggle_language(self) -> None:
        """Switch language immediately and remember it for the next launch."""
        language: Language = "fa" if self.language == "en" else "en"
        self.settings_service.update(language=language)
        self.apply_language(language)

    def set_filter(self, key: str, name: str) -> None:
        self.active_filter_key = key
        self.active_filter = "All Downloads" if key == "dashboard" else name
        self.heading.configure(text=tr(key, self.language))
        self.refresh_list()

    def _filtered(self) -> list[Download]:
        query = self.search.get().lower().strip()
        status_filters = {
            "Downloading": {DownloadStatus.DOWNLOADING, DownloadStatus.CONNECTING},
            "Queued": {DownloadStatus.QUEUED, DownloadStatus.SCHEDULED},
            "Completed": {DownloadStatus.COMPLETED},
            "Failed": {DownloadStatus.FAILED},
        }
        items = self.downloads.items()
        if self.active_filter in status_filters:
            items = [item for item in items if item.status in status_filters[self.active_filter]]
        elif self.active_filter not in {"All Downloads", "Dashboard", "History"}:
            items = [item for item in items if item.category == self.active_filter]
        if query:
            items = [
                item for item in items
                if query in item.filename.lower()
                or query in item.url.lower()
                or query in item.category.lower()
                or query in item.status.value
            ]
        sorters = {
            "filename": lambda item: item.filename.lower(),
            "status": lambda item: item.status.value,
            "progress": lambda item: item.progress or 0,
            "size": lambda item: item.total_size or -1,
            "created": lambda item: item.created_at,
        }
        sort_key = self.sort_display.get(self.sorting.get(), "created")
        return sorted(
            items, key=sorters[sort_key], reverse=sort_key in {"created", "progress", "size"},
        )

    def refresh_list(self) -> None:
        for row in self.rows.values():
            row.destroy()
        self.rows.clear()
        items = self._filtered()
        for index, item in enumerate(items):
            row = DownloadRow(
                self.list_frame, item, self.select, self.activate_download, self.language,
            )
            row.refresh(item, self.metrics.get(item.id))
            row.grid(row=index, column=0, sticky="ew", padx=4, pady=5)
            row.bind(
                "<Button-3>",
                lambda event, ident=item.id: self.context_menu(event, ident),
            )
            self.rows[item.id] = row
        if not items:
            empty = ctk.CTkLabel(
                self.list_frame, text=tr("empty", self.language),
                font=ctk.CTkFont(size=16), text_color=("#64748B", "#94A3B8"),
                justify="right" if is_rtl(self.language) else "left",
            )
            empty.grid(row=0, column=0, pady=100)
        all_items = self.downloads.items()
        active = sum(item.status == DownloadStatus.DOWNLOADING for item in all_items)
        queued = sum(
            item.status in {DownloadStatus.QUEUED, DownloadStatus.SCHEDULED}
            for item in all_items
        )
        completed = sum(item.status == DownloadStatus.COMPLETED for item in all_items)
        failed = sum(item.status == DownloadStatus.FAILED for item in all_items)
        total = sum(item.downloaded_size for item in all_items)
        speed_values = [data.get("speed", 0) for data in self.metrics.values()]
        aggregate = sum(
            float(value) for value in speed_values if isinstance(value, (int, float))
        )
        self.summary.configure(
            text=tr(
                "summary", self.language, active=active, queued=queued, completed=completed,
                failed=failed, total=format_bytes(total), speed=format_bytes(aggregate),
            ),
        )

    def select(self, download_id: str) -> None:
        self.selected_id = download_id
        for ident, row in self.rows.items():
            row.configure(
                border_color=ACCENT if ident == download_id else ("#E2E8F0", "#2A2E3A"),
                border_width=2 if ident == download_id else 1,
            )

    def command(self, name: str) -> None:
        if self.selected_id:
            self.downloads.command(name, self.selected_id)

    def open_add(self, url: str = "") -> None:
        self.deiconify()
        self.lift()
        AddDownloadDialog(self, self.downloads, url)

    def start_external_download(
        self, url: str, request_headers: dict[str, str] | None = None,
    ) -> None:
        """Resolve a browser-confirmed URL and start it with the saved defaults."""
        self.deiconify()
        self.lift()
        future = self.downloads.resolve_metadata(url, request_headers)

        def finish() -> None:
            if not future.done():
                self.after(100, finish)
                return
            try:
                metadata = future.result()
            except Exception as exc:
                messagebox.showerror(
                    tr("download_failed", self.language),
                    tr("resolve_error", self.language, error=str(exc)),
                    parent=self,
                )
                return
            self.downloads.add(
                metadata,
                self.settings_service.settings.default_download_dir,
                start_now=True,
                request_headers=request_headers,
            )

        self.after(100, finish)

    def move(self, delta: int) -> None:
        if self.selected_id:
            self.downloads.move(self.selected_id, delta)
            self.after(150, self.refresh_list)

    def activate_download(self, download_id: str | None) -> None:
        item = next(
            (value for value in self.downloads.items() if value.id == download_id), None,
        )
        if download_id and item and item.status == DownloadStatus.COMPLETED:
            self.select(download_id)
            self.open_file()
        else:
            self.open_details(download_id)

    def open_details(self, download_id: str | None) -> None:
        item = next(
            (value for value in self.downloads.items() if value.id == download_id), None,
        )
        if item:
            DetailsDialog(self, item, self.language, self.metrics.get(item.id))

    def open_settings(self) -> None:
        SettingsDialog(self, self.settings_service, self.apply_language)

    def open_folder(self) -> None:
        item = next(
            (value for value in self.downloads.items() if value.id == self.selected_id), None,
        )
        if not item:
            return
        try:
            if item.destination.exists():
                subprocess.run(["explorer", f"/select,{item.destination}"])
            elif item.destination.parent.exists():
                os.startfile(item.destination.parent)
            else:
                messagebox.showerror(
                    tr("open_folder", self.language), tr("folder_missing", self.language), parent=self,
                )
        except OSError as error:
            messagebox.showerror(
                tr("open_folder", self.language), tr("open_error", self.language, error=error), parent=self,
            )

    def open_file(self) -> None:
        item = next(
            (value for value in self.downloads.items() if value.id == self.selected_id), None,
        )
        if not item:
            return
        if item.status != DownloadStatus.COMPLETED or not item.destination.exists():
            messagebox.showerror(
                tr("open_file", self.language), tr("file_missing", self.language), parent=self,
            )
            return
        try:
            os.startfile(item.destination)
        except OSError as error:
            messagebox.showerror(
                tr("open_file", self.language), tr("open_error", self.language, error=error), parent=self,
            )

    def copy_url(self) -> None:
        item = next(
            (value for value in self.downloads.items() if value.id == self.selected_id), None,
        )
        if item:
            self.clipboard_clear()
            self.clipboard_append(item.url)

    def delete_selected(self, delete_file: bool = False) -> None:
        if not self.selected_id:
            return
        if self.settings_service.settings.confirm_file_delete:
            key = "delete_question" if delete_file else "remove_question"
            if not messagebox.askyesno(
                tr("remove_title", self.language), tr(key, self.language), parent=self,
            ):
                return
        self.downloads.delete(self.selected_id, delete_file=delete_file)
        self.selected_id = None

    def context_menu(self, event: object, download_id: str) -> None:
        self.select(download_id)
        menu = Menu(self, tearoff=False)
        actions = [
            ("start", lambda: self.command("start")),
            ("resume", lambda: self.command("resume")),
            ("pause", lambda: self.command("pause")),
            ("restart", lambda: self.command("restart")),
            ("cancel", lambda: self.command("cancel")),
            ("schedule", lambda: self.schedule(download_id)),
            ("open_file", self.open_file),
            ("open_folder", self.open_folder),
            ("copy_url", self.copy_url),
            ("properties", lambda: self.open_details(download_id)),
            ("remove_list", self.delete_selected),
            ("delete_file_remove", lambda: self.delete_selected(True)),
        ]
        for key, command in actions:
            menu.add_command(label=tr(key, self.language), command=command)
        menu.tk_popup(event.x_root, event.y_root)  # type: ignore[attr-defined]

    def _debounced_search(self, _event: object) -> None:
        if self._search_job is not None:
            self.after_cancel(self._search_job)
        self._search_job = self.after(250, self.refresh_list)

    def _poll(self) -> None:
        refresh = False
        while True:
            try:
                event = self.downloads.events.get_nowait()
            except queue.Empty:
                break
            if event.download_id and event.kind == "progress":
                self.metrics[event.download_id] = event.payload
            else:
                refresh = True
            if event.kind == "completed" and self.settings_service.settings.notify_completion:
                notify(
                    tr("download_completed", self.language),
                    str(event.payload.get("filename", tr("downloads", self.language))),
                )
            if event.kind == "failed" and self.settings_service.settings.notify_failure:
                notify(
                    tr("download_failed", self.language),
                    tr("transfer_failed", self.language),
                )
            if event.download_id in self.rows:
                item = next(
                    (
                        value for value in self.downloads.items()
                        if value.id == event.download_id
                    ),
                    None,
                )
                if item:
                    self.rows[event.download_id].refresh(
                        item, self.metrics.get(event.download_id),
                    )
        while True:
            try:
                message = self.instance.messages.get_nowait()
            except queue.Empty:
                break
            url = str(message.get("url", ""))
            raw_headers = message.get("headers", {})
            request_headers = (
                {str(key): str(value) for key, value in raw_headers.items()}
                if isinstance(raw_headers, dict) else {}
            )
            if url and bool(message.get("auto_start")):
                self.start_external_download(url, request_headers)
            else:
                self.open_add(url)
        if refresh:
            self.refresh_list()
        self.after(150, self._poll)

    def _poll_clipboard(self) -> None:
        if self.settings_service.settings.clipboard_monitoring:
            try:
                value = self.clipboard_get().strip()
                if value != self.last_clipboard and value.startswith(("http://", "https://")):
                    self.last_clipboard = value
                    self.open_add(value)
            except Exception:
                LOGGER.debug("Clipboard content was unavailable", exc_info=True)
        self.after(1000, self._poll_clipboard)

    def schedule(self, download_id: str) -> None:
        value = simpledialog.askstring(
            tr("schedule_title", self.language), tr("schedule_prompt", self.language), parent=self,
        )
        if not value:
            return
        try:
            when = datetime.strptime(value, "%Y-%m-%d %H:%M")
            self.downloads.schedule(download_id, when)
        except ValueError:
            messagebox.showerror(
                tr("invalid_schedule", self.language),
                tr("invalid_schedule", self.language),
                parent=self,
            )

    def show_window(self) -> None:
        self.deiconify()
        self.lift()
        self.focus_force()

    def close(self) -> None:
        if self.settings_service.settings.minimize_to_tray and self.tray.icon:
            self.withdraw()
            return
        self.exit_app()

    def exit_app(self) -> None:
        self.withdraw()
        self.tray.stop()
        self.downloads.shutdown()
        self.instance.stop()
        self.destroy()
