"""File category detection."""

from pathlib import Path

CATEGORIES = {
    "Video": {".mp4", ".mkv", ".avi", ".mov", ".webm"},
    "Audio": {".mp3", ".wav", ".flac", ".aac", ".ogg"},
    "Documents": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt"},
    "Programs": {".exe", ".msi", ".msix"},
    "Compressed": {".zip", ".rar", ".7z", ".tar", ".gz"},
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
