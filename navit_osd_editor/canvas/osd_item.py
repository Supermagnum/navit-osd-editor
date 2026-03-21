"""Interactive graphics item for one OSD element (see ``OsdElement``)."""

from __future__ import annotations

from enum import IntEnum
from typing import TYPE_CHECKING

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QCursor, QFont, QFontMetrics, QPainter, QPen
from PyQt6.QtWidgets import QGraphicsObject, QStyleOptionGraphicsItem, QWidget

from navit_osd_editor.core.coordinates import (
    Coordinate,
    resolve_to_pixels,
    scene_edge_to_coordinate,
    scene_size_to_coordinate,
    snap_to_grid,
)
from navit_osd_editor.core.osd_types import fill_rgb_for_type, supports_explicit_wh
from navit_osd_editor.core.screen_model import ScreenModel
from navit_osd_editor.model.osd_element import OsdElement
from navit_osd_editor.model.undo_stack import SetCoordinateCommand, UndoStack

if TYPE_CHECKING:
    from navit_osd_editor.canvas.osd_scene import OsdScene

HANDLE = 6.0
MIN_SIZE = 4.0


class Handle(IntEnum):
    NONE = 0
    BODY = 1
    TOP_LEFT = 2
    TOP = 3
    TOP_RIGHT = 4
    RIGHT = 5
    BOTTOM_RIGHT = 6
    BOTTOM = 7
    BOTTOM_LEFT = 8
    LEFT = 9


def _pixel_dim(coord: Coordinate | None, screen_axis: int, default: int) -> int:
    if coord is None:
        return default
    return max(int(MIN_SIZE), resolve_to_pixels(coord, screen_axis))


