"""Product identity and license dialog."""

import customtkinter as ctk

from app import __version__
from app.core.i18n import Language, tr
from app.ui.theme import ACCENT


class AboutDialog(ctk.CTkToplevel):
    def __init__(self, master: object, language: Language = "en") -> None:
        super().__init__(master)
        self.title(tr("about_title", language))
        self.geometry("460x340")
        self.resizable(False, False)
        self.transient(master)
        ctk.CTkLabel(
            self, text="↓", width=72, height=72, corner_radius=18, fg_color=ACCENT,
            text_color="white", font=ctk.CTkFont(size=38, weight="bold"),
        ).pack(pady=(28, 14))
        ctk.CTkLabel(self, text="SDM", font=ctk.CTkFont(size=25, weight="bold")).pack()
        ctk.CTkLabel(self, text=tr("app_name", language), font=ctk.CTkFont(size=15)).pack(pady=3)
        ctk.CTkLabel(
            self,
            text=f"{tr('version', language, version=__version__)}\n\n{tr('about_text', language)}",
            justify="center",
        ).pack(padx=24, pady=12)
        ctk.CTkButton(self, text=tr("close", language), command=self.destroy).pack(pady=10)
