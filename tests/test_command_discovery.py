"""Tests for plugin command scanning and onclick validation."""

from __future__ import annotations

from pathlib import Path

from navit_osd_editor.menu.source_scanner import (
    CommandInventory,
    MenuDiff,
    OnclickWarning,
    RegisteredCommand,
    navit_path_looks_like_cmake_build_output,
    scan_navit_shipped_xml,
    scan_registered_commands,
    validate_onclick_commands,
)
from navit_osd_editor.model.menu_model import (
    RUNTIME_DIALOGS_GROUP,
    MenuButton,
    MenuModel,
    MenuScreen,
)
from navit_osd_editor.plugins.descriptor_loader import merge_runtime_dialogs
from navit_osd_editor.plugins.descriptor_schema import SCHEMA_VERSION, validate_descriptor


def test_scan_registered_commands_finds_table_entry(tmp_path: Path) -> None:
    c = tmp_path / "p.c"
    c.write_text(
        'static struct command_table t[] = {\n'
        '    {"my_plugin_cmd", command_cast(handler_fn) },\n'
        "};\n",
        encoding="utf-8",
    )
    inv = scan_registered_commands(tmp_path)
    assert "my_plugin_cmd" in inv.commands
    rc = inv.commands["my_plugin_cmd"]
    assert rc.source_file.resolve() == c.resolve()
    assert rc.line_number == 2
    assert "my_plugin_cmd" in rc.raw_context


def test_likely_dialog_heuristic_true_within_50_lines(tmp_path: Path) -> None:
    lines = ["// pad\n"] * 40
    lines.append('    {"near_cmd", command_cast(x) },')
    lines.extend(["// more\n"] * 5)
    lines.append("    menu = gui_internal_menu(gui_priv, \"X\");")
    c = tmp_path / "a.c"
    c.write_text("\n".join(lines), encoding="utf-8")
    inv = scan_registered_commands(tmp_path)
    assert inv.commands["near_cmd"].likely_dialog is True


def test_likely_dialog_heuristic_false_beyond_50_lines(tmp_path: Path) -> None:
    lines = ['    {"far_cmd", command_cast(x) },']
    lines.extend(["// pad"] * 60)
    lines.append("    menu = gui_internal_menu(gui_priv, \"X\");")
    c = tmp_path / "b.c"
    c.write_text("\n".join(lines), encoding="utf-8")
    inv = scan_registered_commands(tmp_path)
    assert inv.commands["far_cmd"].likely_dialog is False


def test_scan_navit_shipped_xml_extracts_navit_commands(tmp_path: Path) -> None:
    x = tmp_path / "n.xml"
    x.write_text(
        "<?xml version='1.0' encoding='UTF-8'?>\n"
        "<config>\n"
        "<gui>\n"
        "<img onclick=\"navit.cmd_one()\"/>\n"
        "<img onclick=\"navit.cmd_two(1, 2)\"/>\n"
        "<img onclick=\"gui.back()\"/>\n"
        "</gui>\n"
        "</config>\n",
        encoding="utf-8",
    )
    names = scan_navit_shipped_xml(x)
    assert names == ["cmd_one", "cmd_two"]


def test_scan_navit_shipped_xml_finds_navit_in_gui_cdata(tmp_path: Path) -> None:
    x = tmp_path / "shipped.xml"
    x.write_text(
        "<?xml version='1.0' encoding='UTF-8'?>\n"
        "<config>\n"
        "<gui type='internal'><![CDATA[\n"
        "<html><img onclick=\"navit.from_cdata()\"/></html>\n"
        "]]></gui>\n"
        "</config>\n",
        encoding="utf-8",
    )
    assert scan_navit_shipped_xml(x) == ["from_cdata"]


def test_validate_onclick_commands_unknown_and_known() -> None:
    m = MenuModel()
    s = MenuScreen(name="Main", title="Main", screen_type="static")
    s.items.append(
        MenuButton(src="gui_active", onclick="navit.known_cmd()", label="a"),
    )
    s.items.append(
        MenuButton(src="gui_back", onclick="navit.unknown_cmd()", label="b"),
    )
    m.add_screen(s)
    m.root_screen_name = "Main"
    inv = CommandInventory(
        commands={
            "known_cmd": RegisteredCommand(
                name="known_cmd",
                source_file=Path("/x.c"),
                line_number=1,
                raw_context="x",
                likely_dialog=False,
            )
        },
        source_file_map={"known_cmd": Path("/x.c")},
    )
    warns = validate_onclick_commands(m, inv)
    types = {w.warning_type for w in warns}
    assert "unknown_command" in types
    assert "known_command" in types


