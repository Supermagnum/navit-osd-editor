"""
Scan Navit C sources for embedded internal-GUI menu HTML fragments.

``mode="heuristic"`` uses line triggers (approximate). ``mode="cdata"`` extracts
string literals that form ``<html>`` … ``</html>`` blocks (as in ``gui_internal.c``).
"""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from lxml import etree

from navit_osd_editor.menu.html_menu_parser import MenuHtmlParser
from navit_osd_editor.model.menu_model import MenuButton, MenuModel, onclick_navit_command_name

logger = logging.getLogger(__name__)

_TRIGGER = re.compile(r"<a\s+name\s*=|<a\s+href\s*=|<img\s+src\s*=", re.IGNORECASE)

_StringLit = re.compile(r'"(?:\\.|[^"\\])*"')


def _join_c_line_continuations(text: str) -> str:
    """Remove backslash-newline line splices (C source)."""
    return re.sub(r"\\\r?\n", "", text)


def _unescape_c_string(inner: str) -> str:
    """Decode escapes inside a C string literal body (no surrounding quotes)."""
    out: list[str] = []
    i = 0
    n = len(inner)
    while i < n:
        c = inner[i]
        if c != "\\" or i + 1 >= n:
            out.append(c)
            i += 1
            continue
        nxt = inner[i + 1]
        if nxt == "n":
            out.append("\n")
            i += 2
        elif nxt == "t":
            out.append("\t")
            i += 2
        elif nxt == "r":
            out.append("\r")
            i += 2
        elif nxt in "\"\\":
            out.append(nxt)
            i += 2
        elif nxt == "0" and i + 2 < n and inner[i + 2] in "01234567":
            j = i + 2
            while j < n and j < i + 4 and inner[j] in "01234567":
                j += 1
            out.append(chr(int(inner[i + 2 : j], 8) & 0xFF))
            i = j
        elif nxt == "x" and i + 2 < n:
            j = i + 2
            while j < n and inner[j] in "0123456789abcdefABCDEF":
                j += 1
            if j > i + 2:
                out.append(chr(int(inner[i + 2 : j], 16)))
                i = j
            else:
                out.append(nxt)
                i += 2
        else:
            out.append(nxt)
            i += 2
    return "".join(out)


def _read_string_literals_line(line: str) -> list[str]:
    """Extract decoded string literal bodies from one logical line."""
    decoded: list[str] = []
    for m in _StringLit.finditer(line):
        raw = m.group(0)
        inner = raw[1:-1]
        decoded.append(_unescape_c_string(inner))
    return decoded


def _group_adjacent_literal_chunks(lines: list[str]) -> list[str]:
    """
    Concatenate C string literals that are only separated by whitespace on a line.

    Adjacent ``"a" "b"`` on one line becomes one chunk ``ab``. Each line is handled
    separately so literals separated by ``;`` etc. stay apart.
    """
    chunks: list[str] = []
    for line in lines:
        parts = _read_string_literals_line(line)
        if not parts:
            continue
        buf = [parts[0]]
        for p in parts[1:]:
            buf.append(p)
        chunks.append("".join(buf))
    return chunks


def _extract_html_documents_from_chunks(chunks: list[str]) -> list[str]:
    """Split concatenated string content into ``<html>`` … ``</html>`` documents."""
    blob = "".join(chunks)
    out: list[str] = []
    lower = blob.lower()
    start = 0
    while True:
        i = lower.find("<html", start)
        if i < 0:
            break
        j = lower.find("</html>", i)
        if j < 0:
            break
        j_end = j + len("</html>")
        out.append(blob[i:j_end])
        start = j_end
    return out


def _scan_file_cdata(path: Path) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        logger.debug("skip %s: %s", path, e)
        return []
    text = _join_c_line_continuations(text)
    lines = text.splitlines()
    chunks = _group_adjacent_literal_chunks(lines)
    return _extract_html_documents_from_chunks(chunks)


