"""Tests for XML loading, xi:include resolution, and serialization."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from lxml import etree

from navit_osd_editor.xmlio.document import LoadedConfig
from navit_osd_editor.xmlio.include_resolver import IncludeCycleError, resolve_includes
from navit_osd_editor.xmlio.serializer import save_loaded_config

GOLDEN = Path(__file__).resolve().parent / "golden"


def _osd_attribs_from_path(path: Path) -> list[dict[str, str]]:
    tree = etree.parse(str(path))
    out: list[dict[str, str]] = []
    for e in tree.iter():
        if type(e.tag) is not str:
            continue
        if etree.QName(e).localname == "osd":
            out.append(dict(e.attrib))
    return out


def test_round_trip_minimal_osd(tmp_path: Path) -> None:
    src = GOLDEN / "minimal_navit.xml"
    dst = tmp_path / "navit.xml"
    shutil.copy(src, dst)
    before = _osd_attribs_from_path(dst)

    cfg = LoadedConfig(dst)
    cfg.save()

    data = dst.read_bytes()
    assert not data.startswith(b"\xef\xbb\xbf")

    after = _osd_attribs_from_path(dst)
    assert after == before


def test_xinclude_provenance(tmp_path: Path) -> None:
    shutil.copy(GOLDEN / "root_xinclude.xml", tmp_path / "root_xinclude.xml")
    shutil.copy(GOLDEN / "fragment_osd.xml", tmp_path / "fragment_osd.xml")
    root = tmp_path / "root_xinclude.xml"
    frag = (tmp_path / "fragment_osd.xml").resolve()

    cfg = LoadedConfig(root)
    osds = cfg.osd_elements_with_provenance()
    assert len(osds) == 1
    elem, src = osds[0]
    assert src == frag
    assert elem.get("type") == "button"
    assert elem.get("x") == "5%"


def test_include_cycle_raises(tmp_path: Path) -> None:
    shutil.copy(GOLDEN / "cycle_a.xml", tmp_path / "cycle_a.xml")
    shutil.copy(GOLDEN / "cycle_b.xml", tmp_path / "cycle_b.xml")
    with pytest.raises(IncludeCycleError):
        resolve_includes(tmp_path / "cycle_a.xml")


def test_save_splits_fragment(tmp_path: Path) -> None:
    shutil.copy(GOLDEN / "root_xinclude.xml", tmp_path / "root_xinclude.xml")
    shutil.copy(GOLDEN / "fragment_osd.xml", tmp_path / "fragment_osd.xml")
    root = tmp_path / "root_xinclude.xml"
    frag = tmp_path / "fragment_osd.xml"

    cfg = LoadedConfig(root)
    osd_el, _ = cfg.osd_elements_with_provenance()[0]
    osd_el.set("label", "ok")

    save_loaded_config(cfg)

    frag_tree = etree.parse(str(frag))
    osd = next(
        e for e in frag_tree.iter() if type(e.tag) is str and etree.QName(e).localname == "osd"
    )
    assert osd.get("label") == "ok"

    root_tree = etree.parse(str(root))
    xi_ns = "http://www.w3.org/2001/XInclude"
    includes = [e for e in root_tree.iter() if type(e.tag) is str and e.tag == f"{{{xi_ns}}}include"]
    assert len(includes) == 1
    assert includes[0].get("href") == "fragment_osd.xml"
