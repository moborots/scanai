"""PySide6 Backup & Restore page with background work and cancellation."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from threading import Event

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from scanai.config import APP_DATA_DIR, DEFAULT_BACKUP_DIR
from scanai.core.backup_catalog import format_modified_time, format_size, list_backup_files
from scanai.core.backup_manager import (
    BackupCancelledError,
    create_backup,
    inspect_backup,
    restore_backup,
)


class BackupWorker(QThread):
    succeeded = Signal(object)
    failed = Signal(str)
    status = Signal(str)
    progress = Signal(int)
    cancelled = Signal()

    def __init__(self, operation: str, backup_path: Path, data_dir: Path):
        super().__init__()
        self.operation = operation
        self.backup_path = backup_path
        self.data_dir = data_dir
        self.cancel_event = Event()

    def cancel(self) -> None:
        """Request cancellation; the core checks the event between file chunks."""
        self.cancel_event.set()

    def _report_progress(self, value: int, message: str) -> None:
        self.progress.emit(value)
        self.status.emit(message)

    def run(self) -> None:
        try:
            if self.operation == "create":
                self.status.emit("در حال آماده‌سازی نسخه پشتیبان…")
                result = create_backup(
                    self.data_dir,
                    self.backup_path,
                    progress_callback=self._report_progress,
                    cancel_event=self.cancel_event,
                )
                self.succeeded.emit({"backup": str(result)})
            elif self.operation == "inspect":
                self.status.emit("در حال بررسی سلامت فایل پشتیبان…")
                result = inspect_backup(
                    self.backup_path,
                    progress_callback=self._report_progress,
                    cancel_event=self.cancel_event,
                )
                self.succeeded.emit({"manifest": result})
            elif self.operation == "restore":
                self.status.emit("در حال آماده‌سازی بازیابی…")
                result = restore_backup(
                    self.backup_path,
                    self.data_dir,
                    create_safety_backup=True,
                    progress_callback=self._report_progress,
                    cancel_event=self.cancel_event,
                )
                self.succeeded.emit({"restore": result})
            else:
                raise ValueError(f"Unknown operation: {self.operation}")
        except BackupCancelledError:
            self.cancelled.emit()
        except Exception as exc:  # surfaced in the UI
            self.failed.emit(str(exc))


class BackupRestorePage(QWidget):
    """Backup management page; all archive I/O runs in a QThread."""

    def __init__(self, data_dir: Path = APP_DATA_DIR, backup_dir: Path = DEFAULT_BACKUP_DIR, parent=None):
        super().__init__(parent)
        self.data_dir = Path(data_dir)
        self.backup_dir = Path(backup_dir)
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self._worker: BackupWorker | None = None
        self._restore_after_inspect: Path | None = None
        self._build_ui()
        self.refresh_backups()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        heading = QLabel("پشتیبان‌گیری و بازیابی")
        heading.setObjectName("pageTitle")
        root.addWidget(heading)

        description = QLabel(
            "از اطلاعات برنامه نسخه پشتیبان بسازید یا یک نسخه معتبر را بازیابی کنید. "
            "هنگام بازیابی، تمام اطلاعات فعلی پوشه داده برنامه جایگزین می‌شود."
        )
        description.setWordWrap(True)
        root.addWidget(description)

        actions = QHBoxLayout()
        self.location_label = QLabel(f"محل بکاپ: {self.backup_dir}")
        self.location_label.setWordWrap(True)
        self.location_label.setToolTip(str(self.backup_dir))
        self.choose_folder_button = QPushButton("انتخاب مسیر بکاپ")
        self.choose_folder_button.clicked.connect(self.choose_backup_folder)
        self.create_button = QPushButton("ساخت بکاپ دستی")
        self.create_button.clicked.connect(self.create_backup)
        self.restore_button = QPushButton("اعتبارسنجی و بازیابی")
        self.restore_button.clicked.connect(self.validate_selected_backup)
        self.refresh_button = QPushButton("به‌روزرسانی فهرست")
        self.refresh_button.clicked.connect(self.refresh_backups)
        self.cancel_button = QPushButton("لغو عملیات")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel_operation)
        actions.addWidget(self.location_label, 1)
        actions.addWidget(self.choose_folder_button)
        actions.addWidget(self.create_button)
        actions.addWidget(self.restore_button)
        actions.addWidget(self.refresh_button)
        actions.addWidget(self.cancel_button)
        root.addLayout(actions)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["نام فایل", "اندازه", "آخرین تغییر"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        root.addWidget(self.table, 1)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.hide()
        root.addWidget(self.progress)
        self.status_label = QLabel("آماده")
        root.addWidget(self.status_label)

    def refresh_backups(self) -> None:
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        backups = list_backup_files(self.backup_dir)
        self.table.setRowCount(len(backups))
        for row, path in enumerate(backups):
            values = (path.name, format_size(path.stat().st_size), format_modified_time(path))
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, str(path))
                self.table.setItem(row, column, item)
        self.table.resizeColumnsToContents()
        self.status_label.setText(f"{len(backups)} فایل پشتیبان پیدا شد.")

    def choose_backup_folder(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, "انتخاب پوشه پشتیبان", str(self.backup_dir))
        if selected:
            try:
                new_directory = Path(selected)
                new_directory.mkdir(parents=True, exist_ok=True)
                self.backup_dir = new_directory
                self.location_label.setText(f"محل بکاپ: {self.backup_dir}")
                self.location_label.setToolTip(str(self.backup_dir))
                self.refresh_backups()
            except OSError as exc:
                QMessageBox.critical(self, "خطای مسیر بکاپ", str(exc))

    def create_backup(self) -> None:
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        filename = f"scanai-backup-{datetime.now().strftime('%Y%m%d-%H%M%S')}.zip"
        target, _ = QFileDialog.getSaveFileName(
            self, "ذخیره نسخه پشتیبان", str(self.backup_dir / filename), "ZIP Backup (*.zip)"
        )
        if target:
            if not target.lower().endswith(".zip"):
                target += ".zip"
            self._start_worker("create", Path(target))

    def validate_selected_backup(self) -> None:
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        if item is None:
            QMessageBox.information(self, "انتخاب بکاپ", "ابتدا یک فایل پشتیبان از فهرست انتخاب کنید.")
            return
        path = Path(item.data(Qt.ItemDataRole.UserRole))
        self._restore_after_inspect = None
        self._start_worker("inspect", path)

    def _start_worker(self, operation: str, path: Path) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        self._set_busy(True)
        self.progress.setValue(0)
        worker = BackupWorker(operation, path, self.data_dir)
        self._worker = worker
        worker.status.connect(self.status_label.setText)
        worker.progress.connect(self.progress.setValue)
        worker.succeeded.connect(lambda result, op=operation, p=path: self._on_success(op, p, result))
        worker.failed.connect(self._on_failure)
        worker.cancelled.connect(self._on_cancelled)
        worker.finished.connect(self._on_worker_finished)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def cancel_operation(self) -> None:
        if self._worker is None or not self._worker.isRunning():
            return
        self.cancel_button.setEnabled(False)
        self.status_label.setText("درخواست لغو ثبت شد؛ در حال توقف ایمن عملیات…")
        self._worker.cancel()

    def _on_worker_finished(self) -> None:
        self._worker = None
        self._set_busy(False)
        pending = self._restore_after_inspect
        self._restore_after_inspect = None
        if pending is not None:
            # Start only after the inspection thread has fully stopped.
            self._start_worker("restore", pending)

    def _on_success(self, operation: str, path: Path, result: dict) -> None:
        if operation == "create":
            QMessageBox.information(self, "پشتیبان‌گیری", f"نسخه پشتیبان ساخته شد:\n{result['backup']}")
            self.refresh_backups()
        elif operation == "inspect":
            manifest = result["manifest"]
            created = manifest.get("created_at", "نامشخص")
            count = len(manifest.get("files", []))
            answer = QMessageBox.warning(
                self,
                "تأیید نهایی بازیابی",
                f"فایل پشتیبان معتبر است.\nتاریخ: {created}\nتعداد فایل‌ها: {count}\n\n"
                "هشدار مهم: تمام محتوای پوشه داده فعلی برنامه با اطلاعات این نسخه جایگزین می‌شود. "
                "قبل از جایگزینی، یک نسخه پشتیبان اضطراری از اطلاعات فعلی ساخته خواهد شد.\n\n"
                "آیا مطمئن هستید که می‌خواهید ادامه دهید؟",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes:
                self._restore_after_inspect = path
            else:
                self.status_label.setText("بازیابی لغو شد.")
        elif operation == "restore":
            details = result["restore"]
            safety = details.get("safety_backup") or "نیازی به بکاپ اضطراری نبود."
            QMessageBox.information(
                self,
                "بازیابی کامل شد",
                f"تعداد فایل‌های بازیابی‌شده: {details['file_count']}\n"
                f"بکاپ اضطراری: {safety}\n\n"
                "برای بارگذاری مجدد اطلاعات، برنامه را دوباره اجرا کنید.",
            )
            self.refresh_backups()

    def _on_failure(self, message: str) -> None:
        self.status_label.setText("عملیات با خطا متوقف شد.")
        QMessageBox.critical(self, "خطا", message)

    def _on_cancelled(self) -> None:
        self.status_label.setText("عملیات لغو شد؛ اطلاعات اصلی تغییر نکرد.")

    def _set_busy(self, busy: bool) -> None:
        self.progress.setVisible(busy)
        self.cancel_button.setEnabled(busy)
        for button in (
            self.choose_folder_button,
            self.create_button,
            self.restore_button,
            self.refresh_button,
        ):
            button.setEnabled(not busy)

    def closeEvent(self, event) -> None:
        if self._worker is not None and self._worker.isRunning():
            QMessageBox.warning(
                self,
                "عملیات در حال اجرا",
                "تا پایان عملیات، برنامه بسته نمی‌شود. در صورت نیاز ابتدا «لغو عملیات» را بزنید.",
            )
            event.ignore()
            return
        event.accept()
