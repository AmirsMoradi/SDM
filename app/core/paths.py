"""Windows-aware application paths."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class AppPaths:
    root: Path
    database: Path
    logs: Path
    temporary: Path
    downloads: Path

    @classmethod
    def discover(cls) -> AppPaths:
        local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        root = local / "SurenaDownloadManager"
        downloads = Path.home() / "Downloads"
        return cls(root, root / "sdm.db", root / "logs", root / "temp", downloads)

    def create(self) -> None:
        for directory in (self.root, self.logs, self.temporary, self.downloads):
            directory.mkdir(parents=True, exist_ok=True)
