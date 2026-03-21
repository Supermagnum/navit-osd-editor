"""
Compare plugin-registered commands (C scan) with descriptor ``dialogs`` and shipped XML.
"""

from __future__ import annotations

import csv
import logging
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from io import StringIO
from pathlib import Path

from navit_osd_editor.menu.source_scanner import CommandInventory, RegisteredCommand
from navit_osd_editor.plugins.descriptor_schema import DialogDescriptor

logger = logging.getLogger(__name__)


@dataclass
class CommandCoverageRow:
    """One command from :class:`CommandInventory` and how it is documented."""

    command_name: str
    in_descriptor: bool
    in_shipped_xml: bool
    dialog_name: str | None
    dialog_title: str | None
    likely_dialog: bool
    line_number: int
    source_file: Path


@dataclass
class CommandCoverageReport:
    """Result of :func:`build_command_coverage_report`."""

    rows: list[CommandCoverageRow]
    descriptor_triggers_not_in_inventory: list[str] = field(default_factory=list)
    xml_navit_commands_not_in_inventory: list[str] = field(default_factory=list)

    def summary_lines(self) -> list[str]:
        n = len(self.rows)
        desc = sum(1 for r in self.rows if r.in_descriptor)
        xml = sum(1 for r in self.rows if r.in_shipped_xml)
        both = sum(1 for r in self.rows if r.in_descriptor and r.in_shipped_xml)
        desc_only = sum(1 for r in self.rows if r.in_descriptor and not r.in_shipped_xml)
        xml_only = sum(1 for r in self.rows if r.in_shipped_xml and not r.in_descriptor)
        neither = sum(1 for r in self.rows if not r.in_descriptor and not r.in_shipped_xml)
        lines = [
            f"Registered commands (C scan): {n}",
            f"With descriptor dialog (trigger_command): {desc}",
            f"Referenced in navit_shipped.xml (navit.<name>(…)): {xml}",
            f"Both descriptor and shipped XML: {both}",
            f"Descriptor only (no shipped onclick): {desc_only}",
            f"Shipped XML only (no dialog entry): {xml_only}",
            f"Undocumented (neither): {neither}",
        ]
        if self.descriptor_triggers_not_in_inventory:
            lines.append(
                f"Descriptor triggers not in C scan: {len(self.descriptor_triggers_not_in_inventory)}"
            )
        if self.xml_navit_commands_not_in_inventory:
            lines.append(
                f"navit.* in XML not in C scan: {len(self.xml_navit_commands_not_in_inventory)}"
            )
        return lines


def _trigger_index(dialogs: Sequence[DialogDescriptor]) -> dict[str, tuple[str, str]]:
    """Map ``trigger_command`` to ``(dialog_name, title)``."""
    out: dict[str, tuple[str, str]] = {}
    for d in dialogs:
        raw = d.get("trigger_command")
        if not raw or not str(raw).strip():
            continue
        t = str(raw).strip()
        dname = str(d.get("dialog_name") or t).strip()
        title = str(d.get("title") or "").strip()
        if t in out and out[t] != (dname, title):
            logger.warning("duplicate trigger_command %r in descriptors", t)
        out[t] = (dname, title)
    return out


def build_command_coverage_report(
    inventory: CommandInventory,
    dialogs: Sequence[DialogDescriptor],
    shipped_xml_commands: Iterable[str] | None = None,
) -> CommandCoverageReport:
    """
    Classify each registered command against loaded ``dialogs`` and optional XML names.

    ``shipped_xml_commands`` should be the sorted list from
    :func:`navit_osd_editor.menu.source_scanner.scan_navit_shipped_xml`.
    """
    triggers = _trigger_index(dialogs)
    xml_set = frozenset(shipped_xml_commands or ())
    inv_names = frozenset(inventory.commands.keys())

    rows: list[CommandCoverageRow] = []
    for name in sorted(inventory.commands.keys()):
        rc: RegisteredCommand = inventory.commands[name]
        in_d = name in triggers
        in_x = name in xml_set
        d_meta = triggers.get(name)
        rows.append(
            CommandCoverageRow(
                command_name=name,
                in_descriptor=in_d,
                in_shipped_xml=in_x,
                dialog_name=d_meta[0] if d_meta else None,
                dialog_title=d_meta[1] if d_meta else None,
                likely_dialog=rc.likely_dialog,
                line_number=rc.line_number,
                source_file=rc.source_file,
            )
        )

    missing_triggers = sorted(t for t in triggers if t not in inv_names)
    xml_orphans = sorted(x for x in xml_set if x not in inv_names)

    return CommandCoverageReport(
        rows=rows,
        descriptor_triggers_not_in_inventory=missing_triggers,
        xml_navit_commands_not_in_inventory=xml_orphans,
    )


def command_coverage_report_to_csv(report: CommandCoverageReport) -> str:
    """Serialize per-command rows to CSV (UTF-8 text, ``\\n`` line endings)."""
    buf = StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["command", "in_descriptor", "in_xml", "likely_dialog", "source_file", "line"])
    for r in report.rows:
        w.writerow(
            [
                r.command_name,
                "true" if r.in_descriptor else "false",
                "true" if r.in_shipped_xml else "false",
                "true" if r.likely_dialog else "false",
                str(r.source_file),
                r.line_number,
            ]
        )
    return buf.getvalue()


def format_command_coverage_report(
    report: CommandCoverageReport,
    *,
    max_xml_orphans: int = 40,
) -> str:
    """Plain-text report for display or copy."""
    lines: list[str] = [
        "Command coverage: C registration vs descriptor dialogs vs navit_shipped.xml",
        "=" * 72,
        "",
        "Summary",
        "-" * 40,
    ]
    lines.extend(report.summary_lines())
    lines.extend(["", "Per-command", "-" * 40])
    hdr = f"{'command':<40} {'dlg':^3} {'xml':^3} {'L?':^3}  line  source"
    lines.append(hdr)
    lines.append("-" * len(hdr))
    for r in report.rows:
        d = "yes" if r.in_descriptor else "no"
        x = "yes" if r.in_shipped_xml else "no"
        ld = "yes" if r.likely_dialog else "no"
        try:
            rel = r.source_file.name
        except (AttributeError, ValueError):
            rel = str(r.source_file)
        lines.append(
            f"{r.command_name:<40} {d:^3} {x:^3} {ld:^3}  {r.line_number:<5} {rel}"
        )
        if r.in_descriptor and (r.dialog_title or r.dialog_name):
            extra = r.dialog_title or r.dialog_name or ""
            lines.append(f"    dialog: {extra}")

    if report.descriptor_triggers_not_in_inventory:
        lines.extend(
            [
                "",
                "Descriptor trigger_command not found in C scan",
                "-" * 40,
            ]
        )
        lines.extend(f"  {t}" for t in report.descriptor_triggers_not_in_inventory)

    if report.xml_navit_commands_not_in_inventory:
        lines.extend(
            [
                "",
                "navit.* in shipped XML not in C scan (core Navit or missing scan path)",
                "-" * 40,
            ]
        )
        shown = report.xml_navit_commands_not_in_inventory[:max_xml_orphans]
        lines.extend(f"  {x}" for x in shown)
        rest = len(report.xml_navit_commands_not_in_inventory) - len(shown)
        if rest > 0:
            lines.append(f"  … and {rest} more")

    return "\n".join(lines)
