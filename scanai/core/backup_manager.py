"""Portable, integrity-checked backup and restore for Mobo ScanAI."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import uuid4

FORMAT_NAME = "mobo-scanai-backup"
FORMAT_VERSION = 1
MANIFEST_NAME = "manifest.json"
EXCLUDED_DIRS = {"__pycache__", ".cache", "cache", "tmp", "temp", "backups"}
CHUNK_SIZE = 1024 * 1024


class BackupError(Exception):
    """Base exception for backup/restore failures."""


class InvalidBackupError(BackupError):
    """Raised when an archive is malformed, unsafe, or fails integrity checks."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def _iter_data_files(root: Path):
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(root)
        if any(part.lower() in EXCLUDED_DIRS for part in relative.parts):
            continue
        yield path, relative.as_posix()


def create_backup(
    app_data_dir: str | Path,
    output_path: str | Path,
    *,
    metadata: dict[str, Any] | None = None,
) -> Path:
    """Create an atomic ZIP backup of the application data directory."""
    source = Path(app_data_dir).expanduser().resolve()
    target = Path(output_path).expanduser().resolve()
    if not source.exists() or not source.is_dir():
        raise BackupError(f"Application data directory does not exist: {source}")
    if target == source or source in target.parents:
        raise BackupError("Backup file must be outside the application data directory.")
    target.parent.mkdir(parents=True, exist_ok=True)

    files = list(_iter_data_files(source))
    manifest_files = [
        {"path": rel, "size": path.stat().st_size, "sha256": _sha256(path)}
        for path, rel in files
    ]
    manifest = {
        "format": FORMAT_NAME,
        "format_version": FORMAT_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "application": "Mobo ScanAI",
        "metadata": metadata or {},
        "files": manifest_files,
    }

    fd, temp_name = tempfile.mkstemp(prefix=f".{target.stem}.", suffix=".tmp", dir=target.parent)
    os.close(fd)
    temporary = Path(temp_name)
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            archive.writestr(MANIFEST_NAME, json.dumps(manifest, ensure_ascii=False, indent=2))
            for path, relative in files:
                archive.write(path, f"app_data/{relative}")
        os.replace(temporary, target)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return target


def inspect_backup(backup_path: str | Path) -> dict[str, Any]:
    """Validate archive structure and checksums, then return its manifest."""
    archive_path = Path(backup_path).expanduser().resolve()
    if not archive_path.is_file():
        raise InvalidBackupError(f"Backup file not found: {archive_path}")
    try:
        with zipfile.ZipFile(archive_path, "r") as archive:
            names = archive.namelist()
            if MANIFEST_NAME not in names:
                raise InvalidBackupError("manifest.json is missing.")
            if len(names) != len(set(names)):
                raise InvalidBackupError("Archive contains duplicate file entries.")
            for name in names:
                member = PurePosixPath(name)
                if member.is_absolute() or ".." in member.parts or "\\" in name:
                    raise InvalidBackupError(f"Unsafe archive path: {name}")
                if name != MANIFEST_NAME and not name.startswith("app_data/"):
                    raise InvalidBackupError(f"Unexpected archive entry: {name}")

            manifest = json.loads(archive.read(MANIFEST_NAME).decode("utf-8"))
            if manifest.get("format") != FORMAT_NAME:
                raise InvalidBackupError("This is not a Mobo ScanAI backup.")
            if manifest.get("format_version") != FORMAT_VERSION:
                raise InvalidBackupError("Unsupported backup format version.")
            declared = manifest.get("files")
            if not isinstance(declared, list):
                raise InvalidBackupError("Invalid manifest file list.")

            expected_names = {MANIFEST_NAME}
            for item in declared:
                relative = item.get("path", "")
                safe = PurePosixPath(relative)
                if not relative or safe.is_absolute() or ".." in safe.parts or "\\" in relative:
                    raise InvalidBackupError(f"Unsafe manifest path: {relative}")
                member_name = f"app_data/{safe.as_posix()}"
                if member_name in expected_names:
                    raise InvalidBackupError(f"Duplicate manifest path: {relative}")
                expected_names.add(member_name)
                if member_name not in names:
                    raise InvalidBackupError(f"Missing file in archive: {relative}")
                if archive.getinfo(member_name).file_size != item.get("size"):
                    raise InvalidBackupError(f"File size mismatch: {relative}")
                digest = hashlib.sha256()
                with archive.open(member_name) as stream:
                    while chunk := stream.read(CHUNK_SIZE):
                        digest.update(chunk)
                if digest.hexdigest() != item.get("sha256"):
                    raise InvalidBackupError(f"Checksum mismatch: {relative}")
            if set(names) != expected_names:
                raise InvalidBackupError("Archive contains undeclared files.")
            return manifest
    except InvalidBackupError:
        raise
    except (OSError, zipfile.BadZipFile, json.JSONDecodeError, KeyError, TypeError) as exc:
        raise InvalidBackupError(f"Cannot read backup: {exc}") from exc


def restore_backup(
    backup_path: str | Path,
    app_data_dir: str | Path,
    *,
    create_safety_backup: bool = True,
) -> dict[str, Any]:
    """Restore a validated backup using a staged directory swap.

    Close ScanAI and its database connections before calling this function.
    """
    backup = Path(backup_path).expanduser().resolve()
    destination = Path(app_data_dir).expanduser().resolve()
    manifest = inspect_backup(backup)
    destination.parent.mkdir(parents=True, exist_ok=True)

    safety_backup = None
    if create_safety_backup and destination.exists() and any(destination.iterdir()):
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        safety_dir = destination.parent / "backups"
        safety_dir.mkdir(parents=True, exist_ok=True)
        safety_backup = create_backup(destination, safety_dir / f"pre-restore-{stamp}.zip")

    stage = Path(tempfile.mkdtemp(prefix=".scanai-restore-", dir=destination.parent))
    # Never reuse or delete a pre-existing rollback directory: it may contain
    # the only recoverable copy from an earlier interrupted restore.
    rollback = destination.parent / f".{destination.name}.rollback-{uuid4().hex}"
    moved_current = False
    try:
        with zipfile.ZipFile(backup, "r") as archive:
            for item in manifest["files"]:
                relative = PurePosixPath(item["path"])
                output = stage.joinpath(*relative.parts)
                output.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(f"app_data/{relative.as_posix()}") as src, output.open("wb") as dst:
                    shutil.copyfileobj(src, dst, CHUNK_SIZE)

        if destination.exists():
            destination.rename(rollback)
            moved_current = True
        stage.rename(destination)
        if moved_current:
            shutil.rmtree(rollback)
        return {
            "restored_to": str(destination),
            "file_count": len(manifest["files"]),
            "created_at": manifest.get("created_at"),
            "safety_backup": str(safety_backup) if safety_backup else None,
        }
    except Exception as exc:
        if moved_current and not destination.exists() and rollback.exists():
            rollback.rename(destination)
        raise BackupError(f"Restore failed; rollback attempted: {exc}") from exc
    finally:
        if stage.exists():
            shutil.rmtree(stage, ignore_errors=True)
