"""QUndoCommand wrappers for OSD attribute and coordinate edits."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from lxml import etree
from PyQt6.QtGui import QUndoCommand, QUndoStack

from navit_osd_editor.core.coordinates import Coordinate
from navit_osd_editor.core.osd_types import default_size_for_type
from navit_osd_editor.model.menu_model import MenuItem, MenuModel, MenuScreen
from navit_osd_editor.model.osd_collection import OsdCollection
from navit_osd_editor.model.osd_element import OsdElement

if TYPE_CHECKING:
    from navit_osd_editor.xmlio.document import LoadedConfig

CoordField = Literal["x", "y", "w", "h"]


class SetAttributeCommand(QUndoCommand):
    """Sets one XML attribute on the backing element and refreshes the model."""

    def __init__(self, osd: OsdElement, name: str, new_value: str | None, description: str = "") -> None:
        super().__init__(description or f"set attribute {name}")
        self._osd = osd
        self._name = name
        self._old = osd.element.get(name)
        self._new = new_value

    def undo(self) -> None:
        self._apply(self._old)

    def redo(self) -> None:
        self._apply(self._new)

    def _apply(self, value: str | None) -> None:
        if self._name in ("x", "y", "w", "h"):
            raise ValueError("use SetCoordinateCommand for coordinate attributes")
        el = self._osd.element
        if value is None:
            el.attrib.pop(self._name, None)
        else:
            el.set(self._name, value)
        self._osd.reload_fields_from_element()


class SetCoordinateCommand(QUndoCommand):
    """Updates one coordinate field on :class:`OsdElement` and writes XML."""

    def __init__(
        self,
        osd: OsdElement,
        field: CoordField,
        new_value: Coordinate | None,
        description: str = "",
    ) -> None:
        super().__init__(description or f"set {field}")
        self._osd = osd
        self._field = field
        self._old: Coordinate | None = getattr(osd, field)
        self._new = new_value

    def undo(self) -> None:
        setattr(self._osd, self._field, self._old)
        self._osd.to_element()

    def redo(self) -> None:
        setattr(self._osd, self._field, self._new)
        self._osd.to_element()


class AddElementCommand(QUndoCommand):
    """Insert a new ``<osd>`` into the config tree and register it in the collection."""

    def __init__(
        self,
        collection: OsdCollection,
        config: LoadedConfig,
        osd_type: str,
        description: str = "",
    ) -> None:
        super().__init__(description or f"add {osd_type}")
        self._collection = collection
        self._config = config
        self._osd_type = osd_type
        self._el: etree._Element | None = None
        self._wrapper: OsdElement | None = None
        self._parent: etree._Element | None = None
        self._insert_index = 0
        self._prov_path: Path | None = None

    def redo(self) -> None:
        cfg = self._config
        if self._el is None:
            parent, idx, prov = cfg.new_osd_insertion_point()
            dw, dh = default_size_for_type(self._osd_type)
            el = etree.Element("osd")
            el.set("type", self._osd_type)
            el.set("x", "0")
            el.set("y", "0")
            el.set("w", str(dw))
            el.set("h", str(dh))
            el.set("enabled", "yes")
            parent.insert(idx, el)
            cfg.provenance[el] = prov
            self._parent = parent
            self._insert_index = idx
            self._prov_path = prov
            self._el = el
            self._wrapper = OsdElement.from_element(el, prov)
            self._collection.add(self._wrapper)
        else:
            assert self._parent is not None and self._wrapper is not None and self._prov_path is not None
            self._parent.insert(self._insert_index, self._el)
            cfg.provenance[self._el] = self._prov_path
            self._collection.add(self._wrapper)

    def undo(self) -> None:
        if self._el is None or self._wrapper is None or self._parent is None:
            return
        sid = self._wrapper.stable_id
        self._collection.remove(sid)
        self._parent.remove(self._el)
        self._config.provenance.pop(self._el, None)


class ReorderItemsCommand(QUndoCommand):
    """Reorder ``MenuItem`` rows within one screen."""

    def __init__(
        self,
        model: MenuModel,
        screen_name: str,
        old_order: list[MenuItem],
        new_order: list[MenuItem],
        description: str = "",
        on_changed: object | None = None,
    ) -> None:
        super().__init__(description or "reorder menu items")
        self._model = model
        self._screen_name = screen_name
        self._old = list(old_order)
        self._new = list(new_order)
        self._on_changed = on_changed

    def _apply(self, order: list[MenuItem]) -> None:
        sc = self._model.get(self._screen_name)
        if sc is None:
            return
        sc.items = list(order)
        sc.dirty = True
        if callable(self._on_changed):
            self._on_changed()

    def undo(self) -> None:
        self._apply(self._old)

    def redo(self) -> None:
        self._apply(self._new)


class AddScreenCommand(QUndoCommand):
    """Append a new :class:`~navit_osd_editor.model.menu_model.MenuScreen`."""

    def __init__(
        self,
        model: MenuModel,
        screen: MenuScreen,
        description: str = "",
        on_changed: object | None = None,
    ) -> None:
        super().__init__(description or f"add screen {screen.name!r}")
        self._model = model
        self._screen = screen
        self._on_changed = on_changed

    def undo(self) -> None:
        if self._screen.name in self._model.screens:
            self._model.remove_screen(self._screen.name)
        if callable(self._on_changed):
            self._on_changed()

    def redo(self) -> None:
        if self._screen.name not in self._model.screens:
            self._screen.dirty = True
            self._model.add_screen(self._screen)
        if callable(self._on_changed):
            self._on_changed()


class DeleteItemCommand(QUndoCommand):
    """Remove one menu item from a screen at a known index."""

    def __init__(
        self,
        model: MenuModel,
        screen_name: str,
        index: int,
        item: MenuItem,
        description: str = "",
        on_changed: object | None = None,
    ) -> None:
        super().__init__(description or "delete menu item")
        self._model = model
        self._screen_name = screen_name
        self._index = index
        self._item = item
        self._on_changed = on_changed

    def undo(self) -> None:
        sc = self._model.get(self._screen_name)
        if sc is None:
            return
        i = min(self._index, len(sc.items))
        sc.items.insert(i, self._item)
        sc.dirty = True
        if callable(self._on_changed):
            self._on_changed()

    def redo(self) -> None:
        sc = self._model.get(self._screen_name)
        if sc is None:
            return
        try:
            j = sc.items.index(self._item)
        except ValueError:
            return
        sc.items.pop(j)
        sc.dirty = True
        if callable(self._on_changed):
            self._on_changed()


class AddMenuItemCommand(QUndoCommand):
    """Insert a new :class:`~navit_osd_editor.model.menu_model.MenuItem` on a screen."""

    def __init__(
        self,
        model: MenuModel,
        screen_name: str,
        index: int,
        item: MenuItem,
        description: str = "",
        on_changed: object | None = None,
    ) -> None:
        super().__init__(description or "add menu item")
        self._model = model
        self._screen_name = screen_name
        self._index = index
        self._item = item
        self._on_changed = on_changed

    def undo(self) -> None:
        sc = self._model.get(self._screen_name)
        if sc is None:
            return
        try:
            sc.items.remove(self._item)
        except ValueError:
            return
        sc.dirty = True
        if callable(self._on_changed):
            self._on_changed()

    def redo(self) -> None:
        sc = self._model.get(self._screen_name)
        if sc is None:
            return
        i = self._index
        if i < 0 or i > len(sc.items):
            i = len(sc.items)
        sc.items.insert(i, self._item)
        sc.dirty = True
        if callable(self._on_changed):
            self._on_changed()


class DeleteScreenCommand(QUndoCommand):
    """Remove a screen and restore it on undo (including ordered position)."""

    def __init__(
        self,
        model: MenuModel,
        screen_name: str,
        description: str = "",
        on_changed: object | None = None,
    ) -> None:
        super().__init__(description or f"delete screen {screen_name!r}")
        self._model = model
        self._name = screen_name
        sc = model.get(screen_name)
        if sc is None:
            raise ValueError(screen_name)
        self._snap = copy.deepcopy(sc)
        self._order_keys = list(model.screen_order())
        self._idx = self._order_keys.index(screen_name)
        self._on_changed = on_changed

    def undo(self) -> None:
        self._model.insert_screen_at(self._idx, self._snap)
        if callable(self._on_changed):
            self._on_changed()

    def redo(self) -> None:
        if self._name in self._model.screens:
            self._model.remove_screen(self._name)
        if callable(self._on_changed):
            self._on_changed()


class EditItemCommand(QUndoCommand):
    """Replace a menu item (e.g. onclick / cond edits)."""

    def __init__(
        self,
        model: MenuModel,
        screen_name: str,
        index: int,
        old_item: MenuItem,
        new_item: MenuItem,
        description: str = "",
        on_changed: object | None = None,
    ) -> None:
        super().__init__(description or "edit menu item")
        self._model = model
        self._screen_name = screen_name
        self._index = index
        self._old = old_item
        self._new = new_item
        self._on_changed = on_changed

    def _set(self, item: MenuItem) -> None:
        sc = self._model.get(self._screen_name)
        if sc is None or self._index >= len(sc.items):
            return
        sc.items[self._index] = item
        sc.dirty = True
        if callable(self._on_changed):
            self._on_changed()

    def undo(self) -> None:
        self._set(self._old)

    def redo(self) -> None:
        self._set(self._new)


class ReplaceCollectionCommand(QUndoCommand):
    """Swap the live :class:`OsdCollection` contents from element snapshots."""

    def __init__(
        self,
        collection: OsdCollection,
        old_snap: list[tuple[Path, etree._Element]],
        new_snap: list[tuple[Path, etree._Element]],
        description: str = "",
        on_changed: object | None = None,
    ) -> None:
        super().__init__(description or "replace OSD collection")
        self._collection = collection
        self._old = old_snap
        self._new = new_snap
        self._on_changed = on_changed

    def undo(self) -> None:
        self._collection.load_snapshot(self._old)
        if callable(self._on_changed):
            self._on_changed()

    def redo(self) -> None:
        self._collection.load_snapshot(self._new)
        if callable(self._on_changed):
            self._on_changed()


class UndoStack:
    """Thin wrapper around :class:`QUndoStack`."""

    def __init__(self) -> None:
        self._stack = QUndoStack()

    def push(self, cmd: QUndoCommand) -> None:
        self._stack.push(cmd)

    def undo(self) -> None:
        self._stack.undo()

    def redo(self) -> None:
        self._stack.redo()

    def clear(self) -> None:
        self._stack.clear()

    def set_clean(self) -> None:
        self._stack.setClean()

    def is_clean(self) -> bool:
        return self._stack.isClean()

    def qt_stack(self) -> QUndoStack:
        return self._stack
