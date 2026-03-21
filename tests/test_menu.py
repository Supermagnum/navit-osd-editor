"""Menu HTML parser, model, writer, undo, tree widget (headless Qt where needed)."""

from __future__ import annotations

from pathlib import Path

import pytest
from lxml import etree
from PyQt6.QtWidgets import QDialog, QPushButton

from navit_osd_editor.core.screen_model import ScreenModel
from navit_osd_editor.menu.add_screen_dialog import AddScreenDialog
from navit_osd_editor.menu.breadcrumb_bar import MenuBreadcrumbBar
from navit_osd_editor.menu.html_menu_parser import MenuHtmlParser, find_gui_element, parse_gui_cdata
from navit_osd_editor.menu.html_menu_writer import MenuHtmlWriter
from navit_osd_editor.menu.menu_tree_widget import (
    KIND_SCREEN,
    ROLE_KIND,
    ROLE_SCREEN_CTX,
    MenuTreeWidget,
)
from navit_osd_editor.menu.source_scanner import MenuDiff, diff_models, scan_source_tree
from navit_osd_editor.model.menu_model import MenuButton, MenuLink, MenuModel, MenuScreen
from navit_osd_editor.model.undo_stack import ReorderItemsCommand, UndoStack


GOLDEN = Path(__file__).resolve().parent / "golden" / "menu_cdata.html"


def _count_tree_items(tw: MenuTreeWidget) -> int:
    def rec(it) -> int:
        n = 1
        for i in range(it.childCount()):
            n += rec(it.child(i))
        return n

    total = 0
    for i in range(tw.topLevelItemCount()):
        total += rec(tw.topLevelItem(i))
    return total


def test_parse_golden_screens_and_reachability() -> None:
    raw = GOLDEN.read_text(encoding="utf-8")
    m = parse_gui_cdata(raw)
    assert m.root_screen_name == "Main Menu"
    names = list(m.screens.keys())
    assert "Main Menu" in names
    assert "Settings" in names
    assert "Orphan" in names
    reach = m.screens_reachable_from("Main Menu")
    assert "Settings" in reach
    assert "Orphan" not in reach


def test_roundtrip_preserves_semantics() -> None:
    raw = GOLDEN.read_text(encoding="utf-8")
    m1 = parse_gui_cdata(raw)
    c2 = m1.to_cdata()
    m2 = parse_gui_cdata(c2)
    assert list(m1.screens.keys()) == list(m2.screens.keys())
    for name in m1.screens:
        a, b = m1.screens[name], m2.screens[name]
        assert len(a.items) == len(b.items)
        for ia, ib in zip(a.items, b.items):
            assert type(ia) is type(ib)
            if isinstance(ia, MenuButton) and isinstance(ib, MenuButton):
                assert ia.src == ib.src
                assert ia.cond == ib.cond
                assert ia.onclick == ib.onclick
                assert ia.script == ib.script


def test_writer_script_after_img() -> None:
    m = MenuModel()
    s = MenuScreen(name="S", title="S", dirty=True)
    b = MenuButton(src="gui_active", onclick="x()", script="write(label)")
    s.items.append(b)
    m.add_screen(s)
    out = MenuHtmlWriter().serialize(m)
    assert "<img" in out
    assert "<script>write(label)</script>" in out
    i_img = out.index("<img")
    i_sc = out.index("<script>")
    assert i_sc > i_img


def test_source_scanner_minimal_c_file(tmp_path: Path) -> None:
    frag = "<html><a name='FromC'><text>FromC</text><img src='a' onclick='b()'/></a></html>"
    c_file = tmp_path / "gui_internal_test.c"
    c_file.write_text(f'/* test */\nstatic char *m = "{frag}";\n', encoding="utf-8")
    m = scan_source_tree(tmp_path)
    assert "FromC" in m.screens


def test_menu_diff_summary() -> None:
    a = MenuModel()
    a.add_screen(MenuScreen(name="OnlyA", title="A"))
    b = MenuModel()
    b.add_screen(MenuScreen(name="OnlyB", title="B"))
    d = diff_models(a, b)
    assert d.has_differences
    s = d.summary()
    assert "OnlyA" in s and "OnlyB" in s


def test_menu_diff_screen_item_diffs() -> None:
    a = MenuModel()
    sa = MenuScreen(name="S", title="S")
    sa.items.append(MenuButton(src="a"))
    a.add_screen(sa)
    b = MenuModel()
    sb = MenuScreen(name="S", title="S")
    sb.items.extend([MenuButton(src="a"), MenuButton(src="b")])
    b.add_screen(sb)
    d = diff_models(a, b)
    assert d.screen_item_diffs == {"S": (1, 2)}
    assert "Screen item count differences" in d.summary()


