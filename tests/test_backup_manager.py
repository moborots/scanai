import tempfile
import unittest
import zipfile
from pathlib import Path
from threading import Event

from scanai.core.backup_manager import (
    BackupCancelledError,
    InvalidBackupError,
    create_backup,
    inspect_backup,
    restore_backup,
)


class BackupRestoreTests(unittest.TestCase):
    def test_backup_restore_round_trip(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            data = root / "appdata"
            data.mkdir()
            (data / "settings.json").write_text('{"theme":"dark"}', encoding="utf-8")
            docs = data / "documents"
            docs.mkdir()
            (docs / "note.txt").write_text("sample document", encoding="utf-8")

            backup = create_backup(data, root / "backup.zip")
            self.assertEqual(len(inspect_backup(backup)["files"]), 2)
            (data / "settings.json").write_text('{"theme":"light"}', encoding="utf-8")
            (docs / "note.txt").unlink()
            result = restore_backup(backup, data, create_safety_backup=True)

            self.assertEqual((data / "settings.json").read_text(encoding="utf-8"), '{"theme":"dark"}')
            self.assertEqual((data / "documents" / "note.txt").read_text(encoding="utf-8"), "sample document")
            self.assertTrue(result["safety_backup"])

    def test_checksum_tampering_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            data = root / "data"
            data.mkdir()
            (data / "hello.txt").write_text("original", encoding="utf-8")
            backup = create_backup(data, root / "backup.zip")
            changed = root / "changed.zip"
            with zipfile.ZipFile(backup, "r") as src, zipfile.ZipFile(changed, "w") as dst:
                for name in src.namelist():
                    payload = src.read(name)
                    if name == "app_data/hello.txt":
                        payload = b"tampered"
                    dst.writestr(name, payload)
            with self.assertRaises(InvalidBackupError):
                inspect_backup(changed)

    def test_existing_rollback_named_folder_is_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            data = root / "data"
            data.mkdir()
            (data / "value.txt").write_text("old", encoding="utf-8")
            backup = create_backup(data, root / "backup.zip")
            reserved = root / ".data.rollback"
            reserved.mkdir()
            (reserved / "keep.txt").write_text("do not delete", encoding="utf-8")

            (data / "value.txt").write_text("new", encoding="utf-8")
            restore_backup(backup, data, create_safety_backup=False)

            self.assertEqual((data / "value.txt").read_text(encoding="utf-8"), "old")
            self.assertEqual((reserved / "keep.txt").read_text(encoding="utf-8"), "do not delete")

    def test_cancelled_backup_does_not_publish_partial_archive(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            data = root / "data"
            data.mkdir()
            (data / "payload.txt").write_text("payload", encoding="utf-8")
            cancelled = Event()
            cancelled.set()
            target = root / "backup.zip"

            with self.assertRaises(BackupCancelledError):
                create_backup(data, target, cancel_event=cancelled)
            self.assertFalse(target.exists())

    def test_cancelled_restore_keeps_current_data_unchanged(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            data = root / "data"
            data.mkdir()
            (data / "value.txt").write_text("current", encoding="utf-8")
            source = root / "source"
            source.mkdir()
            (source / "value.txt").write_text("backup", encoding="utf-8")
            backup = create_backup(source, root / "backup.zip")
            cancelled = Event()
            cancelled.set()

            with self.assertRaises(BackupCancelledError):
                restore_backup(backup, data, cancel_event=cancelled)
            self.assertEqual((data / "value.txt").read_text(encoding="utf-8"), "current")

    def test_create_backup_reports_completion(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            data = root / "data"
            data.mkdir()
            (data / "value.txt").write_text("payload", encoding="utf-8")
            updates = []

            create_backup(data, root / "backup.zip", progress_callback=lambda value, message: updates.append(value))

            self.assertTrue(updates)
            self.assertEqual(updates[-1], 100)
            self.assertEqual(updates, sorted(updates))


if __name__ == "__main__":
    unittest.main()
