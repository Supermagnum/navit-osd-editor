"""Palette of OSD types draggable onto the canvas (grouped by category)."""

from __future__ import annotations

from PyQt6.QtCore import QByteArray, Qt
from PyQt6.QtGui import QColor, QDrag, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QAbstractItemView, QListWidget, QListWidgetItem, QToolBox

from navit_osd_editor.core.osd_types import (
    fill_rgb_for_type,
    palette_entries_by_category,
    type_meta,
)

MIME_OSD_TYPE = "application/x-navit-osd-type"


class _PaletteListWidget(QListWidget):
    """Single-category list with drag-out of OSD type MIME data."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setAlternatingRowColors(True)

    def startDrag(self, supportedActions: Qt.DropAction) -> None:
        item = self.currentItem()
        if item is None:
            return
        typ = item.data(Qt.ItemDataRole.UserRole)
        if not typ:
            return
        from PyQt6.QtCore import QMimeData

        drag = QDrag(self)
        md = QMimeData()
        md.setData(MIME_OSD_TYPE, QByteArray(str(typ).encode("utf-8")))
        drag.setMimeData(md)
        r, g, b = fill_rgb_for_type(str(typ))
        pm = QPixmap(32, 32)
        pm.fill(QColor(r, g, b))
        drag.setPixmap(pm)
        drag.exec(supportedActions)


class PaletteWidget(QToolBox):
    """Registered OSD types in a :class:`QToolBox` (one page per category)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.refresh_types()

    def refresh_types(self) -> None:
        while self.count() > 0:
            w = self.widget(0)
            self.removeItem(0)
            if w is not None:
                w.deleteLater()
        for category, pairs in palette_entries_by_category():
            lw = _PaletteListWidget(self)
            for name, _label in pairs:
                meta = type_meta(name)
                it = QListWidgetItem(f"{meta.label} ({name})")
                it.setData(Qt.ItemDataRole.UserRole, name)
                pm = QPixmap(20, 20)
                pm.fill(Qt.GlobalColor.transparent)
                p = QPainter(pm)
                r, g, b = meta.fill_rgb
                p.fillRect(0, 0, 20, 20, QColor(r, g, b))
                p.end()
                it.setIcon(QIcon(pm))
                lw.addItem(it)
            self.addItem(lw, category)