def test_scan_source_cdata_adjacent_strings(tmp_path: Path) -> None:
    c_file = tmp_path / "gui_internal_scan.c"
    c_file.write_text(
        'static const char *menu_html =\n'
        '"<html>\\n"\n'
        '"<a name=\'ZFromC\'><text>Z</text></a></html>";\n',
        encoding="utf-8",
    )
    m = scan_source_tree(tmp_path, mode="cdata")
    assert "ZFromC" in m.screens
    assert m.screens["ZFromC"].source_file == c_file.resolve()


def test_scan_source_plugin_dir_tags_file(tmp_path: Path) -> None:
    main = tmp_path / "main"
    plug = tmp_path / "plug"
    main.mkdir()
    plug.mkdir()
    (main / "gui_internal_main.c").write_text(
        '"<html><a name=\'MainOnly\'><text>x</text></a></html>"\n', encoding="utf-8"
    )
    (plug / "foo_plugin.c").write_text(
        '"<html><a name=\'PlugOnly\'><text>x</text></a></html>"\n', encoding="utf-8"
    )
    m = scan_source_tree(main, mode="heuristic", plugin_dirs=[plug])
    assert "MainOnly" in m.screens
    assert "PlugOnly" in m.screens
    assert m.screens["PlugOnly"].source_file is not None


def test_reorder_items_undo() -> None:
    m = MenuModel()
    s = MenuScreen(name="Z", title="Z")
    b1, b2, b3 = MenuButton(src="1"), MenuButton(src="2"), MenuButton(src="3")
    s.items = [b1, b2, b3]
    m.add_screen(s)
    undo = UndoStack()
    old = list(s.items)
    new = [b1, b3, b2]
    undo.push(ReorderItemsCommand(m, "Z", old, new))
    assert [x.src for x in s.items] == ["1", "3", "2"]
    undo.undo()
    assert [x.src for x in s.items] == ["1", "2", "3"]


def test_menu_tree_unreachable_group(qapp) -> None:
    raw = GOLDEN.read_text(encoding="utf-8")
    m = parse_gui_cdata(raw)
    u = UndoStack()
    tw = MenuTreeWidget(m, u, on_changed=None)
    n = _count_tree_items(tw)
    assert n >= 6
    titles = []
    for i in range(tw.topLevelItemCount()):
        titles.append(tw.topLevelItem(i).text(0))
    assert any("[Unreachable]" in t for t in titles)


def test_menu_breadcrumb_matches_path(qapp) -> None:
    raw = GOLDEN.read_text(encoding="utf-8")
    m = parse_gui_cdata(raw)
    bc = MenuBreadcrumbBar(m)
    bc.set_screen("Settings")
    labels: list[str] = []
    for i in range(bc._row.count()):
        w = bc._row.itemAt(i).widget()
        if isinstance(w, QPushButton):
            labels.append(w.text())
    assert labels == ["Main Menu", "Settings"]


def test_scroll_to_nested_screen_item(qapp) -> None:
    raw = GOLDEN.read_text(encoding="utf-8")
    m = parse_gui_cdata(raw)
    tw = MenuTreeWidget(m, UndoStack(), on_changed=None)
    tw.scroll_to_screen("Settings")
    cur = tw.currentItem()
    assert cur is not None
    assert cur.data(0, ROLE_KIND) == KIND_SCREEN
    assert str(cur.data(0, ROLE_SCREEN_CTX)) == "Settings"


def test_add_child_screen_opens_add_dialog(qapp, monkeypatch) -> None:
    raw = GOLDEN.read_text(encoding="utf-8")
    m = parse_gui_cdata(raw)
    tw = MenuTreeWidget(m, UndoStack(), on_changed=None)
    seen: list[type] = []

    def fake_exec(self) -> int:
        seen.append(type(self))
        return QDialog.DialogCode.Rejected

    monkeypatch.setattr(AddScreenDialog, "exec", fake_exec)
    tw._add_child_screen_dialog("Main Menu")
    assert seen == [AddScreenDialog]


def test_find_gui_and_write_element(tmp_path: Path) -> None:
    gui_xml = tmp_path / "n.xml"
    cdata = "<html><a name='R'><text>R</text></a></html>"
    gui_xml.write_text(
        f'<?xml version="1.0" encoding="UTF-8"?><config><gui type="internal">{cdata}</gui></config>',
        encoding="utf-8",
    )
    root = etree.parse(str(gui_xml)).getroot()
    assert root is not None
    gui = find_gui_element(root)
    assert gui is not None
    m = parse_gui_cdata(cdata)
    MenuHtmlWriter.write_to_gui_element(gui, m)
    out = etree.tostring(root, encoding="unicode")
    assert "CDATA" in out or "R" in out
