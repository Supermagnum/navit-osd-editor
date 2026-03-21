"""Proportional rescaling of OSD pixel coordinates between resolutions."""

from __future__ import annotations

from copy import deepcopy

from navit_osd_editor.core.coordinates import Coordinate
from navit_osd_editor.core.screen_model import ScreenModel
from navit_osd_editor.model.osd_collection import OsdCollection
from navit_osd_editor.model.osd_element import OsdElement


def scale_value(
    coord: Coordinate | None,
    from_dim: int,
    to_dim: int,
    *,
    is_wh: bool = False,
) -> Coordinate | None:
    """
    Scale one coordinate from ``from_dim`` to ``to_dim``.

    Percent values are returned unchanged. Pixel values scale linearly; negative
    anchoring preserves sign semantics (magnitude scales, anchor remains toward
    the opposite edge). Width/height are clamped to at least 1 pixel.
    """
    if coord is None:
        return None
    if coord.kind == "pct":
        return coord
    if from_dim <= 0 or to_dim <= 0:
        return coord
    ratio = to_dim / float(from_dim)
    raw = round(coord.value * ratio)
    if is_wh:
        mag = max(1, int(raw))
    else:
        mag = int(raw)
    if coord.negative_anchor:
        return Coordinate(kind="px", value=float(mag), negative_anchor=True)
    return Coordinate(kind="px", value=float(mag), negative_anchor=False)


def _clone_scaled_element(
    o: OsdElement,
    fw: int,
    fh: int,
    tw: int,
    th: int,
) -> OsdElement:
    o.to_element()
    el = deepcopy(o.element)
    neo = OsdElement.from_element(el, o.source_file)
    neo.x = scale_value(neo.x, fw, tw, is_wh=False)
    neo.y = scale_value(neo.y, fh, th, is_wh=False)
    neo.w = scale_value(neo.w, fw, tw, is_wh=True)
    neo.h = scale_value(neo.h, fh, th, is_wh=True)
    neo.to_element()
    return neo


def scale(
    collection: OsdCollection,
    from_screen: ScreenModel,
    to_screen: ScreenModel,
    parent=None,
) -> OsdCollection:
    """
    Return a new collection with all elements' coordinates scaled.

    Uses ``from_screen.width_px`` / ``height_px`` vs ``to_screen`` (not canvas swap).
    """
    fw, fh = from_screen.width_px, from_screen.height_px
    tw, th = to_screen.width_px, to_screen.height_px
    out = OsdCollection(parent)
    for o in collection:
        out.add(_clone_scaled_element(o, fw, fh, tw, th))
    return out


class LayoutScaler:
    """Namespace for proportional layout scaling (see :func:`scale`)."""

    scale = staticmethod(scale)
