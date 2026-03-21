"""
Loaded configuration: merged XML tree, provenance, and reload/save hooks.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from lxml import etree

from navit_osd_editor.xmlio.include_resolver import (
    ExpandedInclude,
    ProvenanceMap,
    ResolvedDocument,
    resolve_includes,
)


class LoadedConfig:
    """
    Central handle for the application: one merged logical tree and file provenance.

    UI layers build ``OsdElement`` / views from :meth:`iter_osd_elements`.
    """

    def __init__(self, root_path: Path | str) -> None:
        self._root_path = Path(root_path).expanduser()
        self._resolved: ResolvedDocument | None = None
        self.reload()

    @property
    def root_path(self) -> Path:
        return self._root_path.resolve()

    @property
    def resolved(self) -> ResolvedDocument:
        if self._resolved is None:
            raise RuntimeError("LoadedConfig not initialized")
        return self._resolved

    @property
    def root(self) -> etree._Element:
        return self.resolved.root

    @property
    def provenance(self) -> ProvenanceMap:
        return self.resolved.provenance

    @property
    def expanded_includes(self):
        return self.resolved.expanded_includes

    def reload(self) -> None:
        """Re-read ``root_path`` from disk and re-expand includes."""
        if not self._root_path.is_file():
            raise FileNotFoundError(f"navit config not found: {self._root_path}")
        self._resolved = resolve_includes(self._root_path)

    def save(self) -> None:
        """Write all backing files (root + fragments)."""
        from navit_osd_editor.xmlio.serializer import save_loaded_config

        save_loaded_config(self)

    def replace_expanded_include(self, index: int, new_include: ExpandedInclude) -> None:
        """Replace one entry in :attr:`expanded_includes` (e.g. update ``href`` after re-export)."""
        r = self.resolved
        lst = list(r.expanded_includes)
        if index < 0 or index >= len(lst):
            raise IndexError("expanded include index out of range")
        lst[index] = new_include
        self._resolved = ResolvedDocument(
            root=r.root,
            provenance=r.provenance,
            root_path=r.root_path,
            expanded_includes=tuple(lst),
        )

    def iter_osd_elements(self) -> Iterator[etree._Element]:
        """All ``<osd>`` elements in merged document order (any namespace local name)."""
        for elem in self.root.iter():
            if type(elem.tag) is not str:
                continue
            if etree.QName(elem).localname == "osd":
                yield elem

    def osd_elements_with_provenance(self) -> list[tuple[etree._Element, Path]]:
        """``(element, source_file)`` pairs for every OSD item."""
        out: list[tuple[etree._Element, Path]] = []
        prov = self.provenance
        for elem in self.iter_osd_elements():
            if elem not in prov:
                raise KeyError(f"provenance missing for osd element {elem!r}")
            out.append((elem, prov[elem]))
        return out

    @property
    def all_source_paths(self) -> frozenset[Path]:
        """Root and every included fragment path."""
        return self.resolved.all_source_paths

    def new_osd_insertion_point(self) -> tuple[etree._Element, int, Path]:
        """
        Parent element, insert index, and provenance file for a new ``<osd>``.

        Inserts immediately after the last ``<osd>`` in document order; if there are
        no OSD elements, appends under the document root.
        """
        rpath = self.root_path.resolve()
        last = None
        for elem in self.iter_osd_elements():
            last = elem
        if last is not None:
            parent = last.getparent()
            if parent is None:
                parent = self.root
            prov = self.provenance.get(last, rpath)
            return parent, parent.index(last) + 1, prov
        return self.root, len(self.root), rpath
