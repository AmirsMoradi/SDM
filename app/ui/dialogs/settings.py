"""Persistent, bilingual application settings dialog."""

from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from app.core.i18n import Language, is_rtl, tr
from app.services.settings_service import SettingsService
from app.services.startup_service import configure_startup


class SettingsDialog(ctk.CTkToplevel):
    def __init__(
        self, master: object, service: SettingsService,
        language_changed: Callable[[Language], None] | None = None,
    ) -> None:
        super().__init__(master)
        self.service = service
        self.language_changed = language_changed
        settings = service.settings
        self.language = settings.language
        self.title(tr("settings", self.language))
        self.geometry("760x650")
        self.transient(master)
        tabs = ctk.CTkTabview(self)
        tabs.pack(fill="both", expand=True, padx=18, pady=(18, 8))
        general = tabs.add(tr("general", self.language))
        downloads = tabs.add(tr("downloads", self.language))
        network = tabs.add(tr("network", self.language))
        speed = tabs.add(tr("speed", self.language))
        appearance = tabs.add(tr("appearance", self.language))
        for tab in (general, downloads, network, speed, appearance):
            tab.grid_columnconfigure(1, weight=1)

        self.folder = self._field(
            general, tr("default_folder", self.language), str(settings.default_download_dir), 0,
        )
        ctk.CTkButton(
            general, text=tr("browse", self.language), width=110, command=self.browse,
        ).grid(row=0, column=2, padx=8)
        self.clipboard = ctk.BooleanVar(value=settings.clipboard_monitoring)
        self.notify = ctk.BooleanVar(value=settings.notify_completion)
        self.notify_failure = ctk.BooleanVar(value=settings.notify_failure)
        self.startup = ctk.BooleanVar(value=settings.start_with_windows)
        self.minimize = ctk.BooleanVar(value=settings.minimize_to_tray)
        self.confirm = ctk.BooleanVar(value=settings.confirm_file_delete)
        checks = [
            (tr("start_windows", self.language), self.startup),
            (tr("minimize_tray", self.language), self.minimize),
            (tr("confirm_delete", self.language), self.confirm),
            (tr("monitor_clipboard", self.language), self.clipboard),
            (tr("notify_complete", self.language), self.notify),
            (tr("notify_fail", self.language), self.notify_failure),
        ]
        for row, (label, variable) in enumerate(checks, start=1):
            ctk.CTkCheckBox(general, text=label, variable=variable).grid(
                row=row, column=0, columnspan=3, padx=16, pady=9,
                sticky="e" if is_rtl(self.language) else "w",
            )

        self.connections = self._option(
            downloads, tr("default_connections", self.language),
            ["1", "2", "4", "8", "16"], str(settings.default_connections), 0,
        )
        self.concurrent = self._field(
            downloads, tr("max_downloads", self.language), str(settings.max_concurrent_downloads), 1,
        )
        self.retries = self._field(
            downloads, tr("retry_count", self.language), str(settings.retry_count), 2,
        )
        self.overwrite_values = {
            tr("rename", self.language): "rename",
            tr("overwrite", self.language): "overwrite",
        }
        current_overwrite = next(label for label, value in self.overwrite_values.items() if value == settings.overwrite_behavior)
        self.overwrite = self._option(
            downloads, tr("existing_file", self.language), list(self.overwrite_values), current_overwrite, 3,
        )
        self.user_agent = self._field(network, tr("user_agent", self.language), settings.user_agent, 0)
        self.connect_timeout = self._field(
            network, tr("connect_timeout", self.language), str(settings.connect_timeout), 1,
        )
        self.read_timeout = self._field(
            network, tr("read_timeout", self.language), str(settings.read_timeout), 2,
        )
        self.speed_limit = self._field(
            speed, tr("global_limit", self.language), str(settings.speed_limit_bps), 0,
        )
        self.local_speed = self._field(
            speed, tr("download_limit", self.language), str(settings.per_download_speed_limit_bps), 1,
        )
        self.theme_values = {
            tr("system", self.language): "System",
            tr("dark", self.language): "Dark",
            tr("light", self.language): "Light",
        }
        current_theme = next(label for label, value in self.theme_values.items() if value == settings.theme)
        self.theme = self._option(
            appearance, tr("theme", self.language), list(self.theme_values), current_theme, 0,
        )
        self.language_values: dict[str, Language] = {"English": "en", "فارسی": "fa"}
        current_language = next(label for label, value in self.language_values.items() if value == settings.language)
        self.language_menu = self._option(
            appearance, tr("language", self.language), list(self.language_values), current_language, 1,
        )
        ctk.CTkButton(
            self, text=tr("save_settings", self.language), command=self.save,
        ).pack(pady=(4, 18))

    def _field(self, parent: object, label: str, value: str, row: int) -> ctk.CTkEntry:
        anchor = "e" if is_rtl(self.language) else "w"
        ctk.CTkLabel(parent, text=label, anchor=anchor).grid(
            row=row, column=0, padx=16, pady=14, sticky="ew",
        )
        entry = ctk.CTkEntry(parent, width=370, justify="right" if is_rtl(self.language) else "left")
        entry.grid(row=row, column=1, padx=8, pady=14, sticky="ew")
        entry.insert(0, value)
        return entry

    def _option(
        self, parent: object, label: str, values: list[str], value: str, row: int,
    ) -> ctk.CTkOptionMenu:
        anchor = "e" if is_rtl(self.language) else "w"
        ctk.CTkLabel(parent, text=label, anchor=anchor).grid(
            row=row, column=0, padx=16, pady=14, sticky="ew",
        )
        option = ctk.CTkOptionMenu(parent, values=values, width=260)
        option.set(value)
        option.grid(row=row, column=1, padx=8, pady=14, sticky=anchor)
        return option

    def browse(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.folder.get(), parent=self)
        if chosen:
            self.folder.delete(0, "end")
            self.folder.insert(0, chosen)

    def save(self) -> None:
        selected_language = self.language_values[self.language_menu.get()]
        try:
            settings = self.service.update(
                default_download_dir=Path(self.folder.get()),
                clipboard_monitoring=self.clipboard.get(),
                notify_completion=self.notify.get(),
                notify_failure=self.notify_failure.get(),
                start_with_windows=self.startup.get(),
                minimize_to_tray=self.minimize.get(),
                confirm_file_delete=self.confirm.get(),
                default_connections=int(self.connections.get()),
                max_concurrent_downloads=int(self.concurrent.get()),
                retry_count=int(self.retries.get()),
                overwrite_behavior=self.overwrite_values[self.overwrite.get()],
                user_agent=self.user_agent.get(),
                connect_timeout=float(self.connect_timeout.get()),
                read_timeout=float(self.read_timeout.get()),
                speed_limit_bps=int(self.speed_limit.get()),
                per_download_speed_limit_bps=int(self.local_speed.get()),
                theme=self.theme_values[self.theme.get()],
                language=selected_language,
            )
            configure_startup(settings.start_with_windows)
        except (KeyError, ValueError, OSError):
            messagebox.showerror(
                tr("settings", self.language), tr("invalid_settings", self.language), parent=self,
            )
            return
        ctk.set_appearance_mode(settings.theme)
        changed = selected_language != self.language
        self.destroy()
        if changed and self.language_changed:
            self.language_changed(selected_language)
