"""Plugin descriptor schema, loader, and merge helpers."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from navit_osd_editor.core.osd_types import builtin_registry, clear_plugin_types, type_meta
from navit_osd_editor.model.menu_model import MenuLink, MenuModel, MenuScreen
from navit_osd_editor.plugins.descriptor_loader import (
    DescriptorLoader,
    LoadResult,
    merge_menu_screens,
    merge_osd_types,
    plugin_types_from_load_result,
)
from navit_osd_editor.plugins.descriptor_schema import (
    SCHEMA_VERSION,
    DescriptorValidationError,
    validate_descriptor,
)

_PKG_PLUGINS = Path(__file__).resolve().parents[1] / "navit_osd_editor" / "plugins"
DRIVER_BREAK_JSON = _PKG_PLUGINS / "driver_break_descriptor.json"


@pytest.fixture(autouse=True)
def _clear_plugins() -> None:
    clear_plugin_types()
    yield
    clear_plugin_types()


def test_validate_descriptor_ok() -> None:
    d = validate_descriptor(
        {
            "schema_version": SCHEMA_VERSION,
            "plugin_id": "p1",
            "display_name": "P1",
            "osd_types": [
                {
                    "type_name": "t1",
                    "display_name": "T1",
                    "category": "cat",
                    "default_w": 10,
                    "default_h": 20,
                    "supported_attributes": ["type", "x"],
                    "supports_resize": True,
                    "fill_color": "#112233",
                }
            ],
            "menu_screens": [
                {
                    "screen_name": "S1",
                    "parent_path": [],
                    "title": "S1",
                    "items": [
                        {"item_type": "button", "src": "gui_active", "onclick": "x()"},
                        {"item_type": "link", "href": "#Other"},
                    ],
                }
            ],
        }
    )
    assert d["plugin_id"] == "p1"


def test_validate_missing_plugin_id() -> None:
    with pytest.raises(DescriptorValidationError, match="plugin_id"):
        validate_descriptor({"schema_version": SCHEMA_VERSION, "display_name": "x", "osd_types": [], "menu_screens": []})


def test_validate_bad_schema_version() -> None:
    with pytest.raises(DescriptorValidationError, match="schema_version"):
        validate_descriptor(
            {
                "schema_version": 99,
                "plugin_id": "x",
                "display_name": "X",
                "osd_types": [],
                "menu_screens": [],
            }
        )


def test_validate_osd_missing_type_name() -> None:
    with pytest.raises(DescriptorValidationError, match="type_name"):
        validate_descriptor(
            {
                "schema_version": SCHEMA_VERSION,
                "plugin_id": "x",
                "display_name": "X",
                "osd_types": [
                    {
                        "display_name": "T",
                        "category": "c",
                        "default_w": 1,
                        "default_h": 1,
                        "supported_attributes": [],
                        "supports_resize": True,
                        "fill_color": "#000000",
                    }
                ],
                "menu_screens": [],
            }
        )


def test_descriptor_loader_mixed_dir(tmp_path: Path) -> None:
    good = tmp_path / "good.json"
    good.write_text(
        json.dumps(
            {
                "schema_version": SCHEMA_VERSION,
                "plugin_id": "g",
                "display_name": "G",
                "osd_types": [
                    {
                        "type_name": "plugin_only_type",
                        "display_name": "Plugin only",
                        "category": "test",
                        "default_w": 64,
                        "default_h": 64,
                        "supported_attributes": ["type"],
                        "supports_resize": True,
                        "fill_color": "#aabbcc",
                    }
                ],
                "menu_screens": [],
            }
        ),
        encoding="utf-8",
    )
    bad = tmp_path / "bad.json"
    bad.write_text("{ not json", encoding="utf-8")
    lr = DescriptorLoader([tmp_path]).load_all()
    assert len(lr.descriptors) == 1
    assert len(lr.errors) == 1
    assert lr.errors[0][0] == bad


def test_descriptor_loader_nested_json(tmp_path: Path) -> None:
    sub = tmp_path / "plugin" / "meta"
    sub.mkdir(parents=True)
    p = sub / "nested.json"
    p.write_text(
        json.dumps(
            {
                "schema_version": SCHEMA_VERSION,
                "plugin_id": "nested",
                "display_name": "Nested",
                "osd_types": [
                    {
                        "type_name": "nested_only_type",
                        "display_name": "Nested only",
                        "category": "test",
                        "default_w": 8,
                        "default_h": 8,
                        "supported_attributes": ["type"],
                        "supports_resize": False,
                        "fill_color": "#010203",
                    }
                ],
                "menu_screens": [],
            }
        ),
        encoding="utf-8",
    )
    lr = DescriptorLoader([tmp_path]).load_all()
    assert len(lr.descriptors) == 1
    assert lr.descriptors[0]["plugin_id"] == "nested"
    assert not lr.errors


def test_descriptor_loader_skips_build_subdirectory(tmp_path: Path) -> None:
    good = tmp_path / "top.json"
    good.write_text(
        json.dumps(
            {
                "schema_version": SCHEMA_VERSION,
                "plugin_id": "top",
                "display_name": "Top",
                "osd_types": [],
                "menu_screens": [],
            }
        ),
        encoding="utf-8",
    )
    junk = tmp_path / "build" / "noise.json"
    junk.parent.mkdir(parents=True)
    junk.write_text("{ not json", encoding="utf-8")
    lr = DescriptorLoader([tmp_path]).load_all()
    assert len(lr.descriptors) == 1
    assert lr.descriptors[0]["plugin_id"] == "top"
    assert len(lr.errors) == 0


def test_merge_osd_types_skips_builtin_name(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING)
    base = builtin_registry()
    lr = LoadResult(
        descriptors=[
            validate_descriptor(
                {
                    "schema_version": SCHEMA_VERSION,
                    "plugin_id": "p",
                    "display_name": "P",
                    "osd_types": [
                        {
                            "type_name": "button",
                            "display_name": "Dup",
                            "category": "x",
                            "default_w": 9,
                            "default_h": 9,
                            "supported_attributes": [],
                            "supports_resize": True,
                            "fill_color": "#010203",
                        },
                        {
                            "type_name": "plugin_unique_x",
                            "display_name": "U",
                            "category": "x",
                            "default_w": 11,
                            "default_h": 12,
                            "supported_attributes": [],
                            "supports_resize": True,
                            "fill_color": "#040506",
                        },
                    ],
                    "menu_screens": [],
                }
            )
        ],
        errors=[],
    )
    merged = merge_osd_types(base, lr)
    assert "plugin_unique_x" in merged
    assert merged["plugin_unique_x"].default_w == 11
    assert "conflicts with built-in" in caplog.text


def test_merge_menu_screens_existing_path() -> None:
    m = MenuModel()
    st = MenuScreen(name="Settings", title="Settings", items=[])
    pl = MenuScreen(name="Plugins", title="Plugins", items=[])
    db = MenuScreen(name="Driver Break", title="Driver Break", items=[])
    m.add_screen(st)
    m.add_screen(pl)
    m.add_screen(db)
    st.items.append(MenuLink(target="Plugins", label="p"))
    pl.items.append(MenuLink(target="Driver Break", label="d"))
    lr = LoadResult(
        descriptors=[
            validate_descriptor(
                {
                    "schema_version": SCHEMA_VERSION,
                    "plugin_id": "t",
                    "display_name": "T",
                    "osd_types": [],
                    "menu_screens": [
                        {
                            "screen_name": "Profiles",
                            "parent_path": ["Settings", "Plugins", "Driver Break"],
                            "title": "Profiles",
                            "items": [
                                {"item_type": "button", "src": "gui_active", "onclick": "noop()", "text": "x"}
                            ],
                        }
                    ],
                }
            )
        ],
        errors=[],
    )
    out = merge_menu_screens(m, lr)
    assert "Profiles" in out.screens
    db2 = out.screens["Driver Break"]
    assert any(isinstance(x, MenuLink) and x.target == "Profiles" for x in db2.items)


def test_merge_menu_screens_placeholders() -> None:
    m = MenuModel()
    m.add_screen(MenuScreen(name="Settings", title="Settings", items=[]))
    lr = LoadResult(
        descriptors=[
            validate_descriptor(
                {
                    "schema_version": SCHEMA_VERSION,
                    "plugin_id": "t",
                    "display_name": "T",
                    "osd_types": [],
                    "menu_screens": [
                        {
                            "screen_name": "Deep",
                            "parent_path": ["Settings", "Plugins", "Driver Break"],
                            "title": "Deep",
                            "items": [{"item_type": "button", "src": "x", "onclick": "y()"}],
                        }
                    ],
                }
            )
        ],
        errors=[],
    )
    out = merge_menu_screens(m, lr)
    assert "Plugins" in out.screens
    assert "Driver Break" in out.screens
    assert "Deep" in out.screens


def test_merge_menu_screens_duplicate_warns(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING)
    m = MenuModel()
    m.add_screen(MenuScreen(name="Dup", title="Dup", items=[]))
    lr = LoadResult(
        descriptors=[
            validate_descriptor(
                {
                    "schema_version": SCHEMA_VERSION,
                    "plugin_id": "t",
                    "display_name": "T",
                    "osd_types": [],
                    "menu_screens": [
                        {
                            "screen_name": "Dup",
                            "parent_path": [],
                            "title": "Again",
                            "items": [],
                        }
                    ],
                }
            )
        ],
        errors=[],
    )
    out = merge_menu_screens(m, lr)
    assert "already exists" in caplog.text
    assert out.screens["Dup"].title == "Dup"


def test_driver_break_descriptor_file() -> None:
    raw = json.loads(DRIVER_BREAK_JSON.read_text(encoding="utf-8"))
    d = validate_descriptor(raw)
    assert d["schema_version"] == 2
    dlg = d.get("dialogs") or []
    assert len(dlg) == 7
    iv = next(x for x in dlg if x["trigger_command"] == "driver_break_configure_intervals")
    assert iv["title"] == "Configure Intervals"
    assert len(iv.get("items") or []) >= 2
    names = {ot["type_name"] for ot in d["osd_types"]}
    assert names == {
        "driver_break_status",
        "ev_battery_soc",
        "ev_power_kw",
        "ev_battery_temp",
        "ev_regen_indicator",
    }
    hiking_breaks = next(
        ms
        for ms in d["menu_screens"]
        if ms["screen_name"] == "Hiking breaks"
    )
    assert hiking_breaks["parent_path"] == [
        "Settings",
        "Plugins",
        "Driver Break",
        "Profiles",
        "Hiking",
    ]


def test_validate_dialog_missing_trigger_command() -> None:
    with pytest.raises(DescriptorValidationError, match="trigger_command"):
        validate_descriptor(
            {
                "schema_version": SCHEMA_VERSION,
                "plugin_id": "x",
                "display_name": "X",
                "osd_types": [],
                "menu_screens": [],
                "dialogs": [{"dialog_name": "a", "title": "A", "items": []}],
            }
        )


def test_validate_descriptor_schema_version_1_no_dialogs() -> None:
    d = validate_descriptor(
        {
            "schema_version": 1,
            "plugin_id": "legacy",
            "display_name": "Legacy",
            "osd_types": [],
            "menu_screens": [],
        }
    )
    assert d["schema_version"] == 1
    assert d.get("dialogs") == []


def test_load_result_dialogs_property() -> None:
    d1 = validate_descriptor(
        {
            "schema_version": SCHEMA_VERSION,
            "plugin_id": "a",
            "display_name": "A",
            "osd_types": [],
            "menu_screens": [],
            "dialogs": [
                {
                    "dialog_name": "d1",
                    "title": "D1",
                    "trigger_command": "c1",
                    "items": [
                        {"item_type": "button", "src": "gui_active", "onclick": "x()", "text": "a"},
                        {"item_type": "button", "src": "gui_back", "onclick": "y()", "text": "b"},
                    ],
                }
            ],
        }
    )
    d2 = validate_descriptor(
        {
            "schema_version": SCHEMA_VERSION,
            "plugin_id": "b",
            "display_name": "B",
            "osd_types": [],
            "menu_screens": [],
            "dialogs": [
                {
                    "dialog_name": "d2",
                    "title": "D2",
                    "trigger_command": "c2",
                    "items": [
                        {"item_type": "button", "src": "gui_active", "onclick": "x()", "text": "a"},
                        {"item_type": "button", "src": "gui_back", "onclick": "y()", "text": "b"},
                    ],
                }
            ],
        }
    )
    lr = LoadResult(descriptors=[d1, d2], errors=[])
    assert len(lr.dialogs) == 2
    assert {x["dialog_name"] for x in lr.dialogs} == {"d1", "d2"}


def test_plugin_types_install() -> None:
    lr = DescriptorLoader([_PKG_PLUGINS]).load_all()
    part = plugin_types_from_load_result(lr, frozenset(builtin_registry().keys()))
    assert "driver_break_status" in part
    from navit_osd_editor.core.osd_types import install_plugin_types

    install_plugin_types(part)
    assert type_meta("driver_break_status").category == "driver_break"
