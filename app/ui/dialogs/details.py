"""Download properties and segment state dialog."""

import customtkinter as ctk

from app.core.i18n import Language, is_rtl, status_text, tr
from app.models.download import Download
from app.utils.formatters import format_bytes, format_eta


class DetailsDialog(ctk.CTkToplevel):
    def __init__(
        self, master: object, item: Download, language: Language = "en",
        metrics: dict[str, object] | None = None,
    ) -> None:
        super().__init__(master)
        anchor = "ne" if is_rtl(language) else "nw"
        text_anchor = "e" if is_rtl(language) else "w"
        justify = "right" if is_rtl(language) else "left"
        self.title(tr("details_title", language, filename=item.filename))
        self.geometry("700x540")
        self.transient(master)
        tabs = ctk.CTkTabview(self)
        tabs.pack(fill="both", expand=True, padx=18, pady=18)
        general = tabs.add(tr("general", language))
        progress = tabs.add(tr("progress", language))
        connections = tabs.add(tr("connections", language))
        headers = tabs.add(tr("headers", language))
        history = tabs.add(tr("history", language))
        fields = [
            (tr("url", language), item.url),
            (tr("resolved_url", language), item.final_url or "—"),
            (tr("filename", language), item.filename),
            (tr("destination", language), str(item.destination)),
            (tr("size", language), format_bytes(item.total_size)),
            (tr("mime_type", language), item.mime_type or tr("unknown", language)),
            (tr("created", language), item.created_at.isoformat(sep=" ", timespec="seconds")),
        ]
        general.grid_columnconfigure(1, weight=1)
        for row, (label, value) in enumerate(fields):
            ctk.CTkLabel(general, text=f"{label}:", font=ctk.CTkFont(weight="bold"), anchor=text_anchor).grid(
                row=row, column=0, padx=12, pady=8, sticky="ew",
            )
            ctk.CTkLabel(general, text=value, anchor=text_anchor, wraplength=470, justify=justify).grid(
                row=row, column=1, padx=12, pady=8, sticky="ew",
            )
        speed_value = (metrics or {}).get("speed", 0)
        average_value = (metrics or {}).get("average_speed", 0)
        eta_value = (metrics or {}).get("eta")
        speed = float(speed_value) if isinstance(speed_value, (int, float)) else 0.0
        average = float(average_value) if isinstance(average_value, (int, float)) else 0.0
        eta = float(eta_value) if isinstance(eta_value, (int, float)) else None
        remaining = (
            max(0, item.total_size - item.downloaded_size)
            if item.total_size is not None
            else None
        )
        ctk.CTkLabel(
            progress,
            text=(
                f"{tr('status', language)}: {status_text(item.status.value, language)}\n"
                f"{tr('downloaded', language)}: {format_bytes(item.downloaded_size)} / {format_bytes(item.total_size)}\n"
                f"{tr('remaining', language)}: {format_bytes(remaining)}\n"
                f"{tr('progress', language)}: {(item.progress or 0) * 100:.1f}%\n"
                f"{tr('current_speed', language)}: {format_bytes(speed)}/s\n"
                f"{tr('average_speed', language)}: {format_bytes(average)}/s\n"
                f"{tr('eta', language)}: {format_eta(eta)}"
            ),
            justify=justify, font=ctk.CTkFont(size=15),
        ).pack(anchor=anchor, padx=20, pady=20)
        for segment in item.segments:
            total = segment.expected_size
            percent = (segment.downloaded_bytes / total * 100) if total else 0
            ctk.CTkLabel(
                connections,
                text=f"{tr('connection', language)} {segment.index + 1}     {percent:.1f}%     {status_text(segment.status.value, language)}",
                anchor=text_anchor,
            ).pack(fill="x", padx=20, pady=6)
        ctk.CTkLabel(
            headers, text=f"ETag: {item.etag or '—'}\nLast-Modified: {item.last_modified or '—'}", justify=justify,
        ).pack(anchor=anchor, padx=20, pady=20)
        ctk.CTkLabel(
            history,
            text=(
                f"{tr('created', language)}: {item.created_at}\n"
                f"{tr('started', language)}: {item.started_at or '—'}\n"
                f"{tr('completed', language)}: {item.completed_at or '—'}\n"
                f"{tr('error', language)}: {item.error_message or '—'}"
            ),
            justify=justify, wraplength=580,
        ).pack(anchor=anchor, padx=20, pady=20)
