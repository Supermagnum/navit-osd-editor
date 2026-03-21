"""Read-only visual preview of one internal-GUI menu screen."""

from __future__ import annotations

from PyQt6.QtCore import QPoint, QRect, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QMouseEvent, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from navit_osd_editor.core.screen_model import ScreenModel
from navit_osd_editor.model.menu_model import (
    MenuButton,
    MenuFormButton,
    MenuItem,
    MenuLink,
    MenuScreen,
)


class ScreenPreview(QWidget):
    """Grid-flow preview of :class:`~navit_osd_editor.model.menu_model.MenuScreen` items."""

    item_activated = pyqtSignal(object)

    _BASE_W = 80
    _BASE_H = 60
    _MARGIN = 6

    def __init__(self, screen_model: ScreenModel, parent=None) -> None:
        super().__init__(parent)
        self._screen_model = screen_model
        self._menu: MenuScreen | None = None
        self._cells: list[tuple[QRect, MenuItem]] = []
        self.setMinimumSize(200, 160)

    def set_screen_model(self, sm: ScreenModel) -> None:
        self._screen_model = sm
        self.updateGeometry()
        self.update()

    def set_menu_screen(self, menu: MenuScreen | None) -> None:
        self._menu = menu
        self._cells.clear()
        self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._layout_cells()

    def paintEvent(self, event) -> None:
        self._layout_cells()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(245, 246, 250))
        if self._menu is None:
            painter.setPen(QColor(90, 90, 110))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "No screen selected")
            return
        font = QFont()
        font.setPointSize(8)
        painter.setFont(font)
        fm = QFontMetrics(font)
        for rect, it in self._cells:
            if isinstance(it, MenuLink):
                self._draw_link(painter, fm, rect, it)
            else:
                self._draw_button_like(painter, fm, rect, it)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)
        pos = event.position().toPoint()
        for rect, it in self._cells:
            if rect.contains(pos):
                self.item_activated.emit(it)
                break
        super().mousePressEvent(event)

    def _scale(self) -> float:
        cw = max(1, self._screen_model.canvas_width)
        ch = max(1, self._screen_model.canvas_height)
        sx = self.width() / float(cw)
        sy = self.height() / float(ch)
        return max(0.25, min(sx, sy, 2.0))

    def _layout_cells(self) -> None:
        self._cells.clear()
        if self._menu is None:
            return
        scale = self._scale()
        cw = int(self._BASE_W * scale)
        ch = int(self._BASE_H * scale)
        inner_w = max(1, self.width() - 2 * self._MARGIN)
        ncols = max(1, inner_w // (cw + self._MARGIN))
        x0 = self._MARGIN
        y = self._MARGIN
        x = x0
        col = 0
        for it in self._menu.items:
            r = QRect(x, y, cw, ch)
            self._cells.append((r, it))
            col += 1
            if col >= ncols:
                col = 0
                x = x0
                y += ch + self._MARGIN
            else:
                x += cw + self._MARGIN

    def _draw_button_like(self, painter: QPainter, fm: QFontMetrics, rect: QRect, it: MenuItem) -> None:
        assert isinstance(it, (MenuButton, MenuFormButton))
        src = it.src
        label = src if len(src) <= 18 else src[:15] + "..."
        cond = bool(it.cond)
        pen = QPen(QColor(55, 65, 95), 2 if cond else 1)
        if cond:
            pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(QColor(210, 225, 250))
        painter.drawRoundedRect(rect, 6, 6)
        painter.setPen(QColor(30, 30, 40))
        painter.drawText(rect.adjusted(4, 4, -4, -4), Qt.AlignmentFlag.AlignCenter, label)

    def _draw_link(self, painter: QPainter, fm: QFontMetrics, rect: QRect, it: MenuLink) -> None:
        cond = bool(it.cond)
        pen = QPen(QColor(80, 110, 70), 2 if cond else 1)
        if cond:
            pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(QColor(220, 240, 215))
        painter.drawRoundedRect(rect, 6, 6)
        painter.setPen(QColor(25, 50, 30))
        txt = f"> {it.target}"
        painter.drawText(rect.adjusted(4, 4, -4, -4), Qt.AlignmentFlag.AlignCenter, txt)
        p1 = QPoint(rect.left() + 10, rect.center().y())
        p2 = QPoint(rect.right() - 14, rect.center().y())
        painter.drawLine(p1, p2)
        painter.drawLine(p2, QPoint(p2.x() - 5, p2.y() - 4))
        painter.drawLine(p2, QPoint(p2.x() - 5, p2.y() + 4))
