import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from scanai.ui.backup_restore_page import BackupRestorePage, BackupWorker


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
            self.assertEqual(page.progress.maximum(), 100)
            self.assertFalse(page.cancel_button.isEnabled())
            page.close()

    def test_catalog_displays_backup_metadata_and_stores_selected_path(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            backups = root / "backups"
            backups.mkdir()
            backup = backups / "sample.zip"
            backup.write_bytes(b"sample backup")
            page = BackupRestorePage(data_dir=root / "data", backup_dir=backups)

            self.assertEqual(page.table.rowCount(), 1)
            self.assertEqual(page.table.item(0, 0).text(), "sample.zip")
            self.assertIn("B", page.table.item(0, 1).text())
            self.assertEqual(
                page.table.item(0, 0).data(Qt.ItemDataRole.UserRole),
                str(backup),
            )
            page.close()

    def test_worker_creates_backup_off_the_ui_thread_and_reports_progress(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            data = root / "data"
            data.mkdir()
            (data / "note.txt").write_text("hello", encoding="utf-8")
            worker = BackupWorker("create", root / "worker.zip", data)
            results = []
            progress = []
            errors = []
            worker.succeeded.connect(
                lambda value: results.append(value), Qt.ConnectionType.DirectConnection
            )
            worker.progress.connect(
                lambda value: progress.append(value), Qt.ConnectionType.DirectConnection
            )
            worker.failed.connect(
                lambda value: errors.append(value), Qt.ConnectionType.DirectConnection
            )

            worker.start()
            self.assertTrue(worker.wait(10000), "Backup worker did not finish in time.")
            self.assertFalse(errors)
            self.assertEqual(len(results), 1)
            self.assertTrue((root / "worker.zip").is_file())
            self.assertEqual(progress[-1], 100)

    def test_worker_can_be_cancelled_before_start(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            data = root / "data"
            data.mkdir()
            worker = BackupWorker("create", root / "cancelled.zip", data)
            cancelled = []
            worker.cancelled.connect(
                lambda: cancelled.append(True), Qt.ConnectionType.DirectConnection
            )
            worker.cancel()
            worker.start()
            self.assertTrue(worker.wait(10000), "Cancelled worker did not finish in time.")
            self.assertEqual(cancelled, [True])
            self.assertFalse((root / "cancelled.zip").exists())


if __name__ == "__main__":
    unittest.main()
