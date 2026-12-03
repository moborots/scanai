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
from threading import Event
from typing import Any, Callable
from uuid import uuid4

FORMAT_NAME = "mobo-scanai-backup"
FORMAT_VERSION = 1
MANIFEST_NAME = "manifest.json"
EXCLUDED_DIRS = {"__pycache__", ".cache", "cache", "tmp", "temp", "backups"}
CHUNK_SIZE = 1024 * 1024
MAX_MANIFEST_SIZE = 10 * 1024 * 1024

ProgressCallback = Callable[[int, str], None]


class BackupError(Exception):
    """Base exception for backup/restore failures."""


class InvalidBackupError(BackupError):
    """Raised when an archive is malformed, unsafe, or fails integrity checks."""


class BackupCancelledError(BackupError):
    """Raised when a cancellable backup/restore operation is cancelled."""


def _check_cancel(cancel_event: Event | None) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise BackupCancelledError("Operation cancelled by user.")


def _report_progress(callback: ProgressCallback | None, value: int, message: str) -> None:
    if callback is not None:
        callback(max(0, min(100, int(value))), message)


def _safe_relative_path(value: Any) -> PurePosixPath:
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value:
        raise InvalidBackupError(f"Unsafe archive path: {value!r}")
    path = PurePosixPath(value)
    if (
        path.is_absolute()
        or ".." in path.parts
        or not path.parts
        or path.as_posix() != value
        or ":" in path.parts[0]
    ):
        raise InvalidBackupError(f"Unsafe archive path: {value}")
    return path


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
    progress_callback: ProgressCallback | None = None,
    cancel_event: Event | None = None,
) -> Path:
    """Create an atomic ZIP backup, reporting progress and allowing cancellation."""
    _check_cancel(cancel_event)
    source = Path(app_data_dir).expanduser().resolve()
    target = Path(output_path).expanduser().resolve()
    if not source.exists() or not source.is_dir():
        raise BackupError(f"Application data directory does not exist: {source}")
    if target == source or source in target.parents:
        raise BackupError("Backup file must be outside the application data directory.")
    target.parent.mkdir(parents=True, exist_ok=True)

    files = list(_iter_data_files(source))
    weights = [max(path.stat().st_size, 1) for path, _ in files]
    total_work = max(sum(weights), 1)
    completed_work = 0
    manifest_files = []
    _report_progress(progress_callback, 0, "Preparing backup…")

    # Hash in chunks so cancellation remains responsive for large files.
    for (path, relative), weight in zip(files, weights):
        _check_cancel(cancel_event)
        size = path.stat().st_size
        digest = hashlib.sha256()
        bytes_read = 0
        with path.open("rb") as stream:
            while chunk := stream.read(CHUNK_SIZE):
                _check_cancel(cancel_event)
                digest.update(chunk)
                bytes_read += len(chunk)
                _report_progress(
                    progress_callback,
                    int(45 * (completed_work + bytes_read) / total_work),
                    f"Checking files: {relative}",
                )
        if size == 0:
            completed_work += 1
        else:
            completed_work += bytes_read
        manifest_files.append({"path": relative, "size": size, "sha256": digest.hexdigest()})
        _report_progress(
            progress_callback,
            int(45 * completed_work / total_work),
            f"Checked: {relative}",
        )

    manifest = {
        "format": FORMAT_NAME,
        "format_version": FORMAT_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "application": "Mobo ScanAI",
        "metadata": metadata or {},
        "files": manifest_files,
    }

    _check_cancel(cancel_event)
    fd, temp_name = tempfile.mkstemp(prefix=f".{target.stem}.", suffix=".tmp", dir=target.parent)
    os.close(fd)
    temporary = Path(temp_name)
    try:
        with zipfile.ZipFile(
            temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
        ) as archive:
            archive.writestr(MANIFEST_NAME, json.dumps(manifest, ensure_ascii=False, indent=2))
            completed_work = 0
            for (path, relative), weight in zip(files, weights):
                _check_cancel(cancel_event)
                bytes_read = 0
                with path.open("rb") as source_stream, archive.open(
                    f"app_data/{relative}", "w"
                ) as archive_stream:
                    while chunk := source_stream.read(CHUNK_SIZE):
                        _check_cancel(cancel_event)
                        archive_stream.write(chunk)
                        bytes_read += len(chunk)
                        _report_progress(
                            progress_callback,
                            45 + int(50 * (completed_work + bytes_read) / total_work),
                            f"Compressing: {relative}",
                        )
                if path.stat().st_size == 0:
                    completed_work += 1
                else:
                    completed_work += bytes_read
                _report_progress(
                    progress_callback,
                    45 + int(50 * completed_work / total_work),
                    f"Added: {relative}",
                )

        _check_cancel(cancel_event)
        _report_progress(progress_callback, 99, "Finalizing backup…")
        os.replace(temporary, target)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise

    _report_progress(progress_callback, 100, "Backup completed.")
    return target


