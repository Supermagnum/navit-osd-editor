"""Canvas, scene items, and properties integration (headless Qt)."""

from __future__ import annotations

from pathlib import Path

import pytest
from lxml import etree
from PyQt6.QtCore import QRectF

from navit_osd_editor.canvas.osd_item import OsdGraphicsItem
from navit_osd_editor.canvas.osd_scene import OsdScene
from navit_osd_editor.canvas.properties_panel import PropertiesPanel
from navit_osd_editor.core.coordinates import Coordinate, resolve_to_pixels
from navit_osd_editor.core.screen_model import ScreenModel
from navit_osd_editor.model.osd_collection import OsdCollection
from navit_osd_editor.model.undo_stack import SetAttributeCommand, UndoStack
from navit_osd_editor.settings import AppSettings
from navit_osd_editor.xmlio.document import LoadedConfig


def _write_navit(tmp: Path, root: etree._Element) -> Path:
    p = tmp / "navit.xml"
    etree.ElementTree(root).write(str(p), encoding="utf-8", xml_declaration=True, pretty_print=False)
    return p


def test_ghost_opacity(qapp, tmp_path: Path) -> None:
    root = etree.Element("config")
    etree.SubElement(root, "osd", type="button", x="10", y="10", w="40", h="40", enabled="yes")
    etree.SubElement(root, "osd", type="text", x="60", y="10", w="40", h="40", enabled="no")
    p = _write_navit(tmp_path, root)
    cfg = LoadedConfig(p)
    col = OsdCollection.from_loaded_config(cfg)
    scene = OsdScene(ScreenModel(800, 480), col, UndoStack())
    items = [it for it in scene.items() if isinstance(it, OsdGraphicsItem)]
    opacities = sorted([it.opacity() for it in items])
    assert opacities[0] < 1.0
    assert opacities[-1] == 1.0


def test_move_pushes_undo_and_updates_element(qapp, tmp_path: Path) -> None:
    root = etree.Element("config")
    etree.SubElement(root, "osd", type="button", x="10", y="20", w="50", h="50", enabled="yes")
    p = _write_navit(tmp_path, root)
    cfg = LoadedConfig(p)
    col = OsdCollection.from_loaded_config(cfg)
    undo = UndoStack()
    scene = OsdScene(ScreenModel(800, 480), col, undo)
    osd = next(iter(col))
    item = scene.item_for_osd(osd)
    assert item is not None
    assert osd.element.get("x") == "10"
    item.apply_scene_geometry_for_test(QRectF(100, 20, 50, 50))
    assert osd.element.get("x") == "100"
    assert undo.qt_stack().canUndo()
    undo.undo()
    assert osd.element.get("x") == "10"


def test_negative_anchor_scene_position(qapp, tmp_path: Path) -> None:
    root = etree.Element("config")
    etree.SubElement(root, "osd", type="compass", x="-100", y="-50", w="40", h="40", enabled="yes")
    p = _write_navit(tmp_path, root)
    cfg = LoadedConfig(p)
    col = OsdCollection.from_loaded_config(cfg)
    scene = OsdScene(ScreenModel(800, 480), col, UndoStack())
    osd = next(iter(col))
    item = scene.item_for_osd(osd)
    assert item is not None
    x = resolve_to_pixels(osd.x or Coordinate(kind="px", value=0.0), 800)
    y = resolve_to_pixels(osd.y or Coordinate(kind="px", value=0.0), 480)
    assert x == 700
    assert y == 430


def test_osd_configuration_mask_visibility(qapp, tmp_path: Path) -> None:
    root = etree.Element("config")
    etree.SubElement(root, "osd", type="button", x="10", y="10", w="30", h="30", enabled="yes", osd_configuration="1")
    etree.SubElement(root, "osd", type="text", x="50", y="10", w="30", h="30", enabled="yes", osd_configuration="2")
    p = _write_navit(tmp_path, root)
    cfg = LoadedConfig(p)
    col = OsdCollection.from_loaded_config(cfg)
    scene = OsdScene(ScreenModel(800, 480), col, UndoStack())
    loaded = list(col)
    assert len(loaded) == 2
    item_btn = scene.item_for_osd(loaded[0])
    item_txt = scene.item_for_osd(loaded[1])
    assert item_btn is not None and item_txt is not None
    scene.set_osd_configuration(2)
    assert item_btn.isVisible() is False
    assert item_txt.isVisible() is True
    scene.set_osd_configuration(1)
    assert item_btn.isVisible() is True
    assert item_txt.isVisible() is False


def test_properties_enabled_undo_updates_opacity(qapp, tmp_path: Path) -> None:
    root = etree.Element("config")
    etree.SubElement(root, "osd", type="button", x="10", y="10", w="40", h="40", enabled="yes")
    p = _write_navit(tmp_path, root)
    cfg = LoadedConfig(p)
    col = OsdCollection.from_loaded_config(cfg)
    undo = UndoStack()
    scene = OsdScene(ScreenModel(800, 480), col, undo)
    osd = next(iter(col))
    item = scene.item_for_osd(osd)
    settings = AppSettings()

    def _mod() -> None:
        scene.refresh_all_items()

    panel = PropertiesPanel(undo, settings, on_modified=_mod)
    panel.set_selected(osd)
    assert item.opacity() == 1.0
    undo.push(SetAttributeCommand(osd, "enabled", "no"))
    scene.refresh_all_items()
    assert item.opacity() == pytest.approx(0.35)
    assert undo.qt_stack().canUndo()
    undo.undo()
    scene.refresh_all_items()
    assert item.opacity() == 1.0
