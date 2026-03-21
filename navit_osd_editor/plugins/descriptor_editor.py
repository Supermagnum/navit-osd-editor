"""UI and helpers to build and export plugin descriptor JSON."""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QBrush
from PyQt6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from navit_osd_editor.core.osd_types import OsdTypeMeta, builtin_type_names, merged_type_registry
from navit_osd_editor.model.menu_model import MenuButton, MenuFormButton, MenuItem, MenuLink, MenuModel, MenuScreen
from navit_osd_editor.model.osd_collection import OsdCollection
from navit_osd_editor.plugins.descriptor_loader import _menu_item_from_descriptor
from navit_osd_editor.plugins.descriptor_schema import SCHEMA_VERSION, MenuItemDescriptor, validate_descriptor
from navit_osd_editor.xmlio.backup import backup_file

ROLE_SCREEN_NAME = Qt.ItemDataRole.UserRole
ROLE_IS_GHOST_SCREEN = Qt.ItemDataRole.UserRole + 1

_GHOST_TIP_SCREEN = (
    "This screen is listed in the imported descriptor but is not present in the "
    "current menu model (e.g. different navit.xml or not merged yet)."
)
_GHOST_TIP_OSD_TYPE = (
    "This OSD type is listed in the imported descriptor but no loaded configuration "
    "element uses this type name."
)
_GHOST_TIP_OSD_REGISTRY = (
    "This type appears in the imported descriptor but is not registered in the editor "
    "(no matching plugin descriptor loaded)."
)
_GHOST_TIP_DIALOG = (
    "This dialog is listed in the imported descriptor but no runtime dialog screen "
    "with this name exists in the current menu model."
)


def menu_item_to_descriptor_dict(it: MenuItem) -> dict[str, Any]:
    if isinstance(it, MenuLink):
        href = it.target.strip()
        out: dict[str, Any] = {
            "item_type": "link",
            "href": f"#{href}",
            "text": (it.label or href).strip() or href,
        }
        if it.img_onclick:
            out["onclick"] = it.img_onclick
        if it.cond:
            out["cond"] = it.cond
        return out
    if isinstance(it, MenuFormButton):
        out = {
            "item_type": "form_button",
            "src": it.src,
            "text": it.label,
        }
        if it.onclick:
            out["onclick"] = it.onclick
        if it.cond:
            out["cond"] = it.cond
        return out
    out = {
        "item_type": "button",
        "src": it.src,
        "text": it.label,
    }
    if it.onclick:
        out["onclick"] = it.onclick
    if it.cond:
        out["cond"] = it.cond
    return out


def screen_to_menu_screen_descriptor(model: MenuModel, sc: MenuScreen) -> dict[str, Any]:
    path = model.path_to_screen(sc.name)
    parent_path = list(path[:-1]) if path else []
    items = [menu_item_to_descriptor_dict(x) for x in sc.items]
    return {
        "screen_name": sc.name,
        "parent_path": parent_path,
        "title": sc.title or sc.name,
        "items": items,
    }


def osd_meta_to_descriptor_dict(name: str, m: OsdTypeMeta) -> dict[str, Any]:
    r, g, b = m.fill_rgb
    fill = f"#{r:02x}{g:02x}{b:02x}"
    out: dict[str, Any] = {
        "type_name": name,
        "display_name": m.label,
        "category": m.category,
        "default_w": m.default_w,
        "default_h": m.default_h,
        "supported_attributes": list(m.supported_attributes),
        "supports_resize": m.supports_explicit_wh,
        "fill_color": fill,
    }
    if m.description:
        out["description"] = m.description
    return out


def runtime_screen_to_dialog_dict(sc: MenuScreen) -> dict[str, Any]:
    trig = (sc.trigger_command or "").strip()
    items = [menu_item_to_descriptor_dict(x) for x in sc.items]
    return {
        "dialog_name": sc.name,
        "title": sc.title or sc.name,
        "trigger_command": trig,
        "items": items,
    }


