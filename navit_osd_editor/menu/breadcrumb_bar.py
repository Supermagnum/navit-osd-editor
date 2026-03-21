"""Clickable breadcrumb for the internal menu path (root to selected screen)."""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from navit_osd_editor.model.menu_model import MenuModel


class MenuBreadcrumbBar(QWidget):
    """Shows path segments; clicking a segment selects that screen in the tree."""

    segment_clicked = pyqtSignal(str)

    def __init__(self, model: MenuModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._model = model
        self._row = QHBoxLayout(self)
        self._row.setContentsMargins(4, 2, 4, 2)
        self._muted = QColor(120, 120, 120)
        self._widgets: list[QWidget] = []

    def set_model(self, model: MenuModel) -> None:
        self._model = model

    def _clear_row(self) -> None:
        for w in self._widgets:
            w.deleteLater()
        self._widgets.clear()
        while self._row.count():
            it = self._row.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()

    def clear(self) -> None:
        self._clear_row()

    def set_screen(self, screen_name: str | None) -> None:
        self._clear_row()
        if not screen_name:
            return
        sc = self._model.get(screen_name)
        if sc is None:
            return

        path = self._model.path_to_screen(screen_name)
        unreachable = path is None
        if unreachable:
            segments = [(screen_name, sc.title or screen_name)]
        else:
            segments = []
            for n in path:
                s = self._model.get(n)
                segments.append((n, (s.title if s else "") or n))

        muted_style = f"color: {self._muted.name()};"

        if unreachable:
            lab = QLabel("[Unreachable]")
            lab.setStyleSheet(muted_style)
            self._row.addWidget(lab)
            self._widgets.append(lab)
            self._add_sep(muted_style)
            self._add_segment_button(segments[0][0], segments[0][1], muted_style)
            self._row.addStretch(1)
            return

        if sc.screen_type == "runtime_dialog":
            lab = QLabel("[Runtime]")
            lab.setStyleSheet(muted_style)
            self._row.addWidget(lab)
            self._widgets.append(lab)
            self._add_sep(muted_style)

        for i, (sn, title) in enumerate(segments):
            self._add_segment_button(sn, title, "")
            if i < len(segments) - 1:
                self._add_sep("")
        self._row.addStretch(1)

    def _add_sep(self, style: str) -> None:
        s = QLabel("  \u203a  ")
        if style:
            s.setStyleSheet(style)
        self._row.addWidget(s)
        self._widgets.append(s)

    def _add_segment_button(self, screen_name: str, title: str, extra_style: str) -> None:
        btn = QPushButton(title)
        btn.setFlat(True)
        btn.setStyleSheet(f"text-align: left;{extra_style}")
        sn = screen_name

        def _go() -> None:
            self.segment_clicked.emit(sn)

        btn.clicked.connect(_go)
        self._row.addWidget(btn)
        self._widgets.append(btn)
