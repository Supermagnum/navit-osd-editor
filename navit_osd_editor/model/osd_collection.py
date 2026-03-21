"""Ordered collection of :class:`OsdElement` with stable string IDs."""

from __future__ import annotations

from collections.abc import Iterator
from copy import deepcopy
from pathlib import Path
from typing import TYPE_CHECKING

from lxml import etree
from PyQt6.QtCore import QObject, pyqtSignal

from navit_osd_editor.model.osd_element import OsdElement

if TYPE_CHECKING:
    from navit_osd_editor.xmlio.document import LoadedConfig


class OsdCollection(QObject):
    """List-like container keyed by :attr:`OsdElement.stable_id`."""

    element_added = pyqtSignal(object)
    element_removed = pyqtSignal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._by_id: dict[str, OsdElement] = {}
        self._order: list[str] = []

    @classmethod
    def from_loaded_config(cls, cfg: LoadedConfig, parent: QObject | None = None) -> OsdCollection:
        col = cls(parent)
        for elem, src in cfg.osd_elements_with_provenance():
            o = OsdElement.from_element(elem, src)
            col._by_id[o.stable_id] = o
            col._order.append(o.stable_id)
        return col

    def add(self, element: OsdElement) -> None:
        sid = element.stable_id
        if sid in self._by_id:
            raise ValueError(f"duplicate stable_id: {sid}")
        self._by_id[sid] = element
        self._order.append(sid)
        self.element_added.emit(element)

    def remove(self, stable_id: str) -> None:
        if stable_id not in self._by_id:
            raise KeyError(stable_id)
        self._order.remove(stable_id)
        del self._by_id[stable_id]
        self.element_removed.emit(stable_id)

    def by_id(self, stable_id: str) -> OsdElement:
        return self._by_id[stable_id]

    def __iter__(self) -> Iterator[OsdElement]:
        for sid in self._order:
            yield self._by_id[sid]

    def __len__(self) -> int:
        return len(self._order)

    def __contains__(self, stable_id: str) -> bool:
        return stable_id in self._by_id

    def clear(self) -> None:
        for sid in list(self._order):
            self.remove(sid)

    def snapshot_elements(self) -> list[tuple[Path, etree._Element]]:
        """Deep copy of each backing element for undo / replace."""
        return [(o.source_file, deepcopy(o.element)) for o in self]

    def load_snapshot(self, snap: list[tuple[Path, etree._Element]]) -> None:
        """Replace contents with clones from :meth:`snapshot_elements`."""
        self.clear()
        for src, el in snap:
            self.add(OsdElement.from_element(deepcopy(el), src))