def inspect_backup(
    backup_path: str | Path,
    *,
    progress_callback: ProgressCallback | None = None,
    cancel_event: Event | None = None,
) -> dict[str, Any]:
    """Validate archive structure and checksums, then return its manifest."""
    _check_cancel(cancel_event)
    archive_path = Path(backup_path).expanduser().resolve()
    if not archive_path.is_file():
        raise InvalidBackupError(f"Backup file not found: {archive_path}")
    try:
        with zipfile.ZipFile(archive_path, "r") as archive:
            _check_cancel(cancel_event)
            names = archive.namelist()
            if MANIFEST_NAME not in names:
                raise InvalidBackupError("manifest.json is missing.")
            if len(names) != len(set(names)):
                raise InvalidBackupError("Archive contains duplicate file entries.")

            for name in names:
                _check_cancel(cancel_event)
                if name == MANIFEST_NAME:
                    continue
                if not name.startswith("app_data/"):
                    raise InvalidBackupError(f"Unexpected archive entry: {name}")
                _safe_relative_path(name[len("app_data/"):])

            manifest_info = archive.getinfo(MANIFEST_NAME)
            if manifest_info.file_size > MAX_MANIFEST_SIZE:
                raise InvalidBackupError("Backup manifest is too large.")
            manifest = json.loads(archive.read(MANIFEST_NAME).decode("utf-8"))
            if not isinstance(manifest, dict) or manifest.get("format") != FORMAT_NAME:
                raise InvalidBackupError("This is not a Mobo ScanAI backup.")
            if manifest.get("format_version") != FORMAT_VERSION:
                raise InvalidBackupError("Unsupported backup format version.")
            declared = manifest.get("files")
            if not isinstance(declared, list):
                raise InvalidBackupError("Invalid manifest file list.")

            expected_names = {MANIFEST_NAME}
            validated_items = []
            total_work = 0
            for item in declared:
                if not isinstance(item, dict):
                    raise InvalidBackupError("Invalid manifest file entry.")
                relative = item.get("path")
                safe = _safe_relative_path(relative)
                size = item.get("size")
                digest_value = item.get("sha256")
                if not isinstance(size, int) or size < 0:
                    raise InvalidBackupError(f"Invalid file size: {relative}")
                if (
                    not isinstance(digest_value, str)
                    or len(digest_value) != 64
                    or any(char not in "0123456789abcdef" for char in digest_value.lower())
                ):
                    raise InvalidBackupError(f"Invalid checksum: {relative}")

                member_name = f"app_data/{safe.as_posix()}"
                if member_name in expected_names:
                    raise InvalidBackupError(f"Duplicate manifest path: {relative}")
                expected_names.add(member_name)
                if member_name not in names:
                    raise InvalidBackupError(f"Missing file in archive: {relative}")
                info = archive.getinfo(member_name)
                if info.file_size != size:
                    raise InvalidBackupError(f"File size mismatch: {relative}")
                validated_items.append((item, member_name, max(size, 1)))
                total_work += max(size, 1)

            if set(names) != expected_names:
                raise InvalidBackupError("Archive contains undeclared files.")

            completed_work = 0
            total_work = max(total_work, 1)
            _report_progress(progress_callback, 0, "Validating backup…")
            for item, member_name, weight in validated_items:
                _check_cancel(cancel_event)
                digest = hashlib.sha256()
                bytes_read = 0
                with archive.open(member_name) as stream:
                    while chunk := stream.read(CHUNK_SIZE):
                        _check_cancel(cancel_event)
                        digest.update(chunk)
                        bytes_read += len(chunk)
                        _report_progress(
                            progress_callback,
                            int(100 * (completed_work + bytes_read) / total_work),
                            f"Verifying: {item['path']}",
                        )
                if bytes_read == 0:
                    completed_work += 1
                else:
                    completed_work += bytes_read
                if digest.hexdigest() != item["sha256"]:
                    raise InvalidBackupError(f"Checksum mismatch: {item['path']}")
                _report_progress(
                    progress_callback,
                    int(100 * completed_work / total_work),
                    f"Verified: {item['path']}",
                )

            _check_cancel(cancel_event)
            _report_progress(progress_callback, 100, "Backup is valid.")
            return manifest
    except (InvalidBackupError, BackupCancelledError):
        raise
    except (OSError, zipfile.BadZipFile, json.JSONDecodeError, KeyError, TypeError, AttributeError) as exc:
        raise InvalidBackupError(f"Cannot read backup: {exc}") from exc


