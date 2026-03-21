"""Form editor for the selected :class:`~navit_osd_editor.model.osd_element.OsdElement`."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from navit_osd_editor.canvas.coordinate_widget import CoordinateWidget
from navit_osd_editor.core.coordinates import format_coordinate, parse_coordinate
from navit_osd_editor.model.osd_element import OsdElement
from navit_osd_editor.model.undo_stack import SetAttributeCommand, SetCoordinateCommand, UndoStack
from navit_osd_editor.settings import AppSettings


def navit_hex_to_qcolor(s: str) -> QColor | None:
    t = s.strip().lstrip("#")
    if len(t) == 6:
        try:
            r, g, b = int(t[0:2], 16), int(t[2:4], 16), int(t[4:6], 16)
            return QColor(r, g, b, 255)
        except ValueError:
            return None
    if len(t) == 8:
        try:
            r, g, b, a = int(t[0:2], 16), int(t[2:4], 16), int(t[4:6], 16), int(t[6:8], 16)
            return QColor(r, g, b, a)
        except ValueError:
            return None
    return None


def qcolor_to_navit_hex(c: QColor) -> str:
    return f"#{c.red():02x}{c.green():02x}{c.blue():02x}{c.alpha():02x}"


KNOWN = frozenset(
    {
        "type",
        "enabled",
        "x",
        "y",
        "w",
        "h",
        "background_color",
        "text_color",
        "src",
        "osd_configuration",
        "enable_expression",
    }
)


class PropertiesPanel(QWidget):
    def __init__(
        self,
        undo_stack: UndoStack,
        settings: AppSettings,
        on_modified: Callable[[], None],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._undo = undo_stack
        self._settings = settings
        self._on_modified = on_modified
        self._osd: OsdElement | None = None
        self._block = False
        self._cfg_updating = False
        self._cfg_bits: list[QCheckBox] = []
        self._cfg_spin: QSpinBox | None = None

        root = QVBoxLayout(self)
        self._placeholder = QLabel("No OSD element selected.")
        self._placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self._placeholder)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._form_host = QWidget()
        self._form = QFormLayout(self._form_host)
        self._scroll.setWidget(self._form_host)
        root.addWidget(self._scroll)
        self._scroll.hide()

        self.set_form_enabled(False)

    def set_form_enabled(self, on: bool) -> None:
        self._scroll.setEnabled(on)
        self._placeholder.setVisible(not on)
        self._scroll.setVisible(on)

    def set_selected(self, osd: OsdElement | None) -> None:
        self._osd = osd
        if osd is None:
            self.set_form_enabled(False)
            return
        self.set_form_enabled(True)
        self._block = True
        try:
            self._rebuild_form(osd)
        finally:
            self._block = False

    def _clear_layout(self, layout: QFormLayout) -> None:
        while layout.count():
            it = layout.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()

    def _rebuild_form(self, osd: OsdElement) -> None:
        self._clear_layout(self._form)
        self._cfg_bits.clear()

        w_type = QLineEdit(osd.osd_type)
        w_type.editingFinished.connect(lambda wt=w_type: self._commit_type(wt))
        self._form.addRow("type", w_type)

        w_en = QCheckBox("enabled")
        w_en.setChecked(True if osd.enabled is None else bool(osd.enabled))
        w_en.stateChanged.connect(lambda _s: self._commit_enabled(w_en))
        self._form.addRow(w_en)

        for axis, label in (("x", "x"), ("y", "y"), ("w", "w"), ("h", "h")):
            cw = CoordinateWidget(axis)
            coord = getattr(osd, label)
            cw.set_coordinate(coord)

            def _bind(f: str, box: CoordinateWidget) -> Callable[[], None]:
                def _go() -> None:
                    self._commit_coord(f, box)

                return _go

            cw.value_changed.connect(_bind(label, cw))
            self._form.addRow(label, cw)

        btn_bg = QPushButton()
        self._style_color_button(btn_bg, osd.attrs.get("background_color") or osd.element.get("background_color"))
        btn_bg.clicked.connect(lambda: self._pick_color("background_color", btn_bg))
        self._form.addRow("background_color", btn_bg)

        btn_fg = QPushButton()
        self._style_color_button(btn_fg, osd.attrs.get("text_color") or osd.element.get("text_color"))
        btn_fg.clicked.connect(lambda: self._pick_color("text_color", btn_fg))
        self._form.addRow("text_color", btn_fg)

        w_src = QLineEdit(osd.attrs.get("src") or osd.element.get("src") or "")
        btn_src = QPushButton("Browse…")
        btn_src.clicked.connect(lambda: self._browse_src(w_src))
        w_src.editingFinished.connect(lambda: self._commit_src(w_src))
        src_row = QWidget()
        hl = QHBoxLayout(src_row)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.addWidget(w_src)
        hl.addWidget(btn_src)
        self._form.addRow("src", src_row)

        raw_cfg = osd.attrs.get("osd_configuration") or osd.element.get("osd_configuration") or "0"
        try:
            cv = int(str(raw_cfg).strip(), 0)
        except ValueError:
            cv = 0
        sp = QSpinBox()
        sp.setRange(0, 0x7FFFFFFF)
        sp.setValue(min(cv & 0xFFFFFFFF, 0x7FFFFFFF))
        sp.editingFinished.connect(lambda: self._commit_osd_cfg(sp))
        self._cfg_spin = sp

        cfg_wrap = QWidget()
        cv_layout = QVBoxLayout(cfg_wrap)
        cv_layout.setContentsMargins(0, 0, 0, 0)
        cv_layout.addWidget(sp)
        cv_layout.addWidget(QLabel("bits 0–7"))
        bit_row = QWidget()
        br = QHBoxLayout(bit_row)
        br.setContentsMargins(0, 0, 0, 0)
        for i in range(8):
            cb = QCheckBox(str(i))
            cb.setChecked(bool((cv >> i) & 1))
            cb.toggled.connect(self._on_cfg_bit_changed)
            self._cfg_bits.append(cb)
            br.addWidget(cb)
        cv_layout.addWidget(bit_row)
        self._form.addRow("osd_configuration", cfg_wrap)

        w_expr = QLineEdit(osd.attrs.get("enable_expression") or osd.element.get("enable_expression") or "")
        w_expr.editingFinished.connect(lambda: self._commit_expr(w_expr))
        self._form.addRow("enable_expression", w_expr)

        extras = sorted((k for k in osd.attrs if k not in KNOWN), key=str.lower)
        for k in extras:
            le = QLineEdit(osd.attrs[k])
            le.editingFinished.connect(lambda kk=k, ed=le: self._commit_extra(kk, ed))
            self._form.addRow(k, le)

    def _on_cfg_bit_changed(self, _checked: bool = False) -> None:
        if self._cfg_updating or self._block or self._osd is None or self._cfg_spin is None:
            return
        v = 0
        for j, cbx in enumerate(self._cfg_bits):
            if cbx.isChecked():
                v |= 1 << j
        self._cfg_updating = True
        try:
            self._cfg_spin.setValue(v)
        finally:
            self._cfg_updating = False
        self._push_attr("osd_configuration", str(v))

    def _commit_type(self, w: QLineEdit) -> None:
        if self._block or self._osd is None:
            return
        self._push_attr("type", w.text().strip() or None)

    def _commit_enabled(self, w: QCheckBox) -> None:
        if self._block or self._osd is None:
            return
        self._push_attr("enabled", "yes" if w.isChecked() else "no")

    def _commit_coord(self, field: str, w: CoordinateWidget) -> None:
        if self._block or self._osd is None:
            return
        c = w.coordinate()
        old = getattr(self._osd, field)
        if c == old:
            return
        if field in ("w", "h") and c is not None:
            try:
                parse_coordinate(format_coordinate(c), axis=field)
            except ValueError:
                QMessageBox.warning(self, "Invalid size", f"Invalid {field} value.")
                return
        self._undo.push(SetCoordinateCommand(self._osd, field, c))
        self._on_modified()

    def _commit_src(self, w: QLineEdit) -> None:
        if self._block or self._osd is None:
            return
        t = w.text().strip()
        self._push_attr("src", t or None)

    def _commit_osd_cfg(self, sp: QSpinBox) -> None:
        if self._block or self._osd is None:
            return
        v = sp.value() & 0xFFFFFFFF
        self._cfg_updating = True
        try:
            for i, cb in enumerate(self._cfg_bits):
                cb.setChecked(bool((v >> i) & 1))
        finally:
            self._cfg_updating = False
        self._push_attr("osd_configuration", str(v))

    def _commit_expr(self, w: QLineEdit) -> None:
        if self._block or self._osd is None:
            return
        t = w.text().strip()
        self._push_attr("enable_expression", t or None)

    def _commit_extra(self, key: str, ed: QLineEdit) -> None:
        if self._block or self._osd is None:
            return
        t = ed.text().strip()
        self._push_attr(key, t or None)

    def _push_attr(self, name: str, value: str | None) -> None:
        if self._osd is None:
            return
        old = self._osd.element.get(name)
        if old == value or (old is None and value is None):
            return
        self._undo.push(SetAttributeCommand(self._osd, name, value))
        self._on_modified()

    def _style_color_button(self, btn: QPushButton, raw: str | None) -> None:
        if not raw:
            btn.setText("(none)")
            btn.setStyleSheet("")
            return
        qc = navit_hex_to_qcolor(raw)
        if qc is None:
            btn.setText(raw)
            btn.setStyleSheet("")
            return
        btn.setText(raw)
        lum = qc.lightness()
        fg = "#fff" if lum < 128 else "#000"
        btn.setStyleSheet(f"background-color: {qc.name(QColor.NameFormat.HexArgb)}; color: {fg};")

    def _pick_color(self, attr: str, btn: QPushButton) -> None:
        if self._osd is None:
            return
        cur = self._osd.attrs.get(attr) or self._osd.element.get(attr) or "#000000ff"
        qc = navit_hex_to_qcolor(cur) or QColor(0, 0, 0, 255)
        c = QColorDialog.getColor(qc, self, attr)
        if not c.isValid():
            return
        hx = qcolor_to_navit_hex(c)
        self._push_attr(attr, hx)
        self._style_color_button(btn, hx)

    def _browse_src(self, w_src: QLineEdit) -> None:
        if self._osd is None:
            return
        start = self._settings.icon_dir_path()
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Icon file",
            str(start),
            "Images (*.png *.xpm);;All files (*)",
        )
        if path:
            w_src.setText(path)
            self._push_attr("src", path)
