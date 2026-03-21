"""QTreeWidget-based internal GUI menu hierarchy editor."""

from __future__ import annotations

import copy
from collections.abc import Callable

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QAction, QBrush, QColor, QFont
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QInputDialog,
    QLineEdit,
    QMenu,
    QMessageBox,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from navit_osd_editor.menu.source_scanner import OnclickWarning
from navit_osd_editor.model.menu_model import (
    RUNTIME_DIALOGS_GROUP,
    MenuButton,
    MenuFormButton,
    MenuItem,
    MenuLink,
    MenuModel,
    MenuScreen,
)
from navit_osd_editor.model.undo_stack import (
    AddMenuItemCommand,
    AddScreenCommand,
    DeleteItemCommand,
    DeleteScreenCommand,
    EditItemCommand,
    ReorderItemsCommand,
    UndoStack,
)

ROLE_KIND = Qt.ItemDataRole.UserRole
ROLE_SCREEN_CTX = Qt.ItemDataRole.UserRole + 1
ROLE_ITEM = Qt.ItemDataRole.UserRole + 2
ROLE_LINK = Qt.ItemDataRole.UserRole + 3
ROLE_ONCLICK_WARN = Qt.ItemDataRole.UserRole + 4

KIND_SCREEN = "screen"
KIND_UNREACH = "unreach"
KIND_LINK = "link"
KIND_LEAF = "leaf"
KIND_SUBITEM = "sub"
KIND_RUNTIME_GROUP = "runtime_group"

_RUNTIME_DIALOG_TIP = (
    "This screen is built at runtime by plugin code. "
    "Its structure comes from the plugin descriptor, not from navit.xml."
)


def _trunc(s: str | None, n: int = 40) -> str:
    if not s:
        return ""
    s = s.strip()
    return s if len(s) <= n else s[: n - 1] + "…"


