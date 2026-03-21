"""
One ``<osd>`` element: live lxml node, typed coordinates, and extra attributes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree

from navit_osd_editor.core.coordinates import Coordinate, format_coordinate, parse_coordinate

_CORE_ATTRS = frozenset({"type", "enabled", "x", "y", "w", "h"})


@dataclass
class OsdElement:
    """Canonical OSD model; mutations should go through undo commands where applicable."""

    element: etree._Element
    source_file: Path
    osd_type: str
    enabled: bool | None
    x: Coordinate | None
    y: Coordinate | None
    w: Coordinate | None
    h: Coordinate | None
    attrs: dict[str, str] = field(default_factory=dict)

    @property
    def stable_id(self) -> str:
        return f"{self.source_file.resolve()}:{id(self.element)}"

    @classmethod
    def from_element(cls, elem: etree._Element, source_file: Path | str) -> OsdElement:
        src = Path(source_file).resolve()
        osd_type = elem.get("type") or ""
        raw_en = elem.get("enabled")
        if raw_en is None:
            enabled: bool | None = None
        else:
            enabled = raw_en.strip().lower() not in ("no", "0", "false")

        def coord(name: str, axis: str) -> Coordinate | None:
            s = elem.get(name)
            if s is None:
                return None
            return parse_coordinate(s, axis=axis)

        attrs = {k: v for k, v in elem.attrib.items() if k not in _CORE_ATTRS}
        return cls(
            element=elem,
            source_file=src,
            osd_type=osd_type,
            enabled=enabled,
            x=coord("x", "x"),
            y=coord("y", "y"),
            w=coord("w", "w"),
            h=coord("h", "h"),
            attrs=attrs,
        )

    def reload_fields_from_element(self) -> None:
        """Refresh Python fields from the underlying lxml element."""
        fresh = OsdElement.from_element(self.element, self.source_file)
        self.osd_type = fresh.osd_type
        self.enabled = fresh.enabled
        self.x = fresh.x
        self.y = fresh.y
        self.w = fresh.w
        self.h = fresh.h
        self.attrs = fresh.attrs

    def to_element(self) -> None:
        """Write all fields back to :attr:`element` attributes."""
        el = self.element
        if self.osd_type:
            el.set("type", self.osd_type)
        else:
            el.attrib.pop("type", None)

        if self.enabled is None:
            el.attrib.pop("enabled", None)
        else:
            el.set("enabled", "yes" if self.enabled else "no")

        for name, coord in (("x", self.x), ("y", self.y), ("w", self.w), ("h", self.h)):
            if coord is None:
                el.attrib.pop(name, None)
            else:
                el.set(name, format_coordinate(coord))

        managed = set(_CORE_ATTRS)
        for k in list(el.attrib.keys()):
            if k not in managed and k not in self.attrs:
                el.attrib.pop(k, None)
        for k, v in self.attrs.items():
            el.set(k, v)