def _scan_dir_heuristic(root: Path, *, plugin_style: bool) -> MenuModel:
    """
    ``plugin_style=False``: one merged document (legacy main-tree behaviour).
    ``plugin_style=True``: one parse per matching ``*.c`` with :attr:`MenuScreen.source_file` set.
    """
    paths = sorted(root.rglob("*.c"))
    paths = [p for p in paths if p.name.lower().startswith("gui_internal") or "plugin" in p.name.lower()]

    if not plugin_style:
        chunks: list[str] = []
        for path in paths:
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError as e:
                logger.debug("skip %s: %s", path, e)
                continue
            buf: list[str] = []
            for line in text.splitlines():
                if _TRIGGER.search(line):
                    buf.append(line)
            if buf:
                chunks.append("\n".join(buf))
        if not chunks:
            return MenuModel()
        blob = "\n".join(chunks)
        if "<html" not in blob.lower():
            blob = "<html>" + blob + "</html>"
        try:
            return MenuHtmlParser().parse(blob)
        except Exception as e:
            logger.warning("parse of scanned fragments failed: %s", e)
            return MenuModel()

    merged = MenuModel()
    for path in paths:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            logger.debug("skip %s: %s", path, e)
            continue
        file_buf: list[str] = []
        for line in text.splitlines():
            if _TRIGGER.search(line):
                file_buf.append(line)
        if not file_buf:
            continue
        blob = "\n".join(file_buf)
        if "<html" not in blob.lower():
            blob = "<html>" + blob + "</html>"
        try:
            m = MenuHtmlParser().parse(blob)
        except Exception as e:
            logger.debug("heuristic parse failed for %s: %s", path, e)
            continue
        for sc in m.screens.values():
            sc.source_file = path.resolve()
        _merge_menu_models(merged, m)
    return merged


def _scan_dir_cdata(root: Path) -> MenuModel:
    merged = MenuModel()
    for path in sorted(root.rglob("*.c")):
        name = path.name.lower()
        if not (name.startswith("gui_internal") or "plugin" in name):
            continue
        docs = _scan_file_cdata(path)
        for doc in docs:
            try:
                part = MenuHtmlParser().parse(doc)
            except Exception as e:
                logger.debug("parse failed for %s: %s", path, e)
                continue
            for sc in part.screens.values():
                sc.source_file = path.resolve()
            _merge_menu_models(merged, part)
    return merged


def _merge_menu_models(target: MenuModel, addition: MenuModel) -> None:
    """Add screens from ``addition``; skip duplicate names with a warning."""
    for name, sc in addition.screens.items():
        if name in target.screens:
            logger.warning("menu screen %r already present; skipping merge from second source", name)
            continue
        target.add_screen(sc)


def scan_source_tree(
    navit_source_path: Path | str,
    *,
    mode: Literal["heuristic", "cdata"] = "heuristic",
    plugin_dirs: Sequence[Path | str] | None = None,
) -> MenuModel:
    """
    Scan Navit (or plugin) C tree(s) for embedded menu HTML.

    ``plugin_dirs``: each directory is scanned separately (same rules as the main
    tree) and merged; screens originating from plugin scans keep
    :attr:`MenuScreen.source_file` set to the ``*.c`` path when known.
    """
    root = Path(navit_source_path).expanduser()
    out = MenuModel()

    if root.is_dir():
        if mode == "heuristic":
            part = _scan_dir_heuristic(root, plugin_style=False)
            _merge_menu_models(out, part)
        else:
            part = _scan_dir_cdata(root)
            _merge_menu_models(out, part)
    else:
        logger.warning("source scan path is not a directory: %s", root)

    if plugin_dirs:
        for pd in plugin_dirs:
            p = Path(pd).expanduser()
            if not p.is_dir():
                logger.warning("plugin source dir is not a directory: %s", p)
                continue
            if mode == "heuristic":
                part = _scan_dir_heuristic(p, plugin_style=True)
                _merge_menu_models(out, part)
            else:
                part = _scan_dir_cdata(p)
                _merge_menu_models(out, part)

    if not out.screens:
        logger.warning("no menu-like content found under %s (mode=%s)", root, mode)
    return out


@dataclass
class RegisteredCommand:
    name: str
    source_file: Path
    line_number: int
    raw_context: str
    likely_dialog: bool


@dataclass
class CommandInventory:
    commands: dict[str, RegisteredCommand]
    source_file_map: dict[str, Path]


