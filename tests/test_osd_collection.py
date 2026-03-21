"""OsdCollection and undo command behaviour."""

from __future__ import annotations

from pathlib import Path

from lxml import etree

from navit_osd_editor.model.osd_collection import OsdCollection
from navit_osd_editor.model.osd_element import OsdElement
from navit_osd_editor.model.undo_stack import SetAttributeCommand, SetCoordinateCommand, UndoStack
from navit_osd_editor.core.coordinates import parse_coordinate


def _make_osd(path: Path, letter: str) -> OsdElement:
    el = etree.Element(
        "osd",
        type="button",
        x="1",
        y="1",
        w="10",
        h="10",
        command=letter,
    )
    return OsdElement.from_element(el, path)


def test_remove_middle_preserves_other_ids(tmp_path: Path) -> None:
    p = tmp_path / "dummy.xml"
    p.touch()
    a = _make_osd(p, "a")
    b = _make_osd(p, "b")
    c = _make_osd(p, "c")
    id_a, id_b, id_c = a.stable_id, b.stable_id, c.stable_id

    col = OsdCollection()
    for e in (a, b, c):
        col.add(e)
    col.remove(id_b)

    assert col.by_id(id_a).element.get("command") == "a"
    assert col.by_id(id_c).element.get("command") == "c"
    assert id_a == col.by_id(id_a).stable_id
    assert id_c == col.by_id(id_c).stable_id
    assert len(col) == 2


def test_undo_set_attribute(qapp, tmp_path: Path) -> None:
    p = tmp_path / "x.xml"
    p.touch()
    osd = _make_osd(p, "old")
    stack = UndoStack()
    stack.push(SetAttributeCommand(osd, "command", "new", "edit command"))
    assert osd.element.get("command") == "new"
    stack.undo()
    assert osd.element.get("command") == "old"


def test_undo_set_coordinate(qapp, tmp_path: Path) -> None:
    p = tmp_path / "x.xml"
    p.touch()
    osd = _make_osd(p, "x")
    new_x = parse_coordinate("99", axis="x")
    stack = UndoStack()
    stack.push(SetCoordinateCommand(osd, "x", new_x, "move"))
    assert osd.element.get("x") == "99"
    stack.undo()
    assert osd.element.get("x") == "1"
