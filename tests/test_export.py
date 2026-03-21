"""Layout scaling and navitOSD export."""

from __future__ import annotations

from pathlib import Path

import pytest
from lxml import etree

from navit_osd_editor.core.coordinates import Coordinate
from navit_osd_editor.core.screen_model import ScreenModel
from navit_osd_editor.export.navitosd_export import NavitOsdExporter, export_osd_fragment
from navit_osd_editor.export.scale_layout import LayoutScaler, scale_value
from navit_osd_editor.model.osd_collection import OsdCollection
from navit_osd_editor.model.osd_element import OsdElement
from navit_osd_editor.xmlio.document import LoadedConfig
from navit_osd_editor.xmlio.namespaces import XI_NS


def test_scale_value_positive_px() -> None:
    c = Coordinate(kind="px", value=100.0, negative_anchor=False)
    out = scale_value(c, 800, 1024, is_wh=False)
    assert out is not None
    assert out.kind == "px"
    assert out.negative_anchor is False
    assert out.value == 128


def test_scale_value_negative_anchor() -> None:
    c = Coordinate(kind="px", value=10.0, negative_anchor=True)
    out = scale_value(c, 800, 1024, is_wh=False)
    assert out is not None
    assert out.negative_anchor is True
    assert out.value == 13


def test_scale_value_percent_unchanged() -> None:
    c = Coordinate(kind="pct", value=50.0)
    assert scale_value(c, 800, 1024, is_wh=False) == c


def test_scale_value_wh_minimum_one() -> None:
    c = Coordinate(kind="px", value=1.0, negative_anchor=False)
    out = scale_value(c, 10000, 100, is_wh=True)
    assert out is not None
    assert out.value >= 1


def test_layout_scaler_collection_negative_and_positive(tmp_path: Path) -> None:
    src = tmp_path / "src.xml"
    root = etree.Element("config")
    navit = etree.SubElement(root, "navit")
    o1 = etree.SubElement(navit, "osd", type="button", x="100", y="50", w="40", h="30", enabled="yes")
    o2 = etree.SubElement(navit, "osd", type="text", x="-80", y="20", w="80", h="24", enabled="yes")
    etree.ElementTree(root).write(str(src), encoding="utf-8", xml_declaration=True)
    cfg = LoadedConfig(src)
    col = OsdCollection.from_loaded_config(cfg)
    f = ScreenModel(800, 480, True)
    t = ScreenModel(1024, 600, True)
    out = LayoutScaler.scale(col, f, t, None)
    els = list(out)
    assert len(els) == 2
    assert els[0].element.get("x") == "128"
    assert els[1].element.get("x") == "-102"


def test_export_osd_only_xml_utf8_no_bom(tmp_path: Path) -> None:
    src = tmp_path / "c.xml"
    root = etree.Element("config")
    navit = etree.SubElement(root, "navit")
    etree.SubElement(navit, "osd", type="button", x="1", y="2", w="3", h="4", enabled="yes")
    etree.ElementTree(root).write(str(src), encoding="utf-8", xml_declaration=True)
    cfg = LoadedConfig(src)
    col = OsdCollection.from_loaded_config(cfg)
    outp = tmp_path / "out.xml"
    NavitOsdExporter.export_osd_only(col, outp)
    raw = outp.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert raw.startswith(b"<?xml")
    tree = etree.parse(str(outp))
    r = tree.getroot()
    assert r.tag == "navit"
    osds = [e for e in r if isinstance(e, etree._Element) and etree.QName(e).localname == "osd"]
    assert len(osds) == 1


def test_export_updates_xinclude(tmp_path: Path) -> None:
    navit_xml = tmp_path / "navit.xml"
    osd_path = tmp_path / "navitOSD.xml"
    root = etree.Element("config")
    etree.SubElement(root, "navit")
    etree.ElementTree(root).write(str(navit_xml), encoding="utf-8", xml_declaration=True)
    cfg = LoadedConfig(navit_xml)
    col = OsdCollection()
    el = etree.Element("osd", type="button", x="0", y="0", w="10", h="10", enabled="yes")
    col.add(OsdElement.from_element(el, navit_xml))
    NavitOsdExporter.export(col, osd_path, cfg)

    cfg2 = LoadedConfig(navit_xml)
    assert len(cfg2.expanded_includes) == 1
    assert cfg2.expanded_includes[0].href == "navitOSD.xml"

    NavitOsdExporter.export(col, osd_path, cfg2)

    cfg3 = LoadedConfig(navit_xml)
    assert len(cfg3.expanded_includes) == 1
    assert cfg3.expanded_includes[0].href == "navitOSD.xml"


