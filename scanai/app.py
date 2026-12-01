"""Initial Mobo ScanAI desktop application entry point."""
from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication, QMainWindow, QTabWidget

from scanai.ui.backup_restore_page import BackupRestorePage


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Mobo ScanAI")
        self.resize(1100, 720)
        tabs = QTabWidget()
        tabs.addTab(BackupRestorePage(), "Backup & Restore")
        self.setCentralWidget(tabs)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Mobo ScanAI")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
