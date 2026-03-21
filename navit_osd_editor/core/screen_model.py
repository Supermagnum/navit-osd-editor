"""Logical display surface for resolving percent-based OSD coordinates."""

from __future__ import annotations


class ScreenModel:
    """Width and height of the target device in pixels, plus optional portrait swap for preview."""

    def __init__(self, width_px: int = 800, height_px: int = 480, landscape: bool = True) -> None:
        if width_px < 1 or height_px < 1:
            raise ValueError("screen dimensions must be positive")
        self.width_px = width_px
        self.height_px = height_px
        self.landscape = landscape

    def set_base_size(self, width_px: int, height_px: int) -> None:
        self.width_px = max(1, width_px)
        self.height_px = max(1, height_px)

    def set_landscape(self, landscape: bool) -> None:
        self.landscape = landscape

    @property
    def canvas_width(self) -> int:
        return self.width_px if self.landscape else self.height_px

    @property
    def canvas_height(self) -> int:
        return self.height_px if self.landscape else self.width_px
