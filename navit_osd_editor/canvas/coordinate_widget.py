"""Line edit for Navit OSD coordinate strings (px, negative px, percent)."""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QLineEdit

from navit_osd_editor.core.coordinates import Coordinate, format_coordinate, parse_coordinate


class CoordinateWidget(QLineEdit):
    """Validates ``10``, ``-10``, ``5%`` style input; applies green/red border."""

    value_changed = pyqtSignal()

    def __init__(self, axis: str, parent=None) -> None:
        super().__init__(parent)
        self._axis = axis
        self._coord: Coordinate | None = None
        self.textEdited.connect(self._on_edit)
        self.editingFinished.connect(self._on_finish)

    def axis(self) -> str:
        return self._axis

    def coordinate(self) -> Coordinate | None:
        return self._coord

    def set_coordinate(self, c: Coordinate | None) -> None:
        self._coord = c
        if c is None:
            self.clear()
        else:
            self.setText(format_coordinate(c))
        self._update_style(self._parse_current() is not None or self.text().strip() == "")

    def _parse_current(self) -> Coordinate | None:
        t = self.text().strip()
        if not t:
            return None
        try:
            return parse_coordinate(t, axis=self._axis)
        except ValueError:
            return None

    def _on_edit(self, _t: str) -> None:
        ok = self._parse_current() is not None or self.text().strip() == ""
        self._update_style(ok)

    def _on_finish(self) -> None:
        c = self._parse_current()
        if c is not None or self.text().strip() == "":
            self._coord = c
            self._update_style(True)
            self.value_changed.emit()

    def _update_style(self, ok: bool) -> None:
        col = "#2e7d32" if ok else "#c62828"
        self.setStyleSheet(f"QLineEdit {{ border: 2px solid {col}; }}")

    def commit_if_valid(self) -> bool:
        c = self._parse_current()
        if c is None and self.text().strip() != "":
            return False
        self._coord = c
        self.value_changed.emit()
        return True
