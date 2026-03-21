"""Structured editor for menu button / form onclick strings."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

if TYPE_CHECKING:
    from navit_osd_editor.menu.source_scanner import CommandInventory

_ATTR_RE = re.compile(r"^navit\.([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*(.+)$")
_CMD_RE = re.compile(r"^navit\.([a-zA-Z_][a-zA-Z0-9_]*)\s*\((.*)\)\s*;?\s*$", re.DOTALL)
_MENU_RE = re.compile(r'^menu\s*\(\s*["\']#([^"\']+)["\']\s*\)\s*;?\s*$', re.IGNORECASE)


class OnclickEditDialog(QDialog):
    def __init__(
        self,
        parent: QWidget | None,
        initial_onclick: str,
        screen_names: list[str],
        command_inventory: CommandInventory | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit onclick")
        self._out: str | None = None
        self._screens = sorted(screen_names)
        self._inv = command_inventory

        self._mode = QComboBox()
        self._mode.addItem("Navigate to screen", "navigate")
        self._mode.addItem("Call registered command", "command")
        self._mode.addItem("Set attribute", "attr")
        self._mode.addItem("Custom", "custom")

        self._nav_target = QComboBox()
        self._nav_target.addItem("(select)", "")
        for n in self._screens:
            self._nav_target.addItem(n, n)

        self._cmd_name = QLineEdit()
        self._cmd_args = QLineEdit()
        self._cmd_args.setPlaceholderText("optional: arg1, arg2 (inside parentheses)")
        if self._inv is not None:
            from PyQt6.QtWidgets import QCompleter

            self._cmd_name.setCompleter(QCompleter(sorted(self._inv.commands.keys()), self))

        self._attr_key = QLineEdit()
        self._attr_key.setPlaceholderText("attribute name")
        self._attr_val = QLineEdit()
        self._attr_val.setPlaceholderText("value")

        self._custom = QLineEdit()

        self._stack_nav = QWidget()
        sn = QFormLayout(self._stack_nav)
        sn.addRow("Target screen", self._nav_target)

        self._stack_cmd = QWidget()
        sc = QFormLayout(self._stack_cmd)
        sc.addRow("Command", self._cmd_name)
        sc.addRow("Arguments", self._cmd_args)

        self._stack_attr = QWidget()
        sa = QFormLayout(self._stack_attr)
        sa.addRow("Attribute", self._attr_key)
        sa.addRow("Value", self._attr_val)

        self._stack_custom = QWidget()
        su = QFormLayout(self._stack_custom)
        su.addRow("onclick", self._custom)

        vl = QVBoxLayout(self)
        vl.addWidget(QLabel("Mode"))
        vl.addWidget(self._mode)
        vl.addWidget(self._stack_nav)
        vl.addWidget(self._stack_cmd)
        vl.addWidget(self._stack_attr)
        vl.addWidget(self._stack_custom)

        row = QHBoxLayout()
        bb_ok = QPushButton("OK")
        bb_save = QPushButton("Save")
        bb_save_exit = QPushButton("Save and exit")
        bb_cancel = QPushButton("Cancel")
        bb_ok.clicked.connect(self._accept_ok)
        bb_save.clicked.connect(self._accept_save)
        bb_save_exit.clicked.connect(self._accept_save_exit)
        bb_cancel.clicked.connect(self.reject)
        row.addWidget(bb_ok)
        row.addWidget(bb_save)
        row.addWidget(bb_save_exit)
        row.addWidget(bb_cancel)
        vl.addLayout(row)

        self._mode.currentIndexChanged.connect(self._update_visible)
        self._guess_mode(initial_onclick)
        self._update_visible()

    def _guess_mode(self, oc: str) -> None:
        t = (oc or "").strip()
        if not t:
            self._mode.setCurrentIndex(self._mode.findData("custom"))
            self._custom.setText("")
            return
        m = _MENU_RE.match(t)
        if m:
            self._mode.setCurrentIndex(self._mode.findData("navigate"))
            name = m.group(1).strip()
            idx = self._nav_target.findData(name)
            if idx >= 0:
                self._nav_target.setCurrentIndex(idx)
            return
        m = _ATTR_RE.match(t)
        if m:
            self._mode.setCurrentIndex(self._mode.findData("attr"))
            self._attr_key.setText(m.group(1))
            self._attr_val.setText(m.group(2).strip())
            return
        m = _CMD_RE.match(t)
        if m:
            self._mode.setCurrentIndex(self._mode.findData("command"))
            self._cmd_name.setText(m.group(1))
            self._cmd_args.setText(m.group(2).strip())
            return
        self._mode.setCurrentIndex(self._mode.findData("custom"))
        self._custom.setText(t)

    def _update_visible(self) -> None:
        m = self._mode.currentData()
        self._stack_nav.setVisible(m == "navigate")
        self._stack_cmd.setVisible(m == "command")
        self._stack_attr.setVisible(m == "attr")
        self._stack_custom.setVisible(m == "custom")

    def _compose(self) -> str | None:
        m = self._mode.currentData()
        if m == "navigate":
            tgt = self._nav_target.currentData()
            if not isinstance(tgt, str) or not tgt:
                return None
            return f'menu("#{tgt}")'
        if m == "command":
            cn = self._cmd_name.text().strip()
            if not cn:
                return None
            args = self._cmd_args.text().strip()
            if args:
                return f"navit.{cn}({args})"
            return f"navit.{cn}()"
        if m == "attr":
            k = self._attr_key.text().strip()
            v = self._attr_val.text().strip()
            if not k:
                return None
            return f"navit.{k}={v}"
        return self._custom.text().strip() or None

    def _accept_ok(self) -> None:
        self._out = self._compose()
        if self._out is None and self._mode.currentData() != "custom":
            return
        self.accept()

    def _accept_save(self) -> None:
        self._out = self._compose()
        if self._out is None and self._mode.currentData() != "custom":
            return
        self.done(2)

    def _accept_save_exit(self) -> None:
        self._accept_ok()

    def result_onclick(self) -> str | None:
        return self._out
