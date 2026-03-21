"""Graphics view with drag-and-drop from the OSD type palette."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QPointF, Qt, pyqtSignal
from PyQt6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent, QWheelEvent
from PyQt6.QtWidgets import QGraphicsView

from navit_osd_editor.canvas.palette_widget import MIME_OSD_TYPE


class EditorGraphicsView(QGraphicsView):
    """
    Graphics view with zoom, fit-to-scene, and palette drag-and-drop.

    Emits ``cursor_scene_pos`` with scene coordinates for the status bar.
    """

    cursor_scene_pos = pyqtSignal(QPointF)

    def __init__(
        self,
        drop_callback: Callable[[str], None],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._drop_cb = drop_callback
        self.setAcceptDrops(True)
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setMouseTracking(True)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasFormat(MIME_OSD_TYPE):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        if event.mimeData().hasFormat(MIME_OSD_TYPE):
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        if event.mimeData().hasFormat(MIME_OSD_TYPE):
            raw = bytes(event.mimeData().data(MIME_OSD_TYPE)).decode("utf-8")
            self._drop_cb(raw)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)

    def mouseMoveEvent(self, event) -> None:
        sp = self.mapToScene(event.pos())
        self.cursor_scene_pos.emit(QPointF(sp))
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self.cursor_scene_pos.emit(QPointF(float("nan"), float("nan")))
        super().leaveEvent(event)

    def zoom_in(self) -> None:
        s = self.transform().m11() * 1.25
        if s > 10.0:
            return
        self.scale(1.25, 1.25)

    def zoom_out(self) -> None:
        s = self.transform().m11() / 1.25
        if s < 0.1:
            return
        self.scale(1.0 / 1.25, 1.0 / 1.25)

    def reset_zoom(self) -> None:
        """1:1 scene units to view pixels (no scale transform)."""
        self.resetTransform()

    def wheelEvent(self, event: QWheelEvent) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta > 0:
                self.zoom_in()
            elif delta < 0:
                self.zoom_out()
            event.accept()
            return
        super().wheelEvent(event)

    def fit_scene_content(self) -> None:
        sc = self.scene()
        if sc is None:
            return
        self.resetTransform()
        from navit_osd_editor.canvas.osd_scene import OsdScene

        if isinstance(sc, OsdScene):
            r = sc.itemsBoundingRect()
        else:
            r = sc.itemsBoundingRect()
        if r.isEmpty():
            r = sc.sceneRect()
        self.fitInView(r, Qt.AspectRatioMode.KeepAspectRatio)