def build_descriptor_dict(
    plugin_id: str,
    display_name: str,
    screens: list[dict[str, Any]],
    osd_types: list[dict[str, Any]],
    dialogs: list[dict[str, Any]],
) -> dict[str, Any]:
    """Assemble a descriptor root object (no UI)."""
    return {
        "schema_version": SCHEMA_VERSION,
        "plugin_id": plugin_id,
        "display_name": display_name,
        "menu_screens": list(screens),
        "osd_types": list(osd_types),
        "dialogs": list(dialogs),
    }


def _types_used_in_collection(collection: OsdCollection) -> frozenset[str]:
    return frozenset(o.osd_type for o in collection if o.osd_type)


@dataclass
class _DialogRow:
    name: str
    line_edit: QLineEdit
    orphan: bool
    file_payload: dict[str, Any] | None
    screen: MenuScreen | None
    file_overlay: dict[str, Any] | None


class DescriptorEditorDialog(QWidget):
    def __init__(
        self,
        parent_widget: QWidget | None,
        menu_model: MenuModel,
        osd_collection: OsdCollection,
        existing_descriptor: dict[str, Any] | None = None,
        on_export: object | None = None,
    ) -> None:
        super().__init__(parent_widget)
        self._model = menu_model
        self._osd_collection = osd_collection
        self._on_export = on_export
        self._plugin_id = QLineEdit()
        self._display_name = QLineEdit()
        self._schema_lab = QLabel(str(SCHEMA_VERSION))
        self._tree = QTreeWidget()
        self._tree.setHeaderLabels(["Screen", "Path", "Type", "Include"])
        self._detail = QListWidget()
        self._osd_list = QListWidget()
        self._dlg_list = QListWidget()
        self._preview = QTextEdit()
        self._preview.setReadOnly(True)
        self._preview.setFontFamily("monospace")

        self._screen_checks: dict[str, QCheckBox] = {}
        self._osd_items: dict[str, QListWidgetItem] = {}
        self._ghost_menu_screens: dict[str, dict[str, Any]] = {}
        self._ghost_osd_types: dict[str, dict[str, Any]] = {}
        self._dialog_rows: list[_DialogRow] = []

        self._muted = QColor(140, 140, 140)
        self._warn = QColor(180, 100, 0)

        meta = QFormLayout()
        meta.addRow("plugin_id", self._plugin_id)
        meta.addRow("display_name", self._display_name)
        meta.addRow("schema_version", self._schema_lab)

        if existing_descriptor:
            self._plugin_id.setText(str(existing_descriptor.get("plugin_id") or ""))
            self._display_name.setText(str(existing_descriptor.get("display_name") or ""))

        left = QVBoxLayout()
        left.addLayout(meta)
        left.addWidget(QLabel("Menu screens"))
        left.addWidget(self._tree, 2)

        mid = QVBoxLayout()
        mid.addWidget(QLabel("Screen items"))
        mid.addWidget(self._detail, 1)
        mid.addWidget(QLabel("OSD types (non-built-in)"))
        mid.addWidget(self._osd_list, 1)
        mid.addWidget(QLabel("Runtime dialogs (trigger)"))
        mid.addWidget(self._dlg_list, 1)

        right = QVBoxLayout()
        right.addWidget(QLabel("JSON preview"))
        right.addWidget(self._preview, 1)

        row = QHBoxLayout()
        row.addLayout(left, 2)
        row.addLayout(mid, 2)
        row.addLayout(right, 2)
        outer = QVBoxLayout(self)
        outer.addLayout(row)

        btn_row = QHBoxLayout()
        exp = QPushButton("Export…")
        imp = QPushButton("Import…")
        exp.clicked.connect(self._export)
        imp.clicked.connect(self._import)
        btn_row.addWidget(exp)
        btn_row.addWidget(imp)
        btn_row.addStretch(1)
        outer.addLayout(btn_row)

        self._populate_lists()
        self._tree.currentItemChanged.connect(self._on_screen_pick)
        self._osd_list.itemChanged.connect(self._refresh_preview)
        self._plugin_id.textChanged.connect(self._refresh_preview)
        self._display_name.textChanged.connect(self._refresh_preview)

        if existing_descriptor:
            try:
                v = validate_descriptor(cast(dict[str, Any], existing_descriptor))
                self._apply_import(dict(v))
            except Exception:
                self._connect_dialog_signals()
                self._refresh_preview()
        else:
            self._connect_dialog_signals()
            self._refresh_preview()

    def _connect_dialog_signals(self) -> None:
        for dr in self._dialog_rows:
            dr.line_edit.textChanged.connect(self._refresh_preview)

    def _disconnect_dialog_signals(self) -> None:
        for dr in self._dialog_rows:
            try:
                dr.line_edit.textChanged.disconnect(self._refresh_preview)
            except TypeError:
                pass

    def _candidate_screens(self) -> list[MenuScreen]:
        out: list[MenuScreen] = []
        for sc in self._model.screens.values():
            if sc.screen_type != "static" or sc.editor_created:
                out.append(sc)
        return out

    def _populate_lists(self) -> None:
        self._disconnect_dialog_signals()
        self._tree.clear()
        self._screen_checks.clear()
        self._ghost_menu_screens.clear()
        self._ghost_osd_types.clear()
        self._dialog_rows.clear()
        self._dlg_list.clear()

        builtins = builtin_type_names()
        reg = merged_type_registry()
        self._osd_list.clear()
        self._osd_items.clear()
        for name, m in sorted(reg.items(), key=lambda x: x[0].lower()):
            if name in builtins:
                continue
            it = QListWidgetItem(f"{m.label} ({name})")
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked)
            it.setData(Qt.ItemDataRole.UserRole, name)
            self._osd_list.addItem(it)
            self._osd_items[name] = it

        for sc in sorted(
            (s for s in self._model.screens.values() if s.screen_type == "runtime_dialog"),
            key=lambda x: x.name.lower(),
        ):
            self._append_dialog_row_model(sc)

        for sc in sorted(self._candidate_screens(), key=lambda x: (x.title or x.name).lower()):
            path = self._model.path_to_screen(sc.name)
            path_s = " / ".join(path) if path else "(unreachable)"
            twi = QTreeWidgetItem([sc.title or sc.name, path_s, str(sc.screen_type or ""), ""])
            twi.setData(0, ROLE_SCREEN_NAME, sc.name)
            twi.setData(0, ROLE_IS_GHOST_SCREEN, False)
            cb = QCheckBox()
            cb.setChecked(True)
            cb.toggled.connect(self._refresh_preview)
            self._tree.addTopLevelItem(twi)
            self._tree.setItemWidget(twi, 3, cb)
            self._screen_checks[sc.name] = cb

        self._connect_dialog_signals()

    def _append_dialog_row_model(self, sc: MenuScreen) -> None:
        row = QWidget()
        hl = QHBoxLayout(row)
        hl.setContentsMargins(2, 2, 2, 2)
        le = QLineEdit()
        le.setText(sc.trigger_command or "")
        hl.addWidget(QLabel(sc.name))
        hl.addWidget(le, 1)
        item = QListWidgetItem()
        self._dlg_list.addItem(item)
        item.setSizeHint(row.sizeHint())
        self._dlg_list.setItemWidget(item, row)
        self._dialog_rows.append(
            _DialogRow(
                name=sc.name,
                line_edit=le,
                orphan=False,
                file_payload=None,
                screen=sc,
                file_overlay=None,
            )
        )

    def _append_dialog_row_orphan(self, payload: dict[str, Any]) -> None:
        name = str(payload.get("dialog_name") or "")
        row = QWidget()
        hl = QHBoxLayout(row)
        hl.setContentsMargins(2, 2, 2, 2)
        warn = QLabel("(!)")
        warn.setStyleSheet(f"color: {self._warn.name()}; font-weight: bold;")
        warn.setToolTip(_GHOST_TIP_DIALOG)
        hl.addWidget(warn)
        hl.addWidget(QLabel(name))
        le = QLineEdit()
        le.setText(str(payload.get("trigger_command") or ""))
        hl.addWidget(le, 1)
        item = QListWidgetItem()
        self._dlg_list.addItem(item)
        item.setSizeHint(row.sizeHint())
        self._dlg_list.setItemWidget(item, row)
        self._dialog_rows.append(
            _DialogRow(
                name=name,
                line_edit=le,
                orphan=True,
                file_payload=copy.deepcopy(payload),
                screen=None,
                file_overlay=None,
            )
        )

    def _on_screen_pick(self, cur: QTreeWidgetItem | None, _prev: QTreeWidgetItem | None) -> None:
        self._detail.clear()
        if cur is None:
            return
        name = cur.data(0, ROLE_SCREEN_NAME)
        if not isinstance(name, str):
            return
        ghost = bool(cur.data(0, ROLE_IS_GHOST_SCREEN))
        if ghost:
            data = self._ghost_menu_screens.get(name)
            if not data:
                return
            items_raw = data.get("items") or []
            for mid in items_raw:
                if not isinstance(mid, dict):
                    self._detail.addItem(repr(mid))
                    continue
                try:
                    it = _menu_item_from_descriptor(cast(MenuItemDescriptor, mid))
                    self._detail.addItem(repr(it))
                except Exception as e:
                    self._detail.addItem(f"(invalid item) {e}")
            return
        sc = self._model.get(name)
        if not sc:
            return
        for it in sc.items:
            self._detail.addItem(repr(it))

    def _gather_export_dict(self) -> dict[str, Any]:
        screens_out: list[dict[str, Any]] = []
        for i in range(self._tree.topLevelItemCount()):
            twi = self._tree.topLevelItem(i)
            name = twi.data(0, ROLE_SCREEN_NAME)
            if not isinstance(name, str):
                continue
            cb = self._screen_checks.get(name)
            if cb is None or not cb.isChecked():
                continue
            ghost = bool(twi.data(0, ROLE_IS_GHOST_SCREEN))
            if ghost:
                snap = self._ghost_menu_screens.get(name)
                if snap:
                    screens_out.append(copy.deepcopy(snap))
            else:
                sc = self._model.get(name)
                if sc is not None:
                    screens_out.append(screen_to_menu_screen_descriptor(self._model, sc))

        osd_out: list[dict[str, Any]] = []
        reg = merged_type_registry()
        for name, lit in self._osd_items.items():
            if lit.checkState() != Qt.CheckState.Checked:
                continue
            meta = reg.get(name)
            if meta is not None:
                osd_out.append(osd_meta_to_descriptor_dict(name, meta))
            else:
                ghost = self._ghost_osd_types.get(name)
                if ghost:
                    osd_out.append(copy.deepcopy(ghost))

        dlg_out: list[dict[str, Any]] = []
        for dr in self._dialog_rows:
            trig = dr.line_edit.text().strip()
            if not trig:
                continue
            if dr.orphan and dr.file_payload is not None:
                d = copy.deepcopy(dr.file_payload)
                d["trigger_command"] = trig
                dlg_out.append(d)
            elif dr.screen is not None:
                d = runtime_screen_to_dialog_dict(dr.screen)
                d["trigger_command"] = trig
                if dr.file_overlay is not None:
                    ov = dr.file_overlay
                    if ov.get("title") is not None:
                        d["title"] = str(ov.get("title") or "")
                    items_raw = ov.get("items")
                    if isinstance(items_raw, list):
                        d["items"] = copy.deepcopy(items_raw)
                dlg_out.append(d)

        raw = build_descriptor_dict(
            self._plugin_id.text().strip() or "plugin",
            self._display_name.text().strip() or "Plugin",
            screens_out,
            osd_out,
            dlg_out,
        )
        return validate_descriptor(raw)

    def _refresh_preview(self) -> None:
        try:
            d = self._gather_export_dict()
            self._preview.setPlainText(json.dumps(dict(d), indent=2))
        except Exception as e:
            self._preview.setPlainText(f"(invalid) {e}")

    def _export(self) -> None:
        try:
            d = self._gather_export_dict()
        except Exception as e:
            QMessageBox.warning(self, "Descriptor", str(e))
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export descriptor", "", "JSON (*.json);;All files (*)")
        if not path:
            return
        p = Path(path)
        try:
            if p.is_file():
                backup_file(p)
            p.write_text(json.dumps(dict(d), indent=2), encoding="utf-8")
            if callable(self._on_export):
                self._on_export(dict(d))
            QMessageBox.information(self, "Descriptor", f"Wrote {p}")
        except OSError as e:
            QMessageBox.critical(self, "Descriptor", str(e))

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import descriptor", "", "JSON (*.json);;All files (*)")
        if not path:
            return
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("root must be object")
            v = validate_descriptor(cast(dict[str, Any], raw))
            data = dict(v)
        except Exception as e:
            QMessageBox.critical(self, "Import failed", str(e))
            return
        self._plugin_id.setText(str(data.get("plugin_id") or ""))
        self._display_name.setText(str(data.get("display_name") or ""))
        self._apply_import(data)

    def _apply_import(self, data: dict[str, Any]) -> None:
        self._disconnect_dialog_signals()

        ms_raw = list(data.get("menu_screens") or [])
        imported_screen_names = {str(x.get("screen_name") or "") for x in ms_raw if isinstance(x, dict)}
        imported_screen_names.discard("")

        self._ghost_menu_screens = {}
        for entry in ms_raw:
            if not isinstance(entry, dict):
                continue
            sn = str(entry.get("screen_name") or "").strip()
            if not sn or sn in self._model.screens:
                continue
            self._ghost_menu_screens[sn] = copy.deepcopy(entry)

        ot_raw = list(data.get("osd_types") or [])
        imported_type_names = {str(x.get("type_name") or "") for x in ot_raw if isinstance(x, dict)}
        imported_type_names.discard("")

        self._ghost_osd_types = {}
        reg = merged_type_registry()
        builtins = builtin_type_names()
        for entry in ot_raw:
            if not isinstance(entry, dict):
                continue
            tn = str(entry.get("type_name") or "").strip()
            if not tn or tn in builtins or tn in reg:
                continue
            self._ghost_osd_types[tn] = copy.deepcopy(entry)

        used_types = _types_used_in_collection(self._osd_collection)

        self._tree.clear()
        self._screen_checks.clear()

        for sc in sorted(self._candidate_screens(), key=lambda x: (x.title or x.name).lower()):
            path = self._model.path_to_screen(sc.name)
            path_s = " / ".join(path) if path else "(unreachable)"
            twi = QTreeWidgetItem([sc.title or sc.name, path_s, str(sc.screen_type or ""), ""])
            twi.setData(0, ROLE_SCREEN_NAME, sc.name)
            twi.setData(0, ROLE_IS_GHOST_SCREEN, False)
            cb = QCheckBox()
            cb.setChecked(sc.name in imported_screen_names)
            cb.toggled.connect(self._refresh_preview)
            self._tree.addTopLevelItem(twi)
            self._tree.setItemWidget(twi, 3, cb)
            self._screen_checks[sc.name] = cb

        ghost_order = [
            str(e.get("screen_name") or "")
            for e in ms_raw
            if isinstance(e, dict) and str(e.get("screen_name") or "").strip() in self._ghost_menu_screens
        ]
        seen_ghost: set[str] = set()
        for sn in ghost_order:
            if sn in seen_ghost or sn not in self._ghost_menu_screens:
                continue
            seen_ghost.add(sn)
            entry = self._ghost_menu_screens[sn]
            title = str(entry.get("title") or sn)
            pp = entry.get("parent_path") or []
            path_s = " / ".join(pp) if isinstance(pp, list) and pp else "(from file)"
            twi = QTreeWidgetItem([title, path_s, "ghost", ""])
            twi.setData(0, ROLE_SCREEN_NAME, sn)
            twi.setData(0, ROLE_IS_GHOST_SCREEN, True)
            br = QBrush(self._muted)
            for c in range(3):
                twi.setForeground(c, br)
            twi.setToolTip(0, _GHOST_TIP_SCREEN)
            twi.setToolTip(1, _GHOST_TIP_SCREEN)
            twi.setToolTip(2, _GHOST_TIP_SCREEN)
            cb = QCheckBox()
            cb.setChecked(True)
            cb.setToolTip(_GHOST_TIP_SCREEN)
            cb.toggled.connect(self._refresh_preview)
            self._tree.addTopLevelItem(twi)
            self._tree.setItemWidget(twi, 3, cb)
            self._screen_checks[sn] = cb

        self._osd_list.blockSignals(True)
        try:
            existing_extra = list(self._ghost_osd_types.keys())
            for name in sorted(existing_extra, key=str.lower):
                if name in self._osd_items:
                    continue
                it = QListWidgetItem(f"{name} (descriptor only)")
                it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                it.setCheckState(
                    Qt.CheckState.Checked if name in imported_type_names else Qt.CheckState.Unchecked
                )
                it.setData(Qt.ItemDataRole.UserRole, name)
                br = QBrush(self._muted)
                it.setForeground(br)
                it.setToolTip(_GHOST_TIP_OSD_REGISTRY)
                self._osd_list.addItem(it)
                self._osd_items[name] = it

            for name, lit in sorted(self._osd_items.items(), key=lambda x: x[0].lower()):
                in_file = name in imported_type_names
                lit.setCheckState(Qt.CheckState.Checked if in_file else Qt.CheckState.Unchecked)
                in_reg = name in reg and name not in builtins
                if not in_reg:
                    continue
                grey = in_file and name not in used_types
                if grey:
                    lit.setForeground(QBrush(self._muted))
                    lit.setToolTip(_GHOST_TIP_OSD_TYPE)
                else:
                    lit.setForeground(QBrush(QColor(0, 0, 0)))
                    lit.setToolTip("")
        finally:
            self._osd_list.blockSignals(False)

        self._dlg_list.clear()
        self._dialog_rows.clear()
        dlg_raw = list(data.get("dialogs") or [])
        seen_dialog: set[str] = set()

        for d in dlg_raw:
            if not isinstance(d, dict):
                continue
            dn = str(d.get("dialog_name") or "").strip()
            if not dn:
                continue
            seen_dialog.add(dn)
            sc = self._model.get(dn)
            if sc is not None and sc.screen_type == "runtime_dialog":
                row = QWidget()
                hl = QHBoxLayout(row)
                hl.setContentsMargins(2, 2, 2, 2)
                le = QLineEdit()
                le.setText(str(d.get("trigger_command") or sc.trigger_command or ""))
                hl.addWidget(QLabel(dn))
                hl.addWidget(le, 1)
                item = QListWidgetItem()
                self._dlg_list.addItem(item)
                item.setSizeHint(row.sizeHint())
                self._dlg_list.setItemWidget(item, row)
                self._dialog_rows.append(
                    _DialogRow(
                        name=dn,
                        line_edit=le,
                        orphan=False,
                        file_payload=None,
                        screen=sc,
                        file_overlay=copy.deepcopy(cast(dict[str, Any], d)),
                    )
                )
            else:
                self._append_dialog_row_orphan(cast(dict[str, Any], d))

        for sc in sorted(
            (s for s in self._model.screens.values() if s.screen_type == "runtime_dialog"),
            key=lambda x: x.name.lower(),
        ):
            if sc.name in seen_dialog:
                continue
            self._append_dialog_row_model(sc)

        self._connect_dialog_signals()
        self._refresh_preview()


def open_descriptor_editor_dialog(
    parent: QWidget,
    menu_model: MenuModel,
    osd_collection: OsdCollection,
    existing_descriptor: dict[str, Any] | None = None,
    on_export: object | None = None,
) -> None:
    from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QVBoxLayout

    dlg = QDialog(parent)
    dlg.setWindowTitle("Descriptor editor")
    dlg.resize(1100, 700)
    vl = QVBoxLayout(dlg)
    body = DescriptorEditorDialog(
        dlg,
        menu_model,
        osd_collection,
        existing_descriptor=existing_descriptor,
        on_export=on_export,
    )
    vl.addWidget(body)
    bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    bb.rejected.connect(dlg.reject)
    bb.accepted.connect(dlg.accept)
    vl.addWidget(bb)
    dlg.exec()
