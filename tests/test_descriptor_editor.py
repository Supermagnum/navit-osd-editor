"""Descriptor editor import/export behaviour."""

from __future__ import annotations

from PyQt6.QtWidgets import QWidget

from navit_osd_editor.model.menu_model import MenuScreen, MenuModel
from navit_osd_editor.model.osd_collection import OsdCollection
from navit_osd_editor.plugins.descriptor_editor import DescriptorEditorDialog
from navit_osd_editor.plugins.descriptor_schema import validate_descriptor


def _minimal_descriptor(**kwargs: object) -> dict:
    base = {
        "schema_version": 2,
        "plugin_id": "test_plugin",
        "display_name": "Test",
        "menu_screens": [],
        "osd_types": [],
        "dialogs": [],
    }
    base.update(kwargs)
    return dict(validate_descriptor(base))


def test_import_adds_ghost_menu_screen_to_export(qapp) -> None:
    m = MenuModel()
    m.add_screen(MenuScreen(name="Root", title="Root"))
    col = OsdCollection()
    host = QWidget()
    ed = DescriptorEditorDialog(host, m, col, None, None)
    data = _minimal_descriptor(
        menu_screens=[
            {
                "screen_name": "OnlyInFile",
                "parent_path": ["Root"],
                "title": "Ghost",
                "items": [],
            }
        ],
    )
    ed._apply_import(data)
    out = ed._gather_export_dict()
    names = {x["screen_name"] for x in out["menu_screens"]}
    assert "OnlyInFile" in names


def test_import_osd_type_not_in_registry_listed(qapp) -> None:
    m = MenuModel()
    m.add_screen(MenuScreen(name="R", title="R"))
    col = OsdCollection()
    host = QWidget()
    ed = DescriptorEditorDialog(host, m, col, None, None)
    data = _minimal_descriptor(
        osd_types=[
            {
                "type_name": "phantom_type",
                "display_name": "Phantom",
                "category": "c",
                "default_w": 10,
                "default_h": 10,
                "supported_attributes": ["type", "x", "y", "w", "h", "enabled"],
                "supports_resize": True,
                "fill_color": "#112233",
            }
        ],
    )
    ed._apply_import(data)
    assert "phantom_type" in ed._osd_items
    out = ed._gather_export_dict()
    tnames = {x["type_name"] for x in out["osd_types"]}
    assert "phantom_type" in tnames


def test_import_dialog_orphan_round_trip(qapp) -> None:
    m = MenuModel()
    m.add_screen(MenuScreen(name="R", title="R"))
    col = OsdCollection()
    host = QWidget()
    ed = DescriptorEditorDialog(host, m, col, None, None)
    data = _minimal_descriptor(
        dialogs=[
            {
                "dialog_name": "NoSuchRuntime",
                "title": "T",
                "trigger_command": "my_trigger",
                "items": [{"item_type": "button", "src": "gui_active", "text": "OK"}],
            }
        ],
    )
    ed._apply_import(data)
    assert len(ed._dialog_rows) == 1
    assert ed._dialog_rows[0].orphan is True
    out = ed._gather_export_dict()
    assert len(out["dialogs"]) == 1
    assert out["dialogs"][0]["dialog_name"] == "NoSuchRuntime"
    assert out["dialogs"][0]["trigger_command"] == "my_trigger"
    assert len(out["dialogs"][0]["items"]) == 1
