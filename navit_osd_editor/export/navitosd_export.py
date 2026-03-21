"""Standalone ``navitOSD.xml`` export and optional ``xi:include`` wiring."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from pathlib import Path

from lxml import etree

from navit_osd_editor.model.osd_collection import OsdCollection
from navit_osd_editor.xmlio.backup import backup_file
from navit_osd_editor.xmlio.document import LoadedConfig
from navit_osd_editor.xmlio.namespaces import XI_INCLUDE_TAG


def _find_navit_element(root: etree._Element) -> etree._Element:
    if type(root.tag) is str and etree.QName(root).localname == "navit":
        return root
    for el in root.iter():
        if type(el.tag) is str and etree.QName(el).localname == "navit":
            return el
    return root


def _resolved_href(root_xml_dir: Path, href: str) -> Path | None:
    try:
        return (root_xml_dir / href).resolve()
    except (OSError, ValueError):
        return None


class NavitOsdExporter:
    """Write OSD elements to ``<navit>`` XML and manage ``xi:include`` in the root config."""

    @staticmethod
    def export_osd_only(collection: OsdCollection, output_path: Path) -> None:
        """Write all ``<osd>`` elements under a ``<navit>`` root (UTF-8, no BOM)."""
        path = Path(output_path)
        if path.is_file():
            backup_file(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        root = etree.Element("navit")
        for osd in collection:
            osd.to_element()
            root.append(deepcopy(osd.element))
        data = etree.tostring(
            root,
            encoding="utf-8",
            xml_declaration=True,
            pretty_print=False,
            with_comments=True,
        )
        if data.startswith(b"\xef\xbb\xbf"):
            raise RuntimeError("internal error: BOM in OSD export")
        path.write_bytes(data)

    @staticmethod
    def update_xinclude(root_config: LoadedConfig, output_path: Path) -> None:
        """
        Insert or update ``xi:include`` under the first ``<navit>`` element in the merged tree.

        ``href`` is relative to the directory of the root ``navit.xml``.
        """
        root_xml = root_config.root_path.resolve()
        root_dir = root_xml.parent
        out_abs = Path(output_path).resolve()
        try:
            rel = out_abs.relative_to(root_dir)
        except ValueError:
            rel = Path(out_abs.name)
        href = rel.as_posix()

        navit = _find_navit_element(root_config.root)
        existing: etree._Element | None = None
        for child in list(navit):
            if isinstance(child, etree._Element) and child.tag == XI_INCLUDE_TAG:
                ch = child.get("href")
                if ch and _resolved_href(root_dir, ch) == out_abs:
                    existing = child
                    break
        if existing is not None:
            existing.set("href", href)
            return

        for i, inc in enumerate(root_config.resolved.expanded_includes):
            if inc.fragment_path.resolve() == out_abs:
                root_config.replace_expanded_include(i, replace(inc, href=href))
                return

        inc = etree.Element(XI_INCLUDE_TAG, href=href)
        insert_at = len(navit)
        last_osd = -1
        for i, child in enumerate(navit):
            if isinstance(child, etree._Element) and etree.QName(child).localname == "osd":
                last_osd = i
        if last_osd >= 0:
            insert_at = last_osd + 1
        navit.insert(insert_at, inc)

    @staticmethod
    def export(collection: OsdCollection, output_path: Path, root_config: LoadedConfig) -> None:
        """Write OSD file, then update ``xi:include`` in the loaded root config tree."""
        NavitOsdExporter.export_osd_only(collection, output_path)
        root_xml = root_config.root_path
        if root_xml.is_file():
            backup_file(root_xml)
        NavitOsdExporter.update_xinclude(root_config, output_path)
        root_config.save()


def export_osd_fragment(cfg: LoadedConfig, target: Path | str) -> None:
    """Backward-compatible: export current OSD set without modifying ``navit.xml``."""
    col = OsdCollection()
    for elem, src in cfg.osd_elements_with_provenance():
        from navit_osd_editor.model.osd_element import OsdElement

        col.add(OsdElement.from_element(elem, src))
    NavitOsdExporter.export_osd_only(col, Path(target))
