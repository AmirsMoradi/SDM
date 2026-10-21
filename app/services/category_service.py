"""File category detection."""

from pathlib import Path

CATEGORIES = {
    "Video": {".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v", ".wmv", ".flv", ".ts", ".3gp"},
    "Audio": {".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".opus", ".wma"},
    "Documents": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".epub", ".csv"},
    "Programs": {".exe", ".msi", ".msix", ".apk", ".iso", ".dmg", ".appx"},
    "Compressed": {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".zst"},
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg"},
}


def detect_category(filename: str, mime_type: str | None = None) -> str:
    suffix = Path(filename).suffix.lower()
    for category, extensions in CATEGORIES.items():
        if suffix in extensions:
            return category
    if mime_type:
        major = mime_type.partition("/")[0].lower()
        return {"video": "Video", "audio": "Audio", "image": "Images"}.get(major, "Other")
    return "Other"