@dataclass
class OnclickWarning:
    screen_name: str
    item_src: str
    onclick_value: str
    warning_type: Literal["unknown_command", "likely_dialog", "known_command"]
    command_name: str = ""
    raw_context: str = ""


_RE_CMD_TABLE_ENTRY = re.compile(
    r'\{\s*"([a-zA-Z][a-zA-Z0-9_]*)"\s*,\s*command_cast',
)
_RE_PLUGIN_REGISTER_NAVIT = re.compile(
    r"plugin_register_navit_object_func\s*\(\s*[^,)]+\s*,\s*\"([a-zA-Z][a-zA-Z0-9_]*)\"",
)
_RE_NAVIT_ADD_FUNC = re.compile(
    r"navit_add_func\s*\(\s*[^,)]+\s*,\s*\"([a-zA-Z][a-zA-Z0-9_]*)\"",
)
_XML_NAVIT_ONCLICK_CMD = re.compile(
    r"navit\.([a-zA-Z_][a-zA-Z0-9_]*)\s*\(",
    re.IGNORECASE,
)


def _raw_context_lines(lines: list[str], idx: int) -> str:
    lo = max(0, idx - 1)
    hi = min(len(lines), idx + 2)
    return "\n".join(lines[lo:hi])


def _likely_dialog_heuristic(lines: list[str], idx: int) -> bool:
    lo = max(0, idx - 50)
    hi = min(len(lines), idx + 50)
    return "gui_internal_menu" in "\n".join(lines[lo:hi])


def _extract_commands_from_c_text(path: Path, text: str) -> list[tuple[str, int, str, bool]]:
    """Return list of (name, line_number_1based, raw_context, likely_dialog)."""
    lines = text.splitlines()
    found: list[tuple[str, int, str, bool]] = []
    seen_at_line: set[tuple[int, str]] = set()
    for i, line in enumerate(lines):
        for rx in (_RE_CMD_TABLE_ENTRY, _RE_PLUGIN_REGISTER_NAVIT, _RE_NAVIT_ADD_FUNC):
            for m in rx.finditer(line):
                name = m.group(1)
                key = (i, name)
                if key in seen_at_line:
                    continue
                seen_at_line.add(key)
                ctx = _raw_context_lines(lines, i)
                likely = _likely_dialog_heuristic(lines, i)
                found.append((name, i + 1, ctx, likely))
    return found


def navit_path_looks_like_cmake_build_output(path: Path) -> bool:
    """
    Heuristic: directory is Navit's CMake build/runtime tree, not source.

    ``build/navit`` (or install trees) contain ``navit.xml`` and binaries but usually
    no plugin ``.c`` files, so :func:`scan_registered_commands` returns nothing.
    """
    p = Path(path).expanduser().resolve()
    if not p.is_dir():
        return False
    if (p / "THIS_IS_THE_NAVIT_WORKING_DIR").exists():
        return True
    if (p / "CMakeFiles").is_dir() and (p / "cmake_install.cmake").is_file():
        return True
    if (p / "libnavit_core.so").exists():
        return True
    for pat in ("libnavit_core.so.*", "libnavit_core.dylib"):
        if any(p.glob(pat)):
            return True
    return False


def scan_registered_commands(source_path: Path) -> CommandInventory:
    """Scan ``*.c`` under ``source_path`` for Navit plugin command registrations."""
    root = Path(source_path).expanduser()
    commands: dict[str, RegisteredCommand] = {}
    if not root.is_dir():
        logger.warning("command scan path is not a directory: %s", root)
        return CommandInventory(commands={}, source_file_map={})
    for cfile in sorted(root.rglob("*.c")):
        try:
            text = cfile.read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            logger.debug("skip %s: %s", cfile, e)
            continue
        text = _join_c_line_continuations(text)
        for name, line_no, ctx, likely in _extract_commands_from_c_text(cfile, text):
            rp = cfile.resolve()
            commands[name] = RegisteredCommand(
                name=name,
                source_file=rp,
                line_number=line_no,
                raw_context=ctx,
                likely_dialog=likely,
            )
    return CommandInventory(commands=commands, source_file_map={n: c.source_file for n, c in commands.items()})


