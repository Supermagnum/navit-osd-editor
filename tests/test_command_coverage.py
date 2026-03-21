"""Command coverage: C scan vs descriptor dialogs vs navit_shipped.xml."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import navit_osd_editor.plugins
from navit_osd_editor.menu.command_coverage import (
    build_command_coverage_report,
    command_coverage_report_to_csv,
    format_command_coverage_report,
)
from navit_osd_editor.menu.source_scanner import CommandInventory, RegisteredCommand
from navit_osd_editor.plugins.descriptor_schema import DialogDescriptor


def _rc(name: str, line: int = 1) -> RegisteredCommand:
    return RegisteredCommand(
        name=name,
        source_file=Path("plugin.c"),
        line_number=line,
        raw_context="",
        likely_dialog=True,
    )


def test_command_coverage_descriptor_and_xml_overlap() -> None:
    inv = CommandInventory(
        commands={
            "alpha": _rc("alpha", 1),
            "beta": _rc("beta", 2),
            "gamma": _rc("gamma", 3),
        },
        source_file_map={},
    )
    dialogs: list[DialogDescriptor] = [
        {
            "dialog_name": "da",
            "title": "Alpha dlg",
            "trigger_command": "alpha",
        },
        {
            "dialog_name": "db",
            "title": "Beta dlg",
            "trigger_command": "beta",
        },
    ]
    report = build_command_coverage_report(inv, dialogs, ["alpha", "zoom_other"])
    assert len(report.rows) == 3
    by = {r.command_name: r for r in report.rows}
    assert by["alpha"].in_descriptor and by["alpha"].in_shipped_xml
    assert by["beta"].in_descriptor and not by["beta"].in_shipped_xml
    assert not by["gamma"].in_descriptor and not by["gamma"].in_shipped_xml
    assert "orphan_trigger" not in inv.commands
    assert report.xml_navit_commands_not_in_inventory == ["zoom_other"]
    lines = report.summary_lines()
    assert any("Undocumented (neither): 1" in ln for ln in lines)


def test_descriptor_trigger_missing_from_c_scan() -> None:
    inv = CommandInventory(commands={"only_c": _rc("only_c")}, source_file_map={})
    dialogs: list[DialogDescriptor] = [
        {"dialog_name": "d", "title": "T", "trigger_command": "only_c"},
        {"dialog_name": "ghost", "title": "G", "trigger_command": "not_in_c"},
    ]
    report = build_command_coverage_report(inv, dialogs, [])
    assert report.descriptor_triggers_not_in_inventory == ["not_in_c"]


def test_format_command_coverage_includes_sections() -> None:
    inv = CommandInventory(commands={"x": _rc("x")}, source_file_map={})
    report = build_command_coverage_report(inv, [], ["y"])
    text = format_command_coverage_report(report, max_xml_orphans=5)
    assert "Registered commands (C scan): 1" in text
    assert "navit.* in shipped XML not in C scan" in text
    assert "y" in text


def test_command_coverage_report_to_csv_columns() -> None:
    inv = CommandInventory(
        commands={"alpha": _rc("alpha", 10)},
        source_file_map={},
    )
    report = build_command_coverage_report(
        inv,
        [{"dialog_name": "d", "title": "T", "trigger_command": "alpha"}],
        ["alpha"],
    )
    csv_text = command_coverage_report_to_csv(report)
    rows = list(csv.reader(io.StringIO(csv_text)))
    assert rows[0] == [
        "command",
        "in_descriptor",
        "in_xml",
        "likely_dialog",
        "source_file",
        "line",
    ]
    assert rows[1][0] == "alpha"
    assert rows[1][1:4] == ["true", "true", "true"]
    assert rows[1][4].endswith("plugin.c")
    assert rows[1][5] == "10"


def test_driver_break_fork_inventory_vs_shipped_descriptor() -> None:
    """Mirrors Supermagnum fork: 10 C registrations, 7 dialog triggers, 2 in shipped XML."""
    pkg = Path(navit_osd_editor.plugins.__file__).resolve().parent
    data = json.loads((pkg / "driver_break_descriptor.json").read_text(encoding="utf-8"))
    dialogs = data["dialogs"]
    c_names = [
        "driver_break_configure",
        "driver_break_configure_fuel",
        "driver_break_configure_intervals",
        "driver_break_configure_overnight",
        "driver_break_end_break",
        "driver_break_log_fuel_stop",
        "driver_break_set_fuel_level",
        "driver_break_show_history",
        "driver_break_start_break",
        "driver_break_suggest_stop",
    ]
    inv = CommandInventory(
        commands={n: _rc(n, i + 1) for i, n in enumerate(c_names)},
        source_file_map={},
    )
    xml_cmds = ["driver_break_configure_intervals", "driver_break_configure_overnight"]
    report = build_command_coverage_report(inv, dialogs, xml_cmds)
    assert len(report.rows) == 10
    assert sum(1 for r in report.rows if r.in_descriptor) == 7
    assert sum(1 for r in report.rows if r.in_shipped_xml) == 2
    assert sum(1 for r in report.rows if r.in_descriptor and r.in_shipped_xml) == 2
    assert sum(1 for r in report.rows if not r.in_descriptor and not r.in_shipped_xml) == 3
    assert report.descriptor_triggers_not_in_inventory == []
