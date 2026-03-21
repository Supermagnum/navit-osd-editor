"""Edit :class:`~navit_osd_editor.settings.AppSettings` (descriptor dirs, icon dir)."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from navit_osd_editor.settings import AppSettings


class PreferencesDialog(QDialog):
    def __init__(self, settings: AppSettings, parent=None) -> None:
        super().__init__(parent)
        self._settings = settings
        self.setWindowTitle("Preferences")
        root = QVBoxLayout(self)

        root.addWidget(
            QLabel(
                "Plugin descriptor directories (each tree is scanned recursively for *.json; "
                "build/.git/venv-style folders are skipped)"
            )
        )
        row = QWidget()
        hl = QHBoxLayout(row)
        hl.setContentsMargins(0, 0, 0, 0)
        self._list_dirs = QListWidget()
        self._list_dirs.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        for d in settings.descriptor_dirs():
            if d.strip():
                self._list_dirs.addItem(d)
        btn_add = QPushButton("Add…")
        btn_add.clicked.connect(self._add_dir)
        btn_rm = QPushButton("Remove")
        btn_rm.clicked.connect(self._remove_dir)
        hl.addWidget(self._list_dirs, stretch=1)
        bv = QVBoxLayout()
        bv.addWidget(btn_add)
        bv.addWidget(btn_rm)
        hl.addLayout(bv)
        root.addWidget(row)

        form = QFormLayout()
        self._icon_edit = QLineEdit(settings.icon_dir())
        btn_icon = QPushButton("Browse…")
        btn_icon.clicked.connect(self._browse_icon)
        ir = QWidget()
        irl = QHBoxLayout(ir)
        irl.setContentsMargins(0, 0, 0, 0)
        irl.addWidget(self._icon_edit)
        irl.addWidget(btn_icon)
        form.addRow("Icon directory", ir)
        root.addLayout(form)

        bb = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        bb.accepted.connect(self._on_ok)
        bb.rejected.connect(self.reject)
        root.addWidget(bb)

    def _add_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Descriptor directory")
        if path:
            self._list_dirs.addItem(path)

    def _remove_dir(self) -> None:
        row = self._list_dirs.currentRow()
        if row >= 0:
            self._list_dirs.takeItem(row)

    def _browse_icon(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Icon directory", self._icon_edit.text() or str(Path.home()))
        if path:
            self._icon_edit.setText(path)

    def _on_ok(self) -> None:
        dirs: list[str] = []
        for i in range(self._list_dirs.count()):
            t = self._list_dirs.item(i).text().strip()
            if t:
                dirs.append(t)
        self._settings.set_descriptor_dirs(dirs)
        self._settings.set_icon_dir(self._icon_edit.text().strip())
        p = self.parent()
        if isinstance(p, QMainWindow):
            self._settings.save_geometry(p)
        self.accept()
