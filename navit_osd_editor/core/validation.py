"""Off-screen warnings for OSD rectangles."""

from __future__ import annotations

from navit_osd_editor.core.coordinates import resolve_to_pixels
from navit_osd_editor.core.screen_model import ScreenModel
from navit_osd_editor.model.osd_element import OsdElement


def osd_pixel_rect(osd: OsdElement, screen: ScreenModel) -> tuple[int, int, int, int] | None:
    """
    Return ``(left, top, width, height)`` in canvas pixels, or None if coordinates are incomplete.
    """
    if osd.x is None or osd.y is None:
        return None
    w = osd.w
    h = osd.h
    if w is None or h is None:
        return None
    cw = screen.canvas_width
    ch = screen.canvas_height
    left = resolve_to_pixels(osd.x, cw)
    top = resolve_to_pixels(osd.y, ch)
    width = resolve_to_pixels(w, cw)
    height = resolve_to_pixels(h, ch)
    return left, top, width, height


def validate_osd_on_screen(osd: OsdElement, screen: ScreenModel) -> list[str]:
    """Return human-readable warnings if the OSD box lies outside the canvas."""
    rect = osd_pixel_rect(osd, screen)
    if rect is None:
        return ["incomplete x/y/w/h; cannot validate on-screen placement"]
    left, top, width, height = rect
    msgs: list[str] = []
    if width < 1 or height < 1:
        msgs.append("width or height resolves to less than one pixel")
    if left < 0 or top < 0:
        msgs.append("top-left is negative (off-screen to the top or left)")
    if left + width > screen.canvas_width or top + height > screen.canvas_height:
        msgs.append("extends past the right or bottom edge of the canvas")
    return msgs
