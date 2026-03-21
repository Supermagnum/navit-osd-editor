"""Dialog to add a menu screen with parent path picker and runtime dialog options."""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from navit_osd_editor.menu.source_scanner import CommandInventory
from navit_osd_editor.model.menu_model import MenuModel, MenuScreen


class AddScreenDialog(QDialog):
    """Returns a new :class:`MenuScreen` via :meth:`screen` after ``Accepted``."""

    def __init__(
        self,
        parent_widget: QWidget | None,
        menu_model: MenuModel,
        preselected_parent: str | None = None,
        command_inventory: CommandInventory | None = None,
    ) -> None:
        super().__init__(parent_widget)
        self.setWindowTitle("Add screen")
        self._model = menu_model
        self._inv = command_inventory
        self._result: MenuScreen | None = None
        self._parent_for_add: str | None = None

        self._combo_host = QWidget()
        self._combo_layout = QHBoxLayout(self._combo_host)
        self._combo_layout.setContentsMargins(0, 0, 0, 0)
        self._boxes: list[QComboBox] = []

        self._err = QLabel("")
        self._err.setStyleSheet("color: #a00;")
        self._name = QLineEdit()
        self._name.setPlaceholderText("New screen name")
        self._title = QLineEdit()
        self._title.setPlaceholderText("Display title (shown in menu)")
        self._type = QComboBox()
        self._type.addItem("Static", "static")
        self._type.addItem("Runtime Dialog", "runtime_dialog")
        self._trigger = QLineEdit()
        self._trigger.setPlaceholderText("e.g. driver_break_configure_intervals")
        self._trigger_wrap = QWidget()
        tw = QHBoxLayout(self._trigger_wrap)
        tw.setContentsMargins(0, 0, 0, 0)
        tw.addWidget(self._trigger)

        if self._inv is not None:
            from PyQt6.QtWidgets import QCompleter

            names = sorted(self._inv.commands.keys())
            self._trigger.setCompleter(QCompleter(names, self))

        self._form = QFormLayout()
        self._form.addRow("Parent path", self._combo_host)
        self._form.addRow(self._err)
        self._form.addRow("Name", self._name)
        self._form.addRow("Title", self._title)
        self._form.addRow("Screen type", self._type)
        self._form.addRow("Trigger command", self._trigger_wrap)

        vl = QVBoxLayout(self)
        vl.addLayout(self._form)
        bb = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        bb.accepted.connect(self._try_accept)
        bb.rejected.connect(self.reject)
        vl.addWidget(bb)
        self._btn_ok = bb.button(QDialogButtonBox.StandardButton.Ok)
        self._btn_ok.setEnabled(False)

        self._type.currentIndexChanged.connect(lambda _i: self._update_trigger_visible())
        self._name.textChanged.connect(self._sync_validate)
        self._title.textChanged.connect(self._sync_validate)
        self._trigger.textChanged.connect(self._sync_validate)

        self._update_trigger_visible()
        self._init_combos(preselected_parent)
        self._sync_validate()

    def _update_trigger_visible(self) -> None:
        st = self._type.currentData()
        self._trigger_wrap.setVisible(st == "runtime_dialog")

    def _clear_combos(self) -> None:
        for b in self._boxes:
            b.deleteLater()
        self._boxes.clear()
        while self._combo_layout.count():
            it = self._combo_layout.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()

    def _add_root_level_combo(self, selected: str | None) -> None:
        cb = QComboBox()
        cb.addItem("(select)", "")
        root = self._model.root_screen_name
        if root and root in self._model.screens:
            rt = self._model.get(root)
            assert rt is not None
            cb.addItem(rt.title or root, root)
            for s in self._model.children_of(root):
                cb.addItem(s.title or s.name, s.name)
        if selected:
            idx = cb.findData(selected)
            if idx >= 0:
                cb.setCurrentIndex(idx)
        cb.currentIndexChanged.connect(self._on_combo_changed)
        self._combo_layout.addWidget(cb)
        self._boxes.append(cb)

    def _add_combo_for_parent(self, parent_name: str, selected_child: str | None) -> None:
        cb = QComboBox()
        cb.addItem("(select)", "")
        if parent_name in self._model.screens:
            for s in self._model.children_of(parent_name):
                cb.addItem(s.title or s.name, s.name)
        if selected_child:
            idx = cb.findData(selected_child)
            if idx >= 0:
                cb.setCurrentIndex(idx)
        cb.currentIndexChanged.connect(self._on_combo_changed)
        self._combo_layout.addWidget(cb)
        self._boxes.append(cb)

    def _on_combo_changed(self, _i: int = 0) -> None:
        sender = self.sender()
        if not isinstance(sender, QComboBox):
            return
        try:
            start = self._boxes.index(sender)
        except ValueError:
            return
        while len(self._boxes) > start + 1:
            b = self._boxes.pop()
            self._combo_layout.removeWidget(b)
            b.deleteLater()
        sel = sender.currentData()
        if isinstance(sel, str) and sel:
            self._add_combo_for_parent(sel, None)

    def _init_combos(self, preselected_parent: str | None) -> None:
        self._clear_combos()
        root = self._model.root_screen_name
        if not root or root not in self._model.screens:
            self._add_root_level_combo(None)
            return

        path = self._model.path_to_screen(preselected_parent) if preselected_parent else None
        if path:
            self._add_root_level_combo(path[0])
            for j in range(len(path) - 1):
                self._add_combo_for_parent(path[j], path[j + 1])
        else:
            self._add_root_level_combo(None)

    def _deepest_selected_parent(self) -> str | None:
        root = self._model.root_screen_name
        if not root:
            return None
        cur = root
        advanced = False
        for bx in self._boxes:
            d = bx.currentData()
            if isinstance(d, str) and d:
                cur = d
                advanced = True
        return cur if advanced else None

    def _sync_validate(self) -> None:
        name = self._name.text().strip()
        self._err.setText("")
        dup = name in self._model.screens
        st = self._type.currentData()
        trig_ok = st != "runtime_dialog" or bool(self._trigger.text().strip())
        par_ok = self._deepest_selected_parent() is not None
        ok = bool(name) and not dup and trig_ok and par_ok
        self._btn_ok.setEnabled(ok)
        if dup:
            self._err.setText("A screen with this name already exists.")

    def _try_accept(self) -> None:
        name = self._name.text().strip()
        parent = self._deepest_selected_parent()
        if not name or name in self._model.screens or not parent:
            self._err.setText("Invalid name or parent.")
            return
        st = self._type.currentData()
        title = self._title.text().strip() or name
        trig = self._trigger.text().strip() if st == "runtime_dialog" else None
        if st == "runtime_dialog" and not trig:
            self._err.setText("Runtime dialog requires a trigger command.")
            return
        self._parent_for_add = parent
        self._result = MenuScreen(
            name=name,
            title=title,
            items=[],
            dirty=True,
            screen_type=st,
            trigger_command=trig,
            source_file=None,
            editor_created=True,
        )
        self.accept()

    def screen(self) -> MenuScreen | None:
        return self._result

    def selected_parent_name(self) -> str | None:
        return self._parent_for_add
