from pathlib import Path

import pytest

from app.core.enums import DownloadStatus, validate_transition
from app.core.i18n import status_text, tr
from app.downloader.progress import ProgressTracker
from app.downloader.range_support import create_segments
from app.downloader.retry import RetryPolicy
from app.services.category_service import detect_category
from app.utils.filesystem import sanitize_filename, unique_path


def test_segment_calculation_is_gapless(tmp_path: Path) -> None:
    segments = create_segments(1003, 8, tmp_path / "file.part")
    assert segments[0].start_byte == 0
    assert segments[-1].end_byte == 1002
    assert sum(segment.expected_size or 0 for segment in segments) == 1003
    assert all(left.end_byte + 1 == right.start_byte for left, right in zip(segments, segments[1:], strict=False))


def test_state_transitions_reject_completed_restart() -> None:
    validate_transition(DownloadStatus.QUEUED, DownloadStatus.CONNECTING)
    with pytest.raises(ValueError):
        validate_transition(DownloadStatus.COMPLETED, DownloadStatus.DOWNLOADING)


def test_retry_backoff_is_bounded() -> None:
    policy = RetryPolicy(attempts=5, base_delay=1, maximum_delay=8)
    assert [policy.delay(index) for index in range(6)] == [1, 2, 4, 8, 8, 8]


def test_filename_safety_and_duplicates(tmp_path: Path) -> None:
    assert sanitize_filename(r"..\..\CON.txt") == "_CON.txt"
    first = unique_path(tmp_path, "archive.tar.gz")
    first.touch()
    assert unique_path(tmp_path, "archive.tar.gz").name == "archive (1).tar.gz"


@pytest.mark.parametrize(("name", "category"), [("movie.mkv", "Video"), ("book.pdf", "Documents"), ("setup.msi", "Programs"), ("data.bin", "Other")])
def test_category_detection(name: str, category: str) -> None:
    assert detect_category(name) == category


def test_persian_translation_and_status_are_available() -> None:
    assert tr("switch_language", "fa") == "English"
    assert tr("switch_language", "en") != "English"
    assert tr("add_download", "fa") == "افزودن دانلود"
    assert status_text("downloading", "fa") == "در حال دانلود"
    assert "زمان" in tr("eta", "fa")


def test_progress_tracker_calculates_smoothed_eta(monkeypatch: pytest.MonkeyPatch) -> None:
    moments = iter([0.0, 2.0])
    monkeypatch.setattr("app.downloader.progress.monotonic", lambda: next(moments))
    tracker = ProgressTracker(0)
    metrics = tracker.sample(100, 1_000)
    assert metrics["speed"] == pytest.approx(50.0)
    assert metrics["average_speed"] == pytest.approx(50.0)
    assert metrics["eta"] == pytest.approx(18.0)
