"""Typed persistent application settings."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.i18n import Language
from app.core.paths import AppPaths


class AppSettings(BaseModel):
    model_config = ConfigDict(validate_assignment=True)

    default_download_dir: Path = Field(default_factory=lambda: AppPaths.discover().downloads)
    max_concurrent_downloads: int = Field(default=3, ge=1, le=20)
    default_connections: Literal[1, 2, 4, 8, 16] = 8
    speed_limit_bps: int = Field(default=0, ge=0)
    per_download_speed_limit_bps: int = Field(default=0, ge=0)
    theme: Literal["System", "Dark", "Light"] = "System"
    language: Language = "en"
    start_with_windows: bool = False
    minimize_to_tray: bool = False
    confirm_file_delete: bool = True
    clipboard_monitoring: bool = False
    notify_completion: bool = True
    notify_failure: bool = True
    retry_count: int = Field(default=4, ge=0, le=20)
    retry_base_delay: float = Field(default=1.0, ge=0.1, le=60)
    connect_timeout: float = Field(default=30.0, ge=1, le=300)  # DNS + TCP + TLS
    read_timeout: float = Field(default=60.0, ge=1, le=600)
    user_agent: str = ""  # empty: send a current browser User-Agent
    # auto: try VPN/proxy/direct per host; vpn: system proxy or tunnel only;
    # direct: bypass proxy and full-tunnel VPN; manual: proxy_url only.
    proxy_mode: Literal["auto", "vpn", "direct", "manual"] = "auto"
    proxy_url: str = ""

    @field_validator("proxy_url")
    @classmethod
    def validate_proxy(cls, value: str) -> str:
        from urllib.parse import urlsplit
        value = value.strip()
        if value:
            parsed = urlsplit(value)
            if parsed.scheme not in {"http", "https", "socks5", "socks5h"} or not parsed.hostname or not parsed.port:
                raise ValueError("Proxy must include http://, https:// or socks5:// and a port")
        return value
    overwrite_behavior: Literal["rename", "overwrite"] = "rename"

    @field_validator("default_download_dir", mode="before")
    @classmethod
    def expand_directory(cls, value: object) -> str:
        return str(Path(str(value)).expanduser())
