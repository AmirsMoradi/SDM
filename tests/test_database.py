from pathlib import Path

from app.core.config import AppSettings
from app.core.enums import DownloadStatus
from app.database.engine import Database
from app.database.repositories.downloads import DownloadRepository
from app.database.repositories.settings import SettingsRepository
from app.models.download import Download


def test_download_and_segment_round_trip(tmp_path: Path) -> None:
    database = Database(tmp_path / "test.db")
    database.initialize()
    repository = DownloadRepository(database)
    item = Download(
        "id-1", "https://example.test/a", "a.bin", tmp_path / "a.bin", tmp_path / "a.part",
        request_headers={"Referer": "https://example.test/page", "Cookie": "session=test"},
    )
    repository.save(item)
    loaded = repository.get("id-1")
    assert loaded is not None and loaded.filename == "a.bin"
    assert loaded.request_headers == {
        "Referer": "https://example.test/page", "Cookie": "session=test",
    }
    loaded.status = DownloadStatus.PAUSED
    loaded.downloaded_size = 42
    repository.save(loaded)
    assert repository.get("id-1").downloaded_size == 42  # type: ignore[union-attr]
    database.close()


def test_settings_persistence(tmp_path: Path) -> None:
    database = Database(tmp_path / "settings.db")
    database.initialize()
    repository = SettingsRepository(database)
    settings = AppSettings(default_connections=4, clipboard_monitoring=True, language="fa")
    repository.save(settings)
    loaded = repository.load()
    assert loaded.default_connections == 4
    assert loaded.clipboard_monitoring is True
    assert loaded.language == "fa"
    database.close()