class OsdGraphicsItem(QGraphicsObject):
    """Rectangle with optional resize handles; commits moves through ``UndoStack``."""

    geometry_committed = pyqtSignal()

    def __init__(
        self,
        osd: OsdElement,
        screen: ScreenModel,
        undo_stack: UndoStack,
        parent: QGraphicsObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._osd = osd
        self._screen = screen
        self._undo = undo_stack
        self._handle = Handle.NONE
        self._drag_start_scene: QPointF | None = None
        self._orig_scene_rect: QRectF | None = None
        self._live_rect: QRectF | None = None
        self.setFlags(
            self.GraphicsItemFlag.ItemIsSelectable
            | self.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setAcceptHoverEvents(True)
        self.sync_from_osd()

    @property
    def osd_element(self) -> OsdElement:
        return self._osd

    def osd_scene(self) -> OsdScene | None:
        s = self.scene()
        if s is None:
            return None
        from navit_osd_editor.canvas.osd_scene import OsdScene

        return s if isinstance(s, OsdScene) else None

    def _scene_rect(self) -> QRectF:
        if self._live_rect is not None:
            return self._live_rect
        cw, ch = self._screen.canvas_width, self._screen.canvas_height
        x = resolve_to_pixels(self._osd.x or Coordinate(kind="px", value=0.0), cw)
        y = resolve_to_pixels(self._osd.y or Coordinate(kind="px", value=0.0), ch)
        w = _pixel_dim(self._osd.w, cw, 32)
        h = _pixel_dim(self._osd.h, ch, 32)
        return QRectF(float(x), float(y), float(w), float(h))

    def sync_from_osd(self) -> None:
        self._live_rect = None
        r = self._scene_rect()
        self.prepareGeometryChange()
        self.setPos(r.topLeft())
        self.update()
        self._apply_enabled_look()

    def _apply_enabled_look(self) -> None:
        en = self._osd.enabled
        if en is False:
            self.setOpacity(0.35)
        else:
            self.setOpacity(1.0)

    def boundingRect(self) -> QRectF:
        r = self._scene_rect().translated(-self.pos())
        if self.isSelected() and supports_explicit_wh(self._osd.osd_type):
            pad = HANDLE / 2 + 2
            r = r.adjusted(-pad, -pad, pad, pad)
        return r

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        r = self._scene_rect().translated(-self.pos())
        rr, gg, bb = fill_rgb_for_type(self._osd.osd_type)
        fill = QColor(rr, gg, bb, 210)
        painter.setPen(QPen(QColor(40, 40, 40), 1))
        painter.setBrush(QBrush(fill))
        painter.drawRect(r)

        line1 = self._osd.osd_type or "osd"
        lbl = self._osd.attrs.get("label") or self._osd.element.get("label")
        src = self._osd.attrs.get("src") or self._osd.element.get("src")
        subtitle = (lbl or src or "").strip()
        margin = 4
        w_avail = max(1, int(r.width()) - 2 * margin)
        painter.setPen(QPen(QColor(20, 20, 20)))
        f_main = QFont(painter.font())
        f_main.setPointSize(9)
        painter.setFont(f_main)
        fm = QFontMetrics(f_main)
        el1 = fm.elidedText(line1, Qt.TextElideMode.ElideRight, w_avail)
        painter.drawText(
            r.adjusted(margin, margin, -margin, -margin),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
            el1,
        )
        if subtitle:
            f_sub = QFont(f_main)
            f_sub.setPointSize(7)
            painter.setFont(f_sub)
            fm2 = QFontMetrics(f_sub)
            y2 = float(margin + fm.height())
            el2 = fm2.elidedText(subtitle, Qt.TextElideMode.ElideRight, w_avail)
            sub_rect = QRectF(r.left() + margin, r.top() + y2, r.width() - 2 * margin, r.height())
            painter.drawText(sub_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, el2)

        neg_x = self._osd.x is not None and self._osd.x.negative_anchor
        neg_y = self._osd.y is not None and self._osd.y.negative_anchor
        if neg_x or neg_y:
            painter.setBrush(QBrush(QColor(255, 200, 60)))
            painter.setPen(Qt.PenStyle.NoPen)
            tri = HANDLE
            if neg_x and neg_y:
                painter.drawPolygon(
                    [
                        r.bottomRight(),
                        QPointF(r.right() - tri, r.bottom()),
                        QPointF(r.right(), r.bottom() - tri),
                    ]
                )
            elif neg_x:
                cy = r.center().y()
                painter.drawPolygon(
                    [
                        QPointF(r.right(), cy - tri / 2),
                        QPointF(r.right() - tri, cy),
                        QPointF(r.right(), cy + tri / 2),
                    ]
                )
            else:
                cx = r.center().x()
                painter.drawPolygon(
                    [
                        QPointF(cx - tri / 2, r.bottom()),
                        QPointF(cx, r.bottom() - tri),
                        QPointF(cx + tri / 2, r.bottom()),
                    ]
                )

        if self.isSelected() and supports_explicit_wh(self._osd.osd_type):
            hs = HANDLE
            centers = [
                r.topLeft(),
                QPointF(r.center().x(), r.top()),
                r.topRight(),
                QPointF(r.right(), r.center().y()),
                r.bottomRight(),
                QPointF(r.center().x(), r.bottom()),
                r.bottomLeft(),
                QPointF(r.left(), r.center().y()),
            ]
            painter.setBrush(QBrush(QColor(255, 255, 255)))
            painter.setPen(QPen(QColor(60, 60, 60), 1))
            for c in centers:
                painter.drawRect(QRectF(c.x() - hs / 2, c.y() - hs / 2, hs, hs))

    def _hit_handle(self, local_pos: QPointF) -> Handle:
        if not self.isSelected() or not supports_explicit_wh(self._osd.osd_type):
            return Handle.BODY if self._scene_rect().translated(-self.pos()).contains(local_pos) else Handle.NONE
        r = self._scene_rect().translated(-self.pos())
        hs = HANDLE / 2 + 1
        zones: list[tuple[QRectF, Handle]] = [
            (QRectF(r.left() - hs, r.top() - hs, 2 * hs, 2 * hs), Handle.TOP_LEFT),
            (QRectF(r.center().x() - hs, r.top() - hs, 2 * hs, 2 * hs), Handle.TOP),
            (QRectF(r.right() - hs, r.top() - hs, 2 * hs, 2 * hs), Handle.TOP_RIGHT),
            (QRectF(r.right() - hs, r.center().y() - hs, 2 * hs, 2 * hs), Handle.RIGHT),
            (QRectF(r.right() - hs, r.bottom() - hs, 2 * hs, 2 * hs), Handle.BOTTOM_RIGHT),
            (QRectF(r.center().x() - hs, r.bottom() - hs, 2 * hs, 2 * hs), Handle.BOTTOM),
            (QRectF(r.left() - hs, r.bottom() - hs, 2 * hs, 2 * hs), Handle.BOTTOM_LEFT),
            (QRectF(r.left() - hs, r.center().y() - hs, 2 * hs, 2 * hs), Handle.LEFT),
        ]
        for rect, h in zones:
            if rect.contains(local_pos):
                return h
        return Handle.BODY if r.contains(local_pos) else Handle.NONE

    def hoverMoveEvent(self, event) -> None:
        h = self._hit_handle(event.pos())
        cursors = {
            Handle.TOP_LEFT: Qt.CursorShape.SizeFDiagCursor,
            Handle.TOP_RIGHT: Qt.CursorShape.SizeBDiagCursor,
            Handle.BOTTOM_RIGHT: Qt.CursorShape.SizeFDiagCursor,
            Handle.BOTTOM_LEFT: Qt.CursorShape.SizeBDiagCursor,
            Handle.TOP: Qt.CursorShape.SizeVerCursor,
            Handle.BOTTOM: Qt.CursorShape.SizeVerCursor,
            Handle.LEFT: Qt.CursorShape.SizeHorCursor,
            Handle.RIGHT: Qt.CursorShape.SizeHorCursor,
            Handle.BODY: Qt.CursorShape.OpenHandCursor,
        }
        self.setCursor(cursors.get(h, Qt.CursorShape.ArrowCursor))
        super().hoverMoveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        self._handle = self._hit_handle(event.pos())
        super().mousePressEvent(event)
        self._drag_start_scene = event.scenePos()
        self._orig_scene_rect = self._scene_rect()
        self._live_rect = QRectF(self._orig_scene_rect)
        sc = self.osd_scene()
        if sc is not None and self._handle == Handle.BODY:
            sels = [x for x in sc.selectedItems() if isinstance(x, OsdGraphicsItem)]
            if len(sels) > 1 and self in sels:
                sc.begin_multi_drag(sels, event.scenePos(), self)
        if self._handle == Handle.BODY:
            self.setCursor(QCursor(Qt.CursorShape.ClosedHandCursor))

    def mouseMoveEvent(self, event) -> None:
        sc = self.osd_scene()
        if (
            sc is not None
            and sc._multi_drag is not None
            and sc.multi_drag_anchor() is self
            and self._handle == Handle.BODY
        ):
            items, origins, start_pos, _ = sc._multi_drag
            delta = event.scenePos() - start_pos
            cw, ch = self._screen.canvas_width, self._screen.canvas_height
            grid_on = sc.grid_enabled
            grid_sz = sc.grid_size

            def snap_mul(v: float) -> int:
                return snap_to_grid(v, grid_sz, grid_on)

            for it in items:
                oid = id(it)
                orig = origins[oid]
                nr = orig.translated(delta.x(), delta.y())
                nr = it._clamp_rect(nr, cw, ch)
                if grid_on and grid_sz >= 2:
                    nr = QRectF(
                        float(snap_mul(nr.left())),
                        float(snap_mul(nr.top())),
                        max(MIN_SIZE, float(snap_mul(nr.right()) - snap_mul(nr.left()))),
                        max(MIN_SIZE, float(snap_mul(nr.bottom()) - snap_mul(nr.top()))),
                    )
                it._live_rect = nr
                it.setPos(nr.topLeft())
                it.prepareGeometryChange()
                it.update()
            super().mouseMoveEvent(event)
            return

        if self._drag_start_scene is None or self._orig_scene_rect is None or self._live_rect is None:
            super().mouseMoveEvent(event)
            return
        delta = event.scenePos() - self._drag_start_scene
        r = QRectF(self._orig_scene_rect)
        grid_on = sc.grid_enabled if sc else False
        grid_sz = sc.grid_size if sc else 10
        cw, ch = self._screen.canvas_width, self._screen.canvas_height

        def snap(v: float) -> int:
            return snap_to_grid(v, grid_sz, grid_on)

        if self._handle == Handle.BODY:
            r.translate(delta.x(), delta.y())
            r.moveTo(snap(r.left()), snap(r.top()))
        else:
            dx, dy = delta.x(), delta.y()
            left, top, right, bottom = r.left(), r.top(), r.right(), r.bottom()
            h = self._handle
            if h in (Handle.TOP_LEFT, Handle.LEFT, Handle.BOTTOM_LEFT):
                left += dx
            if h in (Handle.TOP_LEFT, Handle.TOP, Handle.TOP_RIGHT):
                top += dy
            if h in (Handle.TOP_RIGHT, Handle.RIGHT, Handle.BOTTOM_RIGHT):
                right += dx
            if h in (Handle.BOTTOM_LEFT, Handle.BOTTOM, Handle.BOTTOM_RIGHT):
                bottom += dy
            r = QRectF(left, top, right - left, bottom - top).normalized()
            if r.width() < MIN_SIZE or r.height() < MIN_SIZE:
                r = QRectF(self._orig_scene_rect)
            if grid_on and grid_sz >= 2:
                r = QRectF(
                    float(snap(r.left())),
                    float(snap(r.top())),
                    max(MIN_SIZE, float(snap(r.right()) - snap(r.left()))),
                    max(MIN_SIZE, float(snap(r.bottom()) - snap(r.top()))),
                )

        r = self._clamp_rect(r, cw, ch)
        self._live_rect = r
        self.setPos(r.topLeft())
        self.prepareGeometryChange()
        self.update()
        super().mouseMoveEvent(event)

    def _clamp_rect(self, r: QRectF, cw: int, ch: int) -> QRectF:
        r = QRectF(r)
        if r.width() < MIN_SIZE:
            r.setWidth(MIN_SIZE)
        if r.height() < MIN_SIZE:
            r.setHeight(MIN_SIZE)
        r.moveLeft(max(0.0, min(r.left(), float(cw - r.width()))))
        r.moveTop(max(0.0, min(r.top(), float(ch - r.height()))))
        return r

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            super().mouseReleaseEvent(event)
            return
        sc = self.osd_scene()
        if sc is not None and sc._multi_drag is not None and sc.multi_drag_anchor() is self:
            items = sc._multi_drag[0]
            sc.clear_multi_drag()
            self._undo.qt_stack().beginMacro("move osd group")
            for it in items:
                if it._live_rect is not None:
                    it._commit_geometry(it._live_rect, use_inner_macro=False)
                it._live_rect = None
                it._drag_start_scene = None
                it._orig_scene_rect = None
                it._handle = Handle.NONE
                it.setCursor(QCursor(Qt.CursorShape.ArrowCursor))
            self._undo.qt_stack().endMacro()
            super().mouseReleaseEvent(event)
            return
        if self._live_rect is not None:
            self._commit_geometry(self._live_rect)
            self._live_rect = None
            self._drag_start_scene = None
            self._orig_scene_rect = None
            self._handle = Handle.NONE
            self.setCursor(QCursor(Qt.CursorShape.ArrowCursor))
        super().mouseReleaseEvent(event)

    def _commit_geometry(self, r: QRectF, *, use_inner_macro: bool = True) -> None:
        cw, ch = self._screen.canvas_width, self._screen.canvas_height
        left, top = int(round(r.left())), int(round(r.top()))
        wpx, hpx = int(round(r.width())), int(round(r.height()))
        new_x = scene_edge_to_coordinate(left, cw, self._osd.x)
        new_y = scene_edge_to_coordinate(top, ch, self._osd.y)
        new_w = scene_size_to_coordinate(wpx, cw, self._osd.w)
        new_h = scene_size_to_coordinate(hpx, ch, self._osd.h)

        ox, oy, ow, oh = self._osd.x, self._osd.y, self._osd.w, self._osd.h
        cmds: list[SetCoordinateCommand] = []
        if ox != new_x:
            cmds.append(SetCoordinateCommand(self._osd, "x", new_x))
        if oy != new_y:
            cmds.append(SetCoordinateCommand(self._osd, "y", new_y))
        if ow != new_w:
            cmds.append(SetCoordinateCommand(self._osd, "w", new_w))
        if oh != new_h:
            cmds.append(SetCoordinateCommand(self._osd, "h", new_h))
        if cmds:
            stack = self._undo.qt_stack()
            if use_inner_macro:
                stack.beginMacro("move osd")
            for c in cmds:
                self._undo.push(c)
            if use_inner_macro:
                stack.endMacro()
        self.sync_from_osd()
        self.geometry_committed.emit()

    def apply_scene_geometry_for_test(self, r: QRectF) -> None:
        """Test helper: commit geometry without mouse events."""
        r = self._clamp_rect(r, self._screen.canvas_width, self._screen.canvas_height)
        self._commit_geometry(r)