class MenuTreeWidget(QTreeWidget):
    """Editable tree of menu screens (reachable from root + unreachable group)."""

    screen_selected = pyqtSignal(str)
    command_warning_clicked = pyqtSignal(object)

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
        self._onclick_warnings: list[OnclickWarning] = []
        self.setHeaderLabels(["Menu"])
        self.setDragDropMode(QTreeWidget.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setSelectionMode(QTreeWidget.SelectionMode.SingleSelection)
        self.itemSelectionChanged.connect(self._emit_screen_from_selection)
        self.itemDoubleClicked.connect(self._on_double_click)
        self.itemPressed.connect(lambda it, _c: self._on_item_pressed(it))
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_context_menu)
        self.rebuild()

    def set_onclick_warnings(self, warnings: list[OnclickWarning]) -> None:
        self._onclick_warnings = list(warnings)
        self.rebuild()

    def set_model(self, model: MenuModel) -> None:
        self._model = model
        self.rebuild()

    def rebuild(self) -> None:
        self.clear()
        root_name = self._model.root_screen_name
        if not root_name or root_name not in self._model.screens:
            return
        root_sc = self._model.screens[root_name]
        root_it = self._make_screen_item(root_name, root_sc)
        self.addTopLevelItem(root_it)
        self._fill_screen_children(root_it, root_name)
        root_it.setExpanded(True)

        reach = self._model.screens_reachable_from(root_name)
        orphans = [
            n
            for n in self._model.screens
            if n not in reach and n != RUNTIME_DIALOGS_GROUP
        ]
        if orphans:
            un = QTreeWidgetItem(["[Unreachable]"])
            f = QFont()
            f.setItalic(True)
            un.setFont(0, f)
            un.setData(0, ROLE_KIND, KIND_UNREACH)
            self.addTopLevelItem(un)
            for n in sorted(orphans):
                sc = self._model.screens[n]
                sn = self._make_screen_item(n, sc)
                un.addChild(sn)
                self._fill_screen_children(sn, n)
            un.setExpanded(True)

        if RUNTIME_DIALOGS_GROUP in self._model.screens:
            rg = QTreeWidgetItem([RUNTIME_DIALOGS_GROUP])
            rf = QFont()
            rf.setItalic(True)
            rg.setFont(0, rf)
            rg.setData(0, ROLE_KIND, KIND_RUNTIME_GROUP)
            rg.setToolTip(0, _RUNTIME_DIALOG_TIP)
            self.addTopLevelItem(rg)
            self._fill_screen_children(rg, RUNTIME_DIALOGS_GROUP)
            rg.setExpanded(True)

    def _onclick_warn_for_button(self, screen_name: str, it: MenuButton) -> OnclickWarning | None:
        oc = it.onclick or ""
        for w in self._onclick_warnings:
            if w.screen_name == screen_name and w.onclick_value == oc:
                return w
        return None

    def _make_screen_item(self, n: str, sc: MenuScreen) -> QTreeWidgetItem:
        label = sc.title or n
        if sc.screen_type == "runtime_dialog":
            label = f"[D] {label}"
        sn = QTreeWidgetItem([label])
        sn.setData(0, ROLE_KIND, KIND_SCREEN)
        sn.setData(0, ROLE_SCREEN_CTX, n)
        if sc.screen_type == "runtime_dialog":
            ff = QFont()
            ff.setItalic(True)
            sn.setFont(0, ff)
            sn.setForeground(0, QBrush(QColor(80, 120, 160)))
            sn.setToolTip(0, _RUNTIME_DIALOG_TIP)
        return sn

    def _on_item_pressed(self, twi: QTreeWidgetItem) -> None:
        w = twi.data(0, ROLE_ONCLICK_WARN)
        if w is not None:
            self.command_warning_clicked.emit(w)

    def _fill_screen_children(self, parent: QTreeWidgetItem, screen_name: str) -> None:
        sc = self._model.get(screen_name)
        if not sc:
            return
        for idx, it in enumerate(sc.items):
            if isinstance(it, MenuLink):
                tgt = it.target.strip()
                sub = self._model.get(tgt)
                row = QTreeWidgetItem([f"# {tgt}"])
                row.setData(0, ROLE_KIND, KIND_LINK)
                row.setData(0, ROLE_LINK, it)
                row.setData(0, ROLE_SCREEN_CTX, screen_name)
                if sub is not None and sub.screen_type == "runtime_dialog":
                    lf = QFont()
                    lf.setItalic(True)
                    row.setFont(0, lf)
                    row.setForeground(0, QBrush(QColor(80, 120, 160)))
                    row.setToolTip(0, _RUNTIME_DIALOG_TIP)
                parent.addChild(row)
                if sub:
                    for j, it2 in enumerate(sub.items):
                        self._add_item_row(row, tgt, j, it2)
                continue
            self._add_item_row(parent, screen_name, idx, it)

    def _add_item_row(self, parent: QTreeWidgetItem, screen_name: str, idx: int, it: MenuItem) -> None:
        if isinstance(it, MenuButton):
            label = f"{it.src}  {_trunc(it.onclick, 24)}"
        elif isinstance(it, MenuFormButton):
            label = f"(form) {it.src}"
        else:
            label = repr(it)
        row = QTreeWidgetItem([label])
        row.setData(0, ROLE_KIND, KIND_LEAF)
        row.setData(0, ROLE_ITEM, it)
        row.setData(0, ROLE_SCREEN_CTX, screen_name)
        if isinstance(it, MenuButton):
            ow = self._onclick_warn_for_button(screen_name, it)
            if ow is not None and ow.warning_type == "unknown_command":
                row.setForeground(0, QBrush(QColor(180, 140, 0)))
                tip = f"{ow.warning_type}: {ow.command_name}"
                if ow.raw_context:
                    tip += "\n" + ow.raw_context
                row.setToolTip(0, tip)
                row.setData(0, ROLE_ONCLICK_WARN, ow)
        parent.addChild(row)

    def _emit_screen_from_selection(self) -> None:
        sel = self.selectedItems()
        if not sel:
            return
        twi = sel[0]
        name = self._resolve_screen_name(twi)
        if name:
            self.screen_selected.emit(name)

    def _resolve_screen_name(self, twi: QTreeWidgetItem) -> str | None:
        cur: QTreeWidgetItem | None = twi
        while cur is not None:
            k = cur.data(0, ROLE_KIND)
            if k == KIND_SCREEN:
                return str(cur.data(0, ROLE_SCREEN_CTX))
            if k == KIND_LINK:
                return str(cur.data(0, ROLE_SCREEN_CTX))
            cur = cur.parent()
        return None

    def _on_double_click(self, twi: QTreeWidgetItem, col: int) -> None:
        k = twi.data(0, ROLE_KIND)
        if k == KIND_LEAF:
            it = twi.data(0, ROLE_ITEM)
            if isinstance(it, (MenuButton, MenuFormButton, MenuLink)):
                self._edit_item_dialog(twi, it)
        elif k == KIND_LINK:
            it = twi.data(0, ROLE_LINK)
            if isinstance(it, MenuLink):
                self._edit_item_dialog(twi, it)

    def _edit_item_dialog(self, twi: QTreeWidgetItem, it: MenuItem) -> None:
        screen = str(twi.data(0, ROLE_SCREEN_CTX))
        sc = self._model.get(screen)
        if not sc:
            return
        try:
            idx = sc.items.index(it)
        except ValueError:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Edit menu item")
        lay = QVBoxLayout(dlg)
        form = QFormLayout()
        e_on = QLineEdit()
        e_cd = QLineEdit()
        if isinstance(it, MenuLink):
            e_on.setText(it.img_onclick or "")
            e_cd.setText(it.cond or "")
        else:
            e_on.setText(it.onclick or "")
            e_cd.setText(it.cond or "")
        form.addRow("onclick", e_on)
        form.addRow("cond", e_cd)
        lay.addLayout(form)
        bb = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        new_it = copy.deepcopy(it)
        if isinstance(new_it, MenuLink):
            new_it.img_onclick = e_on.text() or None
            new_it.cond = e_cd.text() or None
        else:
            new_it.onclick = e_on.text() or None
            new_it.cond = e_cd.text() or None
        self._undo.push(
            EditItemCommand(self._model, screen, idx, it, new_it, on_changed=self._on_changed)
        )
        self.rebuild()

    def _on_context_menu(self, pos) -> None:
        twi = self.itemAt(pos)
        menu = QMenu(self)
        if twi is None:
            menu.exec(self.mapToGlobal(pos))
            return
        k = twi.data(0, ROLE_KIND)
        if k == KIND_SCREEN:
            self._menu_screen(twi, menu)
        elif k in (KIND_LEAF, KIND_LINK):
            self._menu_item(twi, menu)
        menu.exec(self.mapToGlobal(pos))

    def _menu_screen(self, twi: QTreeWidgetItem, menu: QMenu) -> None:
        name = str(twi.data(0, ROLE_SCREEN_CTX))
        a_btn = QAction("Add Button", self)
        a_btn.triggered.connect(lambda: self._add_button(name))
        menu.addAction(a_btn)
        a_lnk = QAction("Add Link", self)
        a_lnk.triggered.connect(lambda: self._add_link(name))
        menu.addAction(a_lnk)
        root = self._model.root_screen_name
        reach = self._model.screens_reachable_from(root) if root else set()
        del_act = QAction("Delete Screen", self)
        del_act.setEnabled(name not in reach)
        del_act.triggered.connect(lambda: self._delete_screen(name))
        menu.addAction(del_act)

    def _menu_item(self, twi: QTreeWidgetItem, menu: QMenu) -> None:
        screen = str(twi.data(0, ROLE_SCREEN_CTX))
        sc = self._model.get(screen)
        if not sc:
            return
        k = twi.data(0, ROLE_KIND)
        it: MenuItem | None
        if k == KIND_LINK:
            it = twi.data(0, ROLE_LINK)
        else:
            it = twi.data(0, ROLE_ITEM)
        if it is None:
            return
        try:
            idx = sc.items.index(it)
        except ValueError:
            return

        ed = QAction("Edit", self)
        ed.triggered.connect(lambda: self._edit_item_dialog(twi, it))
        menu.addAction(ed)
        de = QAction("Delete", self)
        de.triggered.connect(lambda: self._delete_item(screen, idx, it))
        menu.addAction(de)
        up = QAction("Move Up", self)
        up.setEnabled(idx > 0)
        up.triggered.connect(lambda: self._move_item(screen, idx, -1))
        menu.addAction(up)
        dn = QAction("Move Down", self)
        dn.setEnabled(idx < len(sc.items) - 1)
        dn.triggered.connect(lambda: self._move_item(screen, idx, 1))
        menu.addAction(dn)

    def _add_button(self, screen_name: str) -> None:
        sc = self._model.get(screen_name)
        if not sc:
            return
        btn = MenuButton(src="gui_active", onclick="")
        self._undo.push(
            AddMenuItemCommand(self._model, screen_name, len(sc.items), btn, on_changed=self._on_changed)
        )
        self.rebuild()
        if callable(self._on_changed):
            self._on_changed()

    def _add_link(self, screen_name: str) -> None:
        tgt, ok = QInputDialog.getText(self, "Add Link", "Target screen name (without #):")
        if not ok or not tgt.strip():
            return
        sc = self._model.get(screen_name)
        if not sc:
            return
        link = MenuLink(target=tgt.strip())
        self._undo.push(
            AddMenuItemCommand(self._model, screen_name, len(sc.items), link, on_changed=self._on_changed)
        )
        self.rebuild()
        if callable(self._on_changed):
            self._on_changed()

    def _delete_screen(self, name: str) -> None:
        if QMessageBox.question(self, "Delete screen", f"Delete screen {name!r}?") != QMessageBox.StandardButton.Yes:
            return
        self._undo.push(DeleteScreenCommand(self._model, name, on_changed=self._on_changed))
        self.rebuild()
        if callable(self._on_changed):
            self._on_changed()

    def _delete_item(self, screen_name: str, idx: int, it: MenuItem) -> None:
        self._undo.push(
            DeleteItemCommand(self._model, screen_name, idx, it, on_changed=self._on_changed)
        )
        self.rebuild()
        if callable(self._on_changed):
            self._on_changed()

    def _move_item(self, screen_name: str, idx: int, delta: int) -> None:
        sc = self._model.get(screen_name)
        if not sc or not (0 <= idx + delta < len(sc.items)):
            return
        old = list(sc.items)
        new = list(sc.items)
        j = idx + delta
        new[idx], new[j] = new[j], new[idx]
        self._undo.push(
            ReorderItemsCommand(self._model, screen_name, old, new, on_changed=self._on_changed)
        )
        self.rebuild()
        if callable(self._on_changed):
            self._on_changed()

    def dropEvent(self, event) -> None:
        item = self.itemAt(event.position().toPoint())
        parent = item.parent() if item is not None else None
        if item is not None and item.data(0, ROLE_KIND) in (KIND_LEAF, KIND_LINK):
            parent = item.parent()
        elif item is not None and item.data(0, ROLE_KIND) == KIND_SCREEN:
            parent = item
        old_orders: dict[str, list[MenuItem]] = {}
        if parent is not None:
            ctx = self._reorder_context(parent)
            if ctx:
                sn, old = ctx
                old_orders[sn] = list(old)
        super().dropEvent(event)
        if parent is not None:
            ctx = self._reorder_context(parent)
            if ctx:
                sn, new = ctx
                old = old_orders.get(sn)
                if old is not None and old != new:
                    self._undo.push(
                        ReorderItemsCommand(self._model, sn, old, new, on_changed=self._on_changed)
                    )
                    if callable(self._on_changed):
                        self._on_changed()
        self.rebuild()

    def _reorder_context(self, parent: QTreeWidgetItem) -> tuple[str, list[MenuItem]] | None:
        order: list[MenuItem] = []
        screen_name: str | None = None
        for i in range(parent.childCount()):
            ch = parent.child(i)
            lk = ch.data(0, ROLE_LINK)
            if lk is not None:
                order.append(lk)
                screen_name = screen_name or str(ch.data(0, ROLE_SCREEN_CTX))
                continue
            it = ch.data(0, ROLE_ITEM)
            if it is not None:
                order.append(it)
                screen_name = screen_name or str(ch.data(0, ROLE_SCREEN_CTX))
        if screen_name is None:
            return None
        return screen_name, order


def add_screen_interactive(parent: QWidget, model: MenuModel, undo: UndoStack, on_changed: Callable[[], None] | None) -> None:
    name, ok = QInputDialog.getText(parent, "Add Screen", "Internal name (anchor):")
    if not ok or not name.strip():
        return
    sc = MenuScreen(name=name.strip(), title=name.strip(), dirty=True, screen_type="static")
    undo.push(AddScreenCommand(model, sc, on_changed=on_changed))
