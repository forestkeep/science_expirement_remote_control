import os
import time
import logging
from pathlib import Path
from dataclasses import dataclass

from PyQt5.QtCore import QThread, pyqtSignal, QSettings, QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import QMessageBox, QWidget

logger = logging.getLogger(__name__)


@dataclass
class BufferStats:
    total_size_bytes: int
    total_files: int
    old_files: list[Path]
    old_size_bytes: int


class BufferScanWorker(QThread):
    """Фоновый поток для быстрого подсчёта объёма буферных файлов."""
    scan_finished = pyqtSignal(object)

    def __init__(self, buffer_dir: Path, max_age_days: int = 180, parent=None):
        super().__init__(parent)
        self.buffer_dir = buffer_dir
        self.max_age_days = max_age_days

    def run(self):
        if not self.buffer_dir.exists():
            return

        total_size = 0
        total_files = 0
        old_files: list[Path] = []
        old_size = 0
        cutoff_ts = time.time() - (self.max_age_days * 86400)

        try:
            with os.scandir(self.buffer_dir) as it:
                for entry in it:
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    try:
                        stat = entry.stat(follow_symlinks=False)
                        size = stat.st_size
                        total_size += size
                        total_files += 1

                        if stat.st_mtime < cutoff_ts:
                            old_files.append(Path(entry.path))
                            old_size += size
                    except OSError:
                        continue
        except OSError as e:
            logger.warning(f"Не удалось просканировать папку буферов: {e}")
            return

        self.scan_finished.emit(
            BufferStats(
                total_size_bytes=total_size,
                total_files=total_files,
                old_files=old_files,
                old_size_bytes=old_size,
            )
        )


def _format_size(size_bytes: int) -> str:
    for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}" if unit != "Б" else f"{size_bytes} Б"
        size_bytes /= 1024
    return f"{size_bytes:.1f} ПБ"


class BufferCleanupManager:
    """Менеджер проверки квоты и диалога очистки буферных файлов."""

    def __init__(
        self,
        parent: QWidget,
        buffer_dir: str | Path,
        settings: QSettings | None = None,
        quota_mb: float = 500.0,
        max_age_days: int = 180,
        remind_interval_days: int = 7,
    ):
        self.parent = parent
        self.buffer_dir = Path(buffer_dir)
        self.quota_bytes = int(quota_mb * (1024 ** 2))
        self.max_age_days = max_age_days
        self.remind_interval_sec = remind_interval_days * 86400

        self.settings = settings or QSettings(
            QSettings.IniFormat,
            QSettings.UserScope,
            "misis_lab",
            "buffer_cleanup",
        )
        self._worker: BufferScanWorker | None = None

    def check_in_background(self):
        """Запускает фоновую проверку, если не нажато «Напомнить позже»."""
        try:
            last_remind = float(self.settings.value("BufferCleanup/last_remind_ts", 0.0))
        except (TypeError, ValueError):
            last_remind = 0.0

        if time.time() - last_remind < self.remind_interval_sec:
            return

        self._worker = BufferScanWorker(self.buffer_dir, self.max_age_days, self.parent)
        self._worker.scan_finished.connect(self._on_scan_finished)
        self._worker.start()

    def _on_scan_finished(self, stats: BufferStats):
        if stats.total_size_bytes < self.quota_bytes or not stats.old_files:
            return

        msg = QMessageBox(self.parent)
        msg.setIcon(QMessageBox.Information)
        msg.setWindowTitle("Очистка резервных файлов данных")
        msg.setText(
            f"Папка буферных файлов с данными экспериментов занимает <b>{_format_size(stats.total_size_bytes)}</b> "
            f"({stats.total_files} файлов)."
        )
        msg.setInformativeText(
            f"Найдено {len(stats.old_files)} файлов старше {self.max_age_days} дней "
            f"(освободится {_format_size(stats.old_size_bytes)}).\n\n"
            f"Удалить старые буферные файлы?"
        )

        btn_clean = msg.addButton("Удалить старые", QMessageBox.AcceptRole)
        btn_open = msg.addButton("Открыть папку", QMessageBox.ActionRole)
        btn_later = msg.addButton("Напомнить позже", QMessageBox.RejectRole)
        msg.setDefaultButton(btn_later)

        msg.exec_()
        clicked = msg.clickedButton()

        if clicked == btn_clean:
            self._delete_files(stats.old_files)
        elif clicked == btn_open:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.buffer_dir)))
            # Не сохраняем last_remind_ts: при следующем старте проверим объём заново
        else:
            # Нажато «Напомнить позже» или крестик — не тревожим 7 дней
            self.settings.setValue("BufferCleanup/last_remind_ts", time.time())

    def _delete_files(self, files: list[Path]):
        deleted_count = 0
        freed_bytes = 0

        for file_path in files:
            try:
                size = file_path.stat().st_size
                file_path.unlink()
                deleted_count += 1
                freed_bytes += size
            except OSError as e:
                logger.warning(f"Не удалось удалить буфер {file_path}: {e}")

        logger.info(
            f"Очистка буферов: удалено {deleted_count} файлов, "
            f"освобождено {_format_size(freed_bytes)}"
        )
        QMessageBox.information(
            self.parent,
            "Очистка завершена",
            f"Удалено файлов: {deleted_count}\nОсвобождено: {_format_size(freed_bytes)}",
        )