def test_merge_runtime_dialogs_links_from_parent_button() -> None:
    m = MenuModel()
    root = MenuScreen(name="Rules", title="Rules", screen_type="static")
    root.items.append(
        MenuButton(
            src="gui_settings",
            onclick="navit.driver_break_configure_intervals()",
            label="Intervals",
        )
    )
    m.add_screen(root)
    m.root_screen_name = "Rules"
    desc = validate_descriptor(
        {
            "schema_version": SCHEMA_VERSION,
            "plugin_id": "t",
            "display_name": "T",
            "osd_types": [],
            "menu_screens": [],
            "dialogs": [
                {
                    "dialog_name": "driver_break_configure_intervals",
                    "title": "Configure Intervals",
                    "trigger_command": "driver_break_configure_intervals",
                    "items": [
                        {"item_type": "button", "src": "gui_active", "onclick": "noop()", "text": "a"},
                        {"item_type": "button", "src": "gui_back", "onclick": "noop()", "text": "b"},
                    ],
                }
            ],
        }
    )
    from navit_osd_editor.plugins.descriptor_loader import LoadResult

    out = merge_runtime_dialogs(m, LoadResult(descriptors=[desc], errors=[]))
    dlg = out.screens.get("driver_break_configure_intervals")
    assert dlg is not None
    assert dlg.screen_type == "runtime_dialog"
    assert any("driver_break_configure_intervals" in (getattr(x, "target", "") or "") for x in root.items) or any(
        getattr(x, "target", None) == "driver_break_configure_intervals" for x in out.screens["Rules"].items
    )


def test_merge_runtime_dialogs_fallback_runtime_group() -> None:
    m = MenuModel()
    root = MenuScreen(name="Main", title="Main", screen_type="static")
    m.add_screen(root)
    m.root_screen_name = "Main"
    desc = validate_descriptor(
        {
            "schema_version": SCHEMA_VERSION,
            "plugin_id": "t",
            "display_name": "T",
            "osd_types": [],
            "menu_screens": [],
            "dialogs": [
                {
                    "dialog_name": "orphan_dlg",
                    "title": "Orphan",
                    "trigger_command": "no_such_onclick_in_model",
                    "items": [
                        {"item_type": "button", "src": "gui_active", "onclick": "noop()", "text": "a"},
                        {"item_type": "button", "src": "gui_back", "onclick": "noop()", "text": "b"},
                    ],
                }
            ],
        }
    )
    from navit_osd_editor.plugins.descriptor_loader import LoadResult

    out = merge_runtime_dialogs(m, LoadResult(descriptors=[desc], errors=[]))
    assert RUNTIME_DIALOGS_GROUP in out.screens
    assert "orphan_dlg" in out.screens
    assert out.screens["orphan_dlg"].screen_type == "runtime_dialog"


def test_menu_diff_summary_onclick_unknown_count() -> None:
    d = MenuDiff(
        onclick_warnings=[
            OnclickWarning("s", "src", "navit.x()", "unknown_command"),
            OnclickWarning("s", "src", "navit.y()", "unknown_command"),
        ]
    )
    assert "2 unknown" in d.summary()


def test_navit_path_looks_like_build_marker_file(tmp_path: Path) -> None:
    (tmp_path / "THIS_IS_THE_NAVIT_WORKING_DIR").write_bytes(b"\n")
    assert navit_path_looks_like_cmake_build_output(tmp_path) is True


def test_navit_path_looks_like_build_cmake_install(tmp_path: Path) -> None:
    (tmp_path / "CMakeFiles").mkdir()
    (tmp_path / "cmake_install.cmake").write_text("", encoding="utf-8")
    assert navit_path_looks_like_cmake_build_output(tmp_path) is True


def test_navit_path_not_build_plain_sources(tmp_path: Path) -> None:
    (tmp_path / "foo.c").write_text("int x;", encoding="utf-8")
    assert navit_path_looks_like_cmake_build_output(tmp_path) is False


def test_html_writer_skips_runtime_dialog_screens() -> None:
    from navit_osd_editor.menu.html_menu_writer import MenuHtmlWriter

    m = MenuModel()
    a = MenuScreen(name="A", title="A", screen_type="static")
    m.add_screen(a)
    m.root_screen_name = "A"
    d = MenuScreen(name="RT", title="RT", screen_type="runtime_dialog")
    d.items.append(MenuButton(src="gui_active", onclick="noop()", label="x"))
    m.add_screen(d)
    html = MenuHtmlWriter().serialize(m)
    assert "name='A'" in html
    assert "name='RT'" not in html
