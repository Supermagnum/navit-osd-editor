"""MenuModel hierarchy helpers and related undo / descriptor export."""

from __future__ import annotations

import json

import pytest

from navit_osd_editor.menu.add_screen_dialog import AddScreenDialog
from navit_osd_editor.model.menu_model import MenuLink, MenuModel, MenuScreen
from navit_osd_editor.model.undo_stack import (
    AddChildScreenCommand,
    RenameScreenCommand,
    ReparentScreenCommand,
    UndoStack,
)
from navit_osd_editor.plugins.descriptor_editor import build_descriptor_dict, menu_item_to_descriptor_dict
from navit_osd_editor.plugins.descriptor_schema import SCHEMA_VERSION, validate_descriptor


def _three_level_model() -> MenuModel:
    m = MenuModel()
    a = MenuScreen(name="A", title="TA")
    b = MenuScreen(name="B", title="TB")
    c = MenuScreen(name="C", title="TC")
    x = MenuScreen(name="X", title="TX")
    m.add_screen(a)
    m.add_screen(b)
    m.add_screen(c)
    m.add_screen(x)
    a.items.append(MenuLink(target="B"))
    b.items.append(MenuLink(target="C"))
    return m


def test_path_to_screen_three_levels() -> None:
    m = _three_level_model()
    assert m.path_to_screen("C") == ["A", "B", "C"]
    assert m.path_to_screen("A") == ["A"]
    assert m.path_to_screen("X") is None


def test_children_of_order() -> None:
    m = MenuModel()
    p = MenuScreen(name="P", title="P")
    c1 = MenuScreen(name="C1", title="")
    c2 = MenuScreen(name="C2", title="")
    m.add_screen(p)
    m.add_screen(c1)
    m.add_screen(c2)
    p.items.extend([MenuLink(target="C1"), MenuLink(target="C2")])
    ch = m.children_of("P")
    assert [s.name for s in ch] == ["C1", "C2"]


def test_reparent_screen_updates_links() -> None:
    m = _three_level_model()
    m2 = m.reparent_screen("C", "A")
    assert m2.linking_parent("C") == "A"
    assert m2.linking_parent("B") == "A"
    assert not any(isinstance(it, MenuLink) and it.target == "C" for it in m2.get("B").items)


def test_reparent_screen_cycle() -> None:
    m = _three_level_model()
    with pytest.raises(ValueError, match="cycle"):
        m.reparent_screen("B", "C")


def test_add_child_screen() -> None:
    m = MenuModel()
    p = MenuScreen(name="P", title="P")
    m.add_screen(p)
    child = MenuScreen(name="N", title="N", editor_created=True)
    m2 = m.add_child_screen("P", child)
    assert m2.get("N") is not None
    assert m2.linking_parent("N") == "P"
    assert m2.path_to_screen("N") == ["P", "N"]


def test_depth_of() -> None:
    m = _three_level_model()
    assert m.depth_of("A") == 0
    assert m.depth_of("B") == 1
    assert m.depth_of("C") == 2
    assert m.depth_of("X") is None


def test_reparent_screen_command_undo() -> None:
    m = _three_level_model()
    u = UndoStack()
    old = m.linking_parent("C")
    u.push(ReparentScreenCommand(m, "C", old, "A", on_changed=None))
    assert m.path_to_screen("C") == ["A", "C"]
    u.undo()
    assert m.path_to_screen("C") == ["A", "B", "C"]


def test_add_child_screen_command_undo() -> None:
    m = MenuModel()
    p = MenuScreen(name="P", title="P")
    m.add_screen(p)
    u = UndoStack()
    ch = MenuScreen(name="N", title="N", editor_created=True)
    u.push(AddChildScreenCommand(m, "P", ch, on_changed=None))
    assert m.get("N") is not None
    u.undo()
    assert m.get("N") is None


def test_rename_screen_command() -> None:
    m = MenuModel()
    s = MenuScreen(name="S", title="old")
    m.add_screen(s)
    u = UndoStack()
    u.push(RenameScreenCommand(m, "S", "old", "new", on_changed=None))
    assert m.get("S").title == "new"
    u.undo()
    assert m.get("S").title == "old"


def test_build_descriptor_dict_validate_and_roundtrip() -> None:
    d = build_descriptor_dict(
        "p",
        "P",
        [{"screen_name": "S", "parent_path": ["A"], "title": "T", "items": []}],
        [],
        [{"dialog_name": "D", "title": "T", "trigger_command": "foo", "items": []}],
    )
    assert d["schema_version"] == SCHEMA_VERSION
    v = validate_descriptor(d)
    raw = json.dumps(dict(v))
    json.loads(raw)


def test_menu_item_to_descriptor_button() -> None:
    from navit_osd_editor.model.menu_model import MenuButton

    mid = menu_item_to_descriptor_dict(MenuButton(src="gui_active", onclick="x()", label="L"))
    assert mid["item_type"] == "button"
    assert mid["src"] == "gui_active"


def test_add_screen_dialog_ok_disabled_empty_name(qapp) -> None:
    m = MenuModel()
    r = MenuScreen(name="Root", title="Root")
    m.add_screen(r)
    dlg = AddScreenDialog(None, m, None, None)
    assert not dlg._btn_ok.isEnabled()
    bx = dlg._boxes[0]
    j = bx.findData("Root")
    assert j >= 0
    bx.setCurrentIndex(j)
    dlg._name.setText("NewOne")
    dlg._sync_validate()
    assert dlg._btn_ok.isEnabled()
    dlg._name.setText("Root")
    dlg._sync_validate()
    assert not dlg._btn_ok.isEnabled()


def test_add_screen_dialog_preselected_parent_chain(qapp) -> None:
    m = _three_level_model()
    dlg = AddScreenDialog(None, m, "B", None)
    assert dlg._deepest_selected_parent() == "B"


def test_driver_break_descriptor_file_validates() -> None:
    from pathlib import Path

    from navit_osd_editor.plugins.descriptor_schema import validate_descriptor

    p = (
        Path(__file__).resolve().parents[1]
        / "navit_osd_editor"
        / "plugins"
        / "driver_break_descriptor.json"
    )
    validate_descriptor(json.loads(p.read_text(encoding="utf-8")))
