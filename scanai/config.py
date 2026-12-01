"""Centralized application paths for Mobo ScanAI."""
from __future__ import annotations

import os
from pathlib import Path


APP_NAME = "MoboScanAI"


def get_app_data_dir() -> Path:
    """Return the per-user writable data directory.

    On Windows this uses %LOCALAPPDATA%; on other platforms it follows
    the XDG data-directory convention.
    """
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    path = base / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_default_backup_dir() -> Path:
    """Return the default user-visible backup directory."""
    documents = Path.home() / "Documents"
    return documents / "MoboScanAI" / "Backups"


APP_DATA_DIR = get_app_data_dir()
DEFAULT_BACKUP_DIR = get_default_backup_dir()
