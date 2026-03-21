"""Properties for the selected internal menu screen."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from navit_osd_editor.menu.source_scanner import CommandInventory
from navit_osd_editor.model.menu_model import MenuModel
from navit_osd_editor.model.undo_stack import RenameScreenCommand, ReparentScreenCommand, SetScreenTriggerCommand, UndoStack


class MenuScreenPanel(QWidget):
    def __init__(
        self,
        model: MenuModel,
        undo: UndoStack,
        on_changed: Callable[[], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._model = model
        self._undo = undo
        self._on_changed = on_changed
        self._inv: CommandInventory | None = None
        self._block = False
        self._current: str | None = None

        root = QVBoxLayout(self)
        self._group = QGroupBox("Screen properties")
        self._form = QFormLayout()
        self._path = QLabel("")
        self._path.setWordWrap(True)
        self._parent = QComboBox()
        self._title = QLineEdit()
        self._stype = QLabel("")
        self._trigger = QLineEdit()
        self._form.addRow("Full path", self._path)
        self._form.addRow("Parent", self._parent)
        self._form.addRow("Title", self._title)
        self._form.addRow("Screen type", self._stype)
        self._form.addRow("Trigger command", self._trigger)
        self._group.setLayout(self._form)
        root.addWidget(self._group)
        self._group.hide()

        self._parent.currentIndexChanged.connect(self._on_parent_changed)
        self._title.editingFinished.connect(self._on_title_finished)
        self._trigger.editingFinished.connect(self._on_trigger_finished)

    def set_command_inventory(self, inv: CommandInventory | None) -> None:
        self._inv = inv
        if inv is not None:
            from PyQt6.QtWidgets import QCompleter

            self._trigger.setCompleter(QCompleter(sorted(inv.commands.keys()), self))

    def set_model(self, model: MenuModel) -> None:
        self._model = model

    def clear_selection(self) -> None:
        self._current = None
        self._group.hide()

    def set_screen(self, screen_name: str | None) -> None:
        if not screen_name:
            self.clear_selection()
            return
        sc = self._model.get(screen_name)
        if sc is None:
            self.clear_selection()
            return
        self._current = screen_name
        self._group.show()
        self._block = True
        try:
            path = self._model.path_to_screen(screen_name)
            if path:
                parts = []
                for n in path:
                    s = self._model.get(n)
                    parts.append((s.title if s else "") or n)
                self._path.setText("  \u203a  ".join(parts))
            else:
                self._path.setText(f"[Unreachable]  \u203a  {sc.title or screen_name}")
            self._stype.setText(str(sc.screen_type or ""))
            self._title.setText(sc.title or "")
            self._trigger.setText(sc.trigger_command or "")
            self._trigger.setVisible(sc.screen_type == "runtime_dialog")
            self._trigger.setEnabled(sc.screen_type == "runtime_dialog")
            lab = self._form.labelForField(self._trigger)
            if lab:
                lab.setVisible(sc.screen_type == "runtime_dialog")

            self._parent.blockSignals(True)
            self._parent.clear()
            ban = self._model.screens_reachable_from(screen_name) | {screen_name}
            for n in self._model.screen_order():
                if n in ban:
                    continue
                s = self._model.get(n)
                self._parent.addItem((s.title if s else "") or n, n)
            lp = self._model.linking_parent(screen_name)
            if lp is not None:
                j = self._parent.findData(lp)
                if j >= 0:
                    self._parent.setCurrentIndex(j)
            self._parent.blockSignals(False)
        finally:
            self._block = False

    def _on_parent_changed(self, _i: int) -> None:
        if self._block or not self._current:
            return
        np = self._parent.currentData()
        if not isinstance(np, str):
            return
        oldp = self._model.linking_parent(self._current)
        if np == oldp:
            return
        self._undo.push(
            ReparentScreenCommand(
                self._model, self._current, oldp, np, on_changed=self._on_changed
            )
        )
        if callable(self._on_changed):
            self._on_changed()

    def _on_title_finished(self) -> None:
        if self._block or not self._current:
            return
        sc = self._model.get(self._current)
        if not sc:
            return
        nt = self._title.text().strip()
        ot = sc.title or ""
        if nt == ot:
            return
        self._undo.push(
            RenameScreenCommand(self._model, self._current, ot, nt, on_changed=self._on_changed)
        )
        if callable(self._on_changed):
            self._on_changed()

    def _on_trigger_finished(self) -> None:
        if self._block or not self._current:
            return
        sc = self._model.get(self._current)
        if not sc or sc.screen_type != "runtime_dialog":
            return
        nt = self._trigger.text().strip() or None
        ot = sc.trigger_command
        if nt == ot:
            return
        self._undo.push(
            SetScreenTriggerCommand(self._model, self._current, ot, nt, on_changed=self._on_changed)
        )
        if callable(self._on_changed):
            self._on_changed()
