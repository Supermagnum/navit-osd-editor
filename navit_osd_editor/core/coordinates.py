"""
Navit OSD coordinate parsing and formatting.

Pixels may use negative values in XML for bottom-right anchoring (x from right, y from bottom).
Percent is always positive and relative to the corresponding screen dimension.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

CoordKind = Literal["px", "pct"]

_INT_RE = re.compile(r"^-?\d+$")
_PCT_RE = re.compile(r"^(\d+(?:\.\d+)?)%$")


@dataclass(frozen=True)
class Coordinate:
    """Canonical coordinate value after parsing."""

    kind: CoordKind
    value: float
    negative_anchor: bool = False

    def __post_init__(self) -> None:
        if self.kind == "pct" and self.negative_anchor:
            raise ValueError("percent coordinates cannot use negative anchoring")
        if self.kind == "pct" and self.value < 0:
            raise ValueError("negative percent is not valid in Navit")


def parse_coordinate(raw: str, *, axis: str | None = None) -> Coordinate:
    """
    Parse a Navit x/y/w/h attribute string.

    axis: optional "x"|"y"|"w"|"h" — negative width/height are rejected as invalid.
    """
    s = raw.strip()
    if not s:
        raise ValueError("empty coordinate string")

    m = _PCT_RE.match(s)
    if m:
        v = float(m.group(1))
        if v < 0:
            raise ValueError(f"invalid negative percent: {raw!r}")
        return Coordinate(kind="pct", value=v, negative_anchor=False)

    if not _INT_RE.match(s):
        raise ValueError(f"unrecognized coordinate format: {raw!r}")

    n = int(s, 10)
    if axis in ("w", "h") and n < 0:
        raise ValueError(f"negative {axis} is not supported: {raw!r}")

    if n < 0:
        return Coordinate(kind="px", value=float(-n), negative_anchor=True)
    return Coordinate(kind="px", value=float(n), negative_anchor=False)


def format_coordinate(c: Coordinate) -> str:
    """Serialize back to the canonical Navit attribute string."""
    if c.kind == "pct":
        v = c.value
        if v == int(v):
            return f"{int(v)}%"
        return f"{v}%"
    if c.negative_anchor:
        return str(int(-c.value))
    return str(int(c.value))


def resolve_to_pixels(c: Coordinate, screen_dimension: int) -> int:
    """
    Convert a coordinate to a pixel length/offset along one axis for canvas layout.

    For pixel x/y with negative anchoring, returns the offset from the top-left
    origin (same rule as NavitConfigurator: scene_dim + stored_negative).
    For percent, returns round(screen_dimension * percent / 100).
    """
    if screen_dimension < 0:
        raise ValueError("screen_dimension must be non-negative")
    if c.kind == "pct":
        return int(round(screen_dimension * (c.value / 100.0)))
    v = int(c.value)
    if c.negative_anchor:
        return screen_dimension - v
    return v


def snap_to_grid(value: float, grid_size: int, enabled: bool) -> int:
    """Snap a pixel coordinate to the nearest grid line when enabled."""
    if not enabled or grid_size < 2:
        return int(round(value))
    g = grid_size
    return int(round(value / g) * g)


def scene_edge_to_coordinate(
    edge_px: int,
    screen_dimension: int,
    prev: Coordinate | None,
) -> Coordinate:
    """
    Convert a top/left edge in scene pixels back to a stored Coordinate.

    Preserves percent vs pixel and negative anchoring when ``prev`` is provided.
    """
    if screen_dimension <= 0:
        return Coordinate(kind="px", value=float(edge_px))
    if prev is None:
        return Coordinate(kind="px", value=float(edge_px))
    if prev.kind == "pct":
        pct = 100.0 * edge_px / screen_dimension
        return Coordinate(kind="pct", value=pct)
    if prev.negative_anchor:
        dist = screen_dimension - edge_px
        return Coordinate(kind="px", value=float(dist), negative_anchor=True)
    return Coordinate(kind="px", value=float(edge_px))


def scene_size_to_coordinate(size_px: int, screen_dimension: int, prev: Coordinate | None) -> Coordinate:
    """Convert width/height in scene pixels back to stored Coordinate."""
    if size_px < 1:
        size_px = 1
    if screen_dimension <= 0:
        return Coordinate(kind="px", value=float(size_px))
    if prev is not None and prev.kind == "pct":
        pct = 100.0 * size_px / screen_dimension
        return Coordinate(kind="pct", value=pct)
    return Coordinate(kind="px", value=float(size_px))
