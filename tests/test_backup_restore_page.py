import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
from scanai.ui.backup_restore_page import BackupRestorePage


class BackupRestorePageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_page_initializes_and_shows_empty_backup_catalog(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            page = BackupRestorePage(data_dir=root / "data", backup_dir=root / "backups")
            self.assertEqual(page.table.rowCount(), 0)
            self.assertTrue((root / "backups").is_dir())
            page.close()


if __name__ == "__main__":
    unittest.main()