def restore_backup(
    backup_path: str | Path,
    app_data_dir: str | Path,
    *,
    create_safety_backup: bool = True,
    progress_callback: ProgressCallback | None = None,
    cancel_event: Event | None = None,
) -> dict[str, Any]:
    """Restore a validated backup using a staged directory swap.

    Close ScanAI and its database connections before calling this function.
    Cancellation is supported during validation and staging. The final
    directory swap is deliberately non-cancellable to preserve consistency.
    """
    _check_cancel(cancel_event)
    backup = Path(backup_path).expanduser().resolve()
    destination = Path(app_data_dir).expanduser().resolve()

    def report_validation(value: int, message: str) -> None:
        _report_progress(progress_callback, int(value * 0.2), f"Validation: {message}")

    manifest = inspect_backup(
        backup, progress_callback=report_validation, cancel_event=cancel_event
    )
    destination.parent.mkdir(parents=True, exist_ok=True)

    safety_backup = None
    if create_safety_backup and destination.exists() and any(destination.iterdir()):
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        safety_dir = destination.parent / "backups"
        safety_dir.mkdir(parents=True, exist_ok=True)

        def report_safety(value: int, message: str) -> None:
            _report_progress(progress_callback, 20 + int(value * 0.2), f"Safety backup: {message}")

        safety_backup = create_backup(
            destination,
            safety_dir / f"pre-restore-{stamp}.zip",
            progress_callback=report_safety,
            cancel_event=cancel_event,
        )
    else:
        _report_progress(progress_callback, 40, "Safety backup not required.")

    _check_cancel(cancel_event)
    stage = Path(tempfile.mkdtemp(prefix=".scanai-restore-", dir=destination.parent))
    # Never reuse or delete a pre-existing rollback directory: it may contain
    # the only recoverable copy from an earlier interrupted restore.
    rollback = destination.parent / f".{destination.name}.rollback-{uuid4().hex}"
    moved_current = False
    try:
        total_work = max(sum(max(int(item["size"]), 1) for item in manifest["files"]), 1)
        completed_work = 0
        with zipfile.ZipFile(backup, "r") as archive:
            for item in manifest["files"]:
                _check_cancel(cancel_event)
                relative = _safe_relative_path(item["path"])
                output = stage.joinpath(*relative.parts)
                output.parent.mkdir(parents=True, exist_ok=True)
                bytes_written = 0
                with archive.open(f"app_data/{relative.as_posix()}") as source_stream, output.open("wb") as target_stream:
                    while chunk := source_stream.read(CHUNK_SIZE):
                        _check_cancel(cancel_event)
                        target_stream.write(chunk)
                        bytes_written += len(chunk)
                        _report_progress(
                            progress_callback,
                            40 + int(55 * (completed_work + bytes_written) / total_work),
                            f"Restoring: {relative.as_posix()}",
                        )
                if bytes_written == 0:
                    completed_work += 1
                else:
                    completed_work += bytes_written
                _report_progress(
                    progress_callback,
                    40 + int(55 * completed_work / total_work),
                    f"Staged: {relative.as_posix()}",
                )

        _check_cancel(cancel_event)
        _report_progress(progress_callback, 98, "Finalizing restore; cancellation is paused during the atomic swap.")
        if destination.exists():
            destination.rename(rollback)
            moved_current = True
        stage.rename(destination)
        if moved_current:
            shutil.rmtree(rollback, ignore_errors=True)
        _report_progress(progress_callback, 100, "Restore completed.")
        return {
            "restored_to": str(destination),
            "file_count": len(manifest["files"]),
            "created_at": manifest.get("created_at"),
            "safety_backup": str(safety_backup) if safety_backup else None,
        }
    except BackupCancelledError:
        if moved_current and not destination.exists() and rollback.exists():
            rollback.rename(destination)
        raise
    except Exception as exc:
        if moved_current and not destination.exists() and rollback.exists():
            rollback.rename(destination)
        raise BackupError(f"Restore failed; rollback attempted: {exc}") from exc
    finally:
        if stage.exists():
            shutil.rmtree(stage, ignore_errors=True)
