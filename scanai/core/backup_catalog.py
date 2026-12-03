"""Small, UI-independent helpers for listing local ScanAI backups."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path


def format_size(size: int) -> str:
    value = float(max(0, size))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


def list_backup_files(directory: str | Path) -> list[Path]:
    """Return ZIP files in a directory, newest first."""
    root = Path(directory).expanduser()
    if not root.is_dir():
        return []
    return sorted(
        (item for item in root.iterdir() if item.is_file() and item.suffix.lower() == ".zip"),
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    )


def format_modified_time(path: str | Path) -> str:
    return datetime.fromtimestamp(Path(path).stat().st_mtime).astimezone().strftime("%Y-%m-%d %H:%M")