def scan_navit_shipped_xml(xml_path: Path) -> list[str]:
    """Collect ``navit.<name>(`` command names from Navit config XML.

    Inspects ``onclick`` attributes on elements and scans element ``text`` / ``tail``
    (including CDATA menu blocks under ``<gui type="internal">``).
    """
    tree = etree.parse(str(Path(xml_path).expanduser()))
    names: set[str] = set()
    for el in tree.iter():
        if type(el.tag) is not str:
            continue
        v = el.get("onclick")
        if v:
            for m in _XML_NAVIT_ONCLICK_CMD.finditer(v):
                names.add(m.group(1))
        for chunk in (el.text, el.tail):
            if chunk:
                for m in _XML_NAVIT_ONCLICK_CMD.finditer(chunk):
                    names.add(m.group(1))
    return sorted(names)


def validate_onclick_commands(menu_model: MenuModel, inventory: CommandInventory) -> list[OnclickWarning]:
    """Match ``navit.*(`` on :class:`MenuButton` clicks against a command inventory."""
    out: list[OnclickWarning] = []
    for screen_name, sc in menu_model.screens.items():
        for it in sc.items:
            if not isinstance(it, MenuButton):
                continue
            oc = it.onclick or ""
            cmd = onclick_navit_command_name(oc)
            if cmd is None:
                continue
            src = it.src or ""
            rc = inventory.commands.get(cmd)
            if rc is None:
                out.append(
                    OnclickWarning(
                        screen_name=screen_name,
                        item_src=src,
                        onclick_value=oc,
                        warning_type="unknown_command",
                        command_name=cmd,
                    )
                )
            elif rc.likely_dialog:
                out.append(
                    OnclickWarning(
                        screen_name=screen_name,
                        item_src=src,
                        onclick_value=oc,
                        warning_type="likely_dialog",
                        command_name=cmd,
                        raw_context=rc.raw_context,
                    )
                )
            else:
                out.append(
                    OnclickWarning(
                        screen_name=screen_name,
                        item_src=src,
                        onclick_value=oc,
                        warning_type="known_command",
                        command_name=cmd,
                        raw_context=rc.raw_context,
                    )
                )
    return out


@dataclass
class MenuDiff:
    """Coarse comparison between a source-derived model and an XML-derived model."""

    only_in_source: set[str] = field(default_factory=set)
    only_in_xml: set[str] = field(default_factory=set)
    screen_item_diffs: dict[str, tuple[int, int]] = field(default_factory=dict)
    onclick_warnings: list[OnclickWarning] = field(default_factory=list)

    @property
    def has_differences(self) -> bool:
        return bool(
            self.only_in_source or self.only_in_xml or self.screen_item_diffs or self.onclick_warnings
        )

    @property
    def item_count_mismatch(self) -> dict[str, tuple[int, int]]:
        """Alias for :attr:`screen_item_diffs` (backward compatible)."""
        return self.screen_item_diffs

    def summary(self) -> str:
        lines: list[str] = []
        if self.only_in_source:
            lines.append("Screens only in source scan: " + ", ".join(sorted(self.only_in_source)))
        if self.only_in_xml:
            lines.append("Screens only in XML: " + ", ".join(sorted(self.only_in_xml)))
        if self.screen_item_diffs:
            parts = [
                f"{n} (source {a} vs xml {b})"
                for n, (a, b) in sorted(self.screen_item_diffs.items())
            ]
            lines.append("Screen item count differences: " + "; ".join(parts))
        unk = sum(1 for w in self.onclick_warnings if w.warning_type == "unknown_command")
        if unk:
            lines.append(f"Onclick warnings: {unk} unknown command(s)")
        if not lines:
            return "No differences detected."
        return "\n".join(lines)


def diff_models(source_model: MenuModel, xml_model: MenuModel) -> MenuDiff:
    ss = set(source_model.screens.keys())
    xs = set(xml_model.screens.keys())
    diff = MenuDiff(
        only_in_source=ss - xs,
        only_in_xml=xs - ss,
    )
    for n in ss & xs:
        a = len(source_model.screens[n].items)
        b = len(xml_model.screens[n].items)
        if a != b:
            diff.screen_item_diffs[n] = (a, b)
    return diff