def test_export_backs_up_osd_and_root_on_repeat(tmp_path: Path) -> None:
    navit_xml = tmp_path / "navit.xml"
    osd_path = tmp_path / "navitOSD.xml"
    root = etree.Element("config")
    etree.SubElement(root, "navit")
    etree.ElementTree(root).write(str(navit_xml), encoding="utf-8", xml_declaration=True)
    cfg = LoadedConfig(navit_xml)
    col = OsdCollection()
    el = etree.Element("osd", type="button", x="0", y="0", w="10", h="10", enabled="yes")
    col.add(OsdElement.from_element(el, navit_xml))
    NavitOsdExporter.export(col, osd_path, cfg)
    NavitOsdExporter.export(col, osd_path, LoadedConfig(navit_xml))
    bak = [p.name for p in tmp_path.iterdir() if p.is_file() and ".bak." in p.name]
    assert any(n.startswith("navit.xml.bak.") for n in bak)
    assert any(n.startswith("navitOSD.xml.bak.") for n in bak)


def test_export_creates_backups(tmp_path: Path) -> None:
    navit_xml = tmp_path / "navit.xml"
    osd_path = tmp_path / "navitOSD.xml"
    root = etree.Element("config")
    navit = etree.SubElement(root, "navit")
    etree.ElementTree(root).write(str(navit_xml), encoding="utf-8", xml_declaration=True)
    osd_path.write_bytes(b"<navit/>")
    cfg = LoadedConfig(navit_xml)
    col = OsdCollection()
    el = etree.Element("osd", type="t", x="0", y="0", w="1", h="1", enabled="yes")
    col.add(OsdElement.from_element(el, navit_xml))
    NavitOsdExporter.export_osd_only(col, osd_path)
    assert any(p.name.endswith(".bak.") or ".bak." in p.name for p in tmp_path.iterdir() if p.is_file())


def test_scale_export_reload_roundtrip_coords(tmp_path: Path) -> None:
    osd_path = tmp_path / "osd.xml"
    navit_path = tmp_path / "navit.xml"
    col0 = OsdCollection()
    el = etree.Element("osd", type="button", x="400", y="240", w="80", h="60", enabled="yes")
    col0.add(OsdElement.from_element(el, osd_path))
    f = ScreenModel(800, 480, True)
    t = ScreenModel(400, 240, True)
    scaled = LayoutScaler.scale(col0, f, t, None)
    NavitOsdExporter.export_osd_only(scaled, osd_path)
    navit_path.write_text(
        f'<?xml version="1.0" encoding="utf-8"?>\n'
        f"<config>\n"
        f'<navit xmlns:xi="{XI_NS}">\n'
        f'<xi:include href="osd.xml"/>\n'
        f"</navit>\n"
        f"</config>\n",
        encoding="utf-8",
    )
    cfg = LoadedConfig(navit_path)
    osd = next(cfg.iter_osd_elements())
    assert osd.get("x") == "200"
    assert osd.get("y") == "120"
    assert osd.get("w") == "40"
    assert osd.get("h") == "30"


def test_export_osd_fragment_backward_compat(tmp_path: Path) -> None:
    src = tmp_path / "n.xml"
    root = etree.Element("config")
    navit = etree.SubElement(root, "navit")
    etree.SubElement(navit, "osd", type="a", x="0", y="0", w="1", h="1", enabled="yes")
    etree.ElementTree(root).write(str(src), encoding="utf-8", xml_declaration=True)
    cfg = LoadedConfig(src)
    p = tmp_path / "frag.xml"
    export_osd_fragment(cfg, p)
    data = p.read_text(encoding="utf-8")
    assert "<navit>" in data
    assert "type=\"a\"" in data
