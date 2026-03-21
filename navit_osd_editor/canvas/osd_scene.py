"""Graphics scene for the Navit OSD canvas."""

from __future__ import annotations

from PyQt6.QtCore import QLineF, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QGraphicsScene

from navit_osd_editor.canvas.osd_item import OsdGraphicsItem
from navit_osd_editor.core.screen_model import ScreenModel
from navit_osd_editor.model.osd_collection import OsdCollection
from navit_osd_editor.model.osd_element import OsdElement
from navit_osd_editor.model.undo_stack import UndoStack


def _osd_configuration_bits(osd: OsdElement) -> int | None:
    raw = osd.attrs.get("osd_configuration") or osd.element.get("osd_configuration")
    if raw is None or str(raw).strip() == "":
        return None
    try:
        return int(str(raw).strip(), 0)
    except ValueError:
        return None


class OsdScene(QGraphicsScene):
    """Scene containing all OSD graphics items for one configuration."""

    selection_changed = pyqtSignal(object)

    def __init__(
        self,
        screen: ScreenModel,
        collection: OsdCollection,
        undo_stack: UndoStack,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._screen = screen
        self._collection = collection
        self._undo = undo_stack
        self._grid_enabled = False
        self._grid_size = 10
        self._osd_cfg_preview = 0xFFFFFFFF
        self._items: dict[str, OsdGraphicsItem] = {}
        self._multi_drag: (
            tuple[list[OsdGraphicsItem], dict[int, QRectF], QPointF, OsdGraphicsItem] | None
        ) = None
        self.setSceneRect(QRectF(0, 0, float(screen.canvas_width), float(screen.canvas_height)))
        self.selectionChanged.connect(self._emit_selection)
        self._collection.element_added.connect(self._on_element_added)
        self._collection.element_removed.connect(self._on_element_removed)
        for osd in self._collection:
            self._create_item(osd)

    @property
    def screen_model(self) -> ScreenModel:
        return self._screen

    @property
    def collection(self) -> OsdCollection:
        return self._collection

    @property
    def grid_enabled(self) -> bool:
        return self._grid_enabled

    @property
    def grid_size(self) -> int:
        return self._grid_size

    def set_screen_model(self, screen: ScreenModel) -> None:
        self._screen = screen
        self.setSceneRect(QRectF(0, 0, float(screen.canvas_width), float(screen.canvas_height)))
        for it in self._items.values():
            it.sync_from_osd()
        self.update()
        self._emit_selection()

    def set_grid_enabled(self, on: bool) -> None:
        self._grid_enabled = on
        self.update()

    def set_grid_size(self, size: int) -> None:
        self._grid_size = max(2, size)
        self.update()

    def set_osd_configuration(self, mask: int) -> None:
        self._osd_cfg_preview = int(mask) & 0xFFFFFFFF
        for it in self._items.values():
            self._apply_mask_visibility(it)

    def _apply_mask_visibility(self, item: OsdGraphicsItem) -> None:
        bits = _osd_configuration_bits(item.osd_element)
        if bits is None:
            item.setVisible(True)
        elif bits == 0:
            item.setVisible(True)
        else:
            item.setVisible((self._osd_cfg_preview & bits) != 0)

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        painter.fillRect(rect, QColor(250, 250, 252))
        sr = self.sceneRect()
        painter.setPen(QPen(QColor(40, 40, 55), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(sr)

        if self._grid_enabled and self._grid_size >= 2:
            g = float(self._grid_size)
            painter.setPen(QPen(QColor(210, 210, 220), 1, Qt.PenStyle.DotLine))
            x = float(int(rect.left() / g) * g)
            while x <= rect.right():
                painter.drawLine(QLineF(x, rect.top(), x, rect.bottom()))
                x += g
            y = float(int(rect.top() / g) * g)
            while y <= rect.bottom():
                painter.drawLine(QLineF(rect.left(), y, rect.right(), y))
                y += g

    def _create_item(self, osd: OsdElement) -> OsdGraphicsItem:
        it = OsdGraphicsItem(osd, self._screen, self._undo)
        self.addItem(it)
        self._items[osd.stable_id] = it
        self._apply_mask_visibility(it)
        return it

    def _on_element_added(self, osd: object) -> None:
        if isinstance(osd, OsdElement):
            self._create_item(osd)

    def _on_element_removed(self, stable_id: str) -> None:
        it = self._items.pop(stable_id, None)
        if it is not None:
            self.removeItem(it)

    def _emit_selection(self) -> None:
        sel = [i for i in self.selectedItems() if isinstance(i, OsdGraphicsItem)]
        if len(sel) != 1:
            self.selection_changed.emit(None)
        else:
            self.selection_changed.emit(sel[0].osd_element)

    def refresh_all_items(self) -> None:
        for it in self._items.values():
            it.sync_from_osd()

    def item_for_osd(self, osd: OsdElement) -> OsdGraphicsItem | None:
        return self._items.get(osd.stable_id)

    def begin_multi_drag(
        self,
        items: list[OsdGraphicsItem],
        scene_pos: QPointF,
        anchor: OsdGraphicsItem,
    ) -> None:
        origins = {id(it): QRectF(it._scene_rect()) for it in items}
        self._multi_drag = (list(items), origins, scene_pos, anchor)

    def clear_multi_drag(self) -> None:
        self._multi_drag = None

    def multi_drag_anchor(self) -> OsdGraphicsItem | None:
        return self._multi_drag[3] if self._multi_drag else None

    def itemsBoundingRect(self) -> QRectF:
        """Bounding rect of enabled OSD items (excludes disabled / ghost look); else scene rect."""
        r = QRectF()
        first = True
        for it in self._items.values():
            if it.osd_element.enabled is False:
                continue
            br = it.sceneBoundingRect()
            if first:
                r = br
                first = False
            else:
                r = r.united(br)
        if first:
            return self.sceneRect()
        return r
