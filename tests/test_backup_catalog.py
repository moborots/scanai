import tempfile
import unittest
from pathlib import Path

from scanai.core.backup_catalog import format_size, list_backup_files


class BackupCatalogTests(unittest.TestCase):
    def test_format_size(self):
        self.assertEqual(format_size(0), "0 B")
        self.assertEqual(format_size(1024), "1.0 KB")

    def test_lists_only_zip_files_newest_first(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            older = root / "older.zip"
            newer = root / "newer.ZIP"
            other = root / "notes.txt"
            older.write_bytes(b"a")
            newer.write_bytes(b"b")
            other.write_text("ignore", encoding="utf-8")
            # Ensure deterministic ordering without sleeping.
            import os
            os.utime(older, (100, 100))
            os.utime(newer, (200, 200))
            self.assertEqual(list_backup_files(root), [newer, older])

    def test_missing_folder_is_empty(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(list_backup_files(Path(temp) / "missing"), [])


if __name__ == "__main__":
    unittest.main()
