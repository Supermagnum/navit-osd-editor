"""QApplication bootstrap and main window."""

from __future__ import annotations

import sys
import traceback

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication, QMessageBox

from navit_osd_editor.main_window import MainWindow
from navit_osd_editor.settings import AppSettings


def _fallback_icon() -> QIcon:
    """Small grid icon in Navit-style blues (used when no theme icon is set)."""
    pm = QPixmap(32, 32)
    pm.fill(QColor(240, 245, 250))
    p = QPainter(pm)
    p.setPen(Qt.PenStyle.NoPen)
    c1, c2 = QColor(72, 132, 214), QColor(40, 90, 170)
    for row in range(4):
        for col in range(4):
            p.setBrush(c1 if (row + col) % 2 == 0 else c2)
            p.drawRect(col * 8, row * 8, 8, 8)
    p.end()
    return QIcon(pm)


def run_app() -> int:
    try:
        from importlib.metadata import PackageNotFoundError, version

        app_ver = version("navit-osd-editor")
    except (ImportError, PackageNotFoundError):
        app_ver = "0.0.0"

    app = QApplication(sys.argv)
    app.setApplicationName("navit-osd-editor")
    app.setOrganizationName("navit-gps")
    app.setApplicationVersion(app_ver)
    app.setWindowIcon(_fallback_icon())

    _prev_hook = sys.excepthook

    def _excepthook(exc_type, exc, tb) -> None:
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            QMessageBox.critical(None, "Unhandled error", text[:8000])
        except Exception:
            pass
        _prev_hook(exc_type, exc, tb)

    sys.excepthook = _excepthook

    settings = AppSettings()
    win = MainWindow(settings)
    win.show()
    settings.restore_geometry(win)
    return int(app.exec())
