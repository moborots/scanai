import tempfile
import unittest
import zipfile
from pathlib import Path

from scanai.core.backup_manager import (
    create_backup, inspect_backup, restore_backup, InvalidBackupError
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


if __name__ == "__main__":
    unittest.main()
