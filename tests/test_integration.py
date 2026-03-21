"""End-to-end smoke tests (LoadedConfig, collection, scene, menu, export)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from navit_osd_editor.canvas.osd_scene import OsdScene
from navit_osd_editor.core.coordinates import Coordinate
from navit_osd_editor.core.osd_types import builtin_registry
from navit_osd_editor.core.screen_model import ScreenModel
from navit_osd_editor.export.navitosd_export import NavitOsdExporter
from navit_osd_editor.export.scale_layout import LayoutScaler
from navit_osd_editor.menu.html_menu_parser import find_gui_element, parse_gui_element
from navit_osd_editor.menu.html_menu_writer import MenuHtmlWriter
from navit_osd_editor.menu.menu_tree_widget import MenuTreeWidget
from navit_osd_editor.model.menu_model import MenuLink, MenuModel, MenuScreen
from navit_osd_editor.model.osd_collection import OsdCollection
from navit_osd_editor.model.undo_stack import RemoveOsdElementCommand, SetCoordinateCommand, UndoStack
from navit_osd_editor.plugins.descriptor_loader import (
    LoadResult,
    merge_menu_screens,
    merge_osd_types,
    merge_runtime_dialogs,
)
from navit_osd_editor.plugins.descriptor_schema import validate_descriptor
from navit_osd_editor.xmlio.document import LoadedConfig

GOLDEN = Path(__file__).resolve().parent / "golden"
MINIMAL = GOLDEN / "minimal_navit.xml"
ROOT_XI = GOLDEN / "root_xinclude.xml"
FRAG = GOLDEN / "fragment_osd.xml"


def _osd_snapshot(cfg: LoadedConfig) -> list[dict[str, str]]:
    out = []
    for el in cfg.iter_osd_elements():
        out.append(
            {
                "type": el.get("type") or "",
                "x": el.get("x") or "",
                "y": el.get("y") or "",
                "w": el.get("w") or "",
                "h": el.get("h") or "",
                "enabled": el.get("enabled") or "",
            }
        )
    return out


def test_remove_osd_element_undo(tmp_path: Path) -> None:
    dst = tmp_path / "out.xml"
    shutil.copy(MINIMAL, dst)
    cfg = LoadedConfig(dst)
    col = OsdCollection.from_loaded_config(cfg)
    undo = UndoStack()
    osd = next(iter(col))
    undo.push(RemoveOsdElementCommand(col, cfg, osd))
    assert len(col) == 0
    assert len(list(cfg.iter_osd_elements())) == 0
    undo.undo()
    assert len(col) == 1
    assert len(list(cfg.iter_osd_elements())) == 1


def test_open_save_roundtrip(tmp_path: Path) -> None:
    dst = tmp_path / "out.xml"
    shutil.copy(MINIMAL, dst)
    cfg = LoadedConfig(dst)
    col = OsdCollection.from_loaded_config(cfg)
    undo = UndoStack()
    scene = OsdScene(ScreenModel(800, 480, True), col, undo)
    assert len(scene.collection) == 1
    m = MenuModel()
    m.add_screen(MenuScreen(name="S", title="S"))
    tree = MenuTreeWidget(m, undo, on_changed=None)
    assert tree.topLevelItemCount() >= 1

    cfg.save()
    raw = dst.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    cfg2 = LoadedConfig(dst)
    assert _osd_snapshot(cfg) == _osd_snapshot(cfg2)


def test_open_xinclude_roundtrip(tmp_path: Path) -> None:
    d = tmp_path / "cfg"
    d.mkdir()
    shutil.copy(ROOT_XI, d / "root_xinclude.xml")
    shutil.copy(FRAG, d / "fragment_osd.xml")
    cfg = LoadedConfig(d / "root_xinclude.xml")
    col = OsdCollection.from_loaded_config(cfg)
    assert len(col) == 1
    cfg.save()
    root_text = (d / "root_xinclude.xml").read_text(encoding="utf-8")
    assert "xi:include" in root_text
    frag_text = (d / "fragment_osd.xml").read_text(encoding="utf-8")
    assert "osd" in frag_text
    assert frag_text.count("<osd") >= 1


def test_scale_export_reload(tmp_path: Path) -> None:
    d = tmp_path / "w"
    d.mkdir()
    shutil.copy(MINIMAL, d / "m.xml")
    cfg = LoadedConfig(d / "m.xml")
    col = OsdCollection.from_loaded_config(cfg)
    scaled = LayoutScaler.scale(col, ScreenModel(800, 480, True), ScreenModel(1280, 720, True), None)
    outp = d / "navitOSD.xml"
    NavitOsdExporter.export_osd_only(scaled, outp)
    root_xml = d / "with_inc.xml"
    root_xml.write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<config xmlns:xi="http://www.w3.org/2001/XInclude">\n'
        f'<xi:include href="{outp.name}"/>\n'
        "</config>\n",
        encoding="utf-8",
    )
    cfg2 = LoadedConfig(root_xml)
    osd = next(cfg2.iter_osd_elements())
    assert osd.get("x") == "16"
    assert osd.get("y") == "-30"
    assert osd.get("w") == "96"
    assert osd.get("h") == "90"


def test_menu_parse_write_roundtrip(tmp_path: Path) -> None:
    copy = tmp_path / "navit.xml"
    shutil.copy(GOLDEN / "navit_with_gui_menu.xml", copy)
    cfg = LoadedConfig(copy)
    gui = find_gui_element(cfg.root)
    assert gui is not None
    m1 = parse_gui_element(gui)
    names1 = list(m1.screens.keys())
    counts1 = {n: len(m1.screens[n].items) for n in names1}
    MenuHtmlWriter.write_to_gui_element(gui, m1)
    cfg.save()
    cfg2 = LoadedConfig(copy)
    gui2 = find_gui_element(cfg2.root)
    assert gui2 is not None
    m2 = parse_gui_element(gui2)
    assert list(m2.screens.keys()) == names1
    for n in names1:
        assert len(m2.screens[n].items) == counts1[n]


def test_unsaved_changes_flag(qapp, tmp_path: Path) -> None:
    p = tmp_path / "m.xml"
    shutil.copy(MINIMAL, p)
    cfg = LoadedConfig(p)
    col = OsdCollection.from_loaded_config(cfg)
    undo = UndoStack()
    undo.set_clean()
    osd = next(iter(col))
    new_x = Coordinate(kind="px", value=99.0, negative_anchor=False)
    undo.push(SetCoordinateCommand(osd, "x", new_x))
    assert not undo.is_clean()
    undo.undo()
    assert undo.is_clean()


def test_descriptor_merge_into_open_file() -> None:
    pkg = Path(__file__).resolve().parents[1] / "navit_osd_editor" / "plugins"
    raw = json.loads((pkg / "driver_break_descriptor.json").read_text(encoding="utf-8"))
    desc = validate_descriptor(raw)
    lr = LoadResult(descriptors=[desc], errors=[])

    base = MenuModel()
    st = MenuScreen(name="Settings", title="Settings", items=[])
    pl = MenuScreen(name="Plugins", title="Plugins", items=[])
    db = MenuScreen(name="Driver Break", title="Driver Break", items=[])
    base.add_screen(st)
    base.add_screen(pl)
    base.add_screen(db)
    st.items.append(MenuLink(target="Plugins", label="p"))
    pl.items.append(MenuLink(target="Driver Break", label="d"))

    merged = merge_menu_screens(base, lr)
    assert "Profiles" in merged.screens
    assert "EV Settings" in merged.screens
    hiking = merged.screens.get("Hiking")
    assert hiking is not None
    assert any(isinstance(x, MenuLink) and x.target == "Hiking breaks" for x in hiking.items)

    with_dialogs = merge_runtime_dialogs(merged, lr)
    assert "driver_break_configure_intervals" in with_dialogs.screens
    assert any(
        isinstance(x, MenuLink) and x.target == "driver_break_configure_intervals"
        for sc in with_dialogs.screens.values()
        for x in sc.items
    )

    reg = merge_osd_types(builtin_registry(), lr)
    assert "ev_battery_soc" in reg
    assert reg["ev_battery_soc"].default_w == 150
