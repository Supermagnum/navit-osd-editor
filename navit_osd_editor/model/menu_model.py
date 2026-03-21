"""
Internal GUI menu model: named screens and ordered menu items.

Structure follows ``gui_internal_html.c`` (tag set and nesting), not full HTML.
"""

from __future__ import annotations

import copy
import re
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

_NAVIT_ONCLICK_CMD_RE = re.compile(r"navit\.([a-zA-Z_][a-zA-Z0-9_]*)\s*\(", re.IGNORECASE)

RUNTIME_DIALOGS_GROUP = "[Runtime Dialogs]"

ScreenType = Literal["static", "runtime_dialog", "placeholder", "orphaned"] | None


def onclick_navit_command_name(onclick: str | None) -> str | None:
    if not onclick:
        return None
    m = _NAVIT_ONCLICK_CMD_RE.search(onclick.strip())
    return m.group(1) if m else None


@dataclass
class MenuLink:
    """``<a href='#target'>`` with nested ``<img>`` and label text."""

    target: str
    img_src: str | None = None
    img_onclick: str | None = None
    img_size: str | None = None
    img_class: str | None = None
    label: str = ""
    cond: str | None = None
    script: str | None = None
    refresh_cond: str | None = None


@dataclass
class MenuButton:
    """Plain ``<img>`` menu entry."""

    src: str
    onclick: str | None = None
    size: str | None = None
    class_attr: str | None = None
    label: str = ""
    cond: str | None = None
    script: str | None = None


@dataclass
class MenuFormButton:
    """``<input type='image'>`` inside a form."""

    src: str
    onclick: str | None = None
    size: str | None = None
    class_attr: str | None = None
    name: str | None = None
    label: str = ""
    cond: str | None = None
    script: str | None = None
    form_onsubmit: str | None = None


MenuItem = MenuLink | MenuButton | MenuFormButton


@dataclass
class MenuScreen:
    """One named anchor (``<a name='...'>``) and its ordered items."""

    name: str
    title: str = ""
    items: list[MenuItem] = field(default_factory=list)
    dirty: bool = False
    onclick: str | None = None
    refresh_cond: str | None = None
    cond: str | None = None
    source_file: Path | None = None
    screen_type: ScreenType = "static"


class MenuModel:
    """Ordered map of screens plus navigation helpers."""

    def __init__(self) -> None:
        self._screens: OrderedDict[str, MenuScreen] = OrderedDict()
        self.root_screen_name: str | None = None

    @property
    def screens(self) -> OrderedDict[str, MenuScreen]:
        return self._screens

    def screen_order(self) -> list[str]:
        return list(self._screens.keys())

    def get(self, name: str) -> MenuScreen | None:
        return self._screens.get(name)

    def add_screen(self, screen: MenuScreen, *, as_first: bool = False) -> None:
        if screen.name in self._screens:
            raise ValueError(f"duplicate screen: {screen.name!r}")
        self._screens[screen.name] = screen
        if as_first:
            self._screens.move_to_end(screen.name, last=False)
        if self.root_screen_name is None:
            self.root_screen_name = screen.name

    def insert_screen_at(self, index: int, screen: MenuScreen) -> None:
        if screen.name in self._screens:
            raise ValueError(f"duplicate screen: {screen.name!r}")
        items = list(self._screens.items())
        items.insert(max(0, min(index, len(items))), (screen.name, screen))
        self._screens.clear()
        for k, v in items:
            self._screens[k] = v
        if self.root_screen_name is None:
            self.root_screen_name = screen.name

    def remove_screen(self, name: str) -> MenuScreen:
        s = self._screens.pop(name)
        if self.root_screen_name == name:
            self.root_screen_name = next(iter(self._screens), None)
        return s

    def screens_reachable_from(self, name: str) -> set[str]:
        seen: set[str] = set()
        stack = [name]
        while stack:
            n = stack.pop()
            if n in seen or n not in self._screens:
                continue
            seen.add(n)
            for it in self._screens[n].items:
                if isinstance(it, MenuLink):
                    t = it.target.strip()
                    if t and t not in seen:
                        stack.append(t)
        return seen

    def to_cdata(self) -> str:
        from navit_osd_editor.menu.html_menu_writer import MenuHtmlWriter

        return MenuHtmlWriter().serialize(self)

    @classmethod
    def parse_cdata(cls, cdata: str) -> MenuModel:
        from navit_osd_editor.menu.html_menu_parser import MenuHtmlParser

        return MenuHtmlParser().parse(cdata)

    def clone(self) -> MenuModel:
        m = MenuModel()
        m.root_screen_name = self.root_screen_name
        for name, sc in self._screens.items():
            m._screens[name] = MenuScreen(
                name=sc.name,
                title=sc.title,
                items=copy.deepcopy(sc.items),
                dirty=sc.dirty,
                onclick=sc.onclick,
                refresh_cond=sc.refresh_cond,
                cond=sc.cond,
                source_file=sc.source_file,
                screen_type=sc.screen_type,
            )
        return m

    def runtime_dialog_screens(self) -> list[MenuScreen]:
        return [sc for sc in self._screens.values() if sc.screen_type == "runtime_dialog"]

    def merge_runtime_dialogs(self, dialogs: list[Any]) -> MenuModel:
        """Insert runtime dialog screens from descriptors; link from parent or ``[Runtime Dialogs]``."""
        from navit_osd_editor.plugins.descriptor_loader import _menu_item_from_descriptor

        if not dialogs:
            return self.clone()
        m = self.clone()
        unmatched: list[Any] = []
        for d in dialogs:
            trigger = (d.get("trigger_command") or "").strip()
            dialog_name = (d.get("dialog_name") or "").strip()
            title = (d.get("title") or "").strip()
            if not dialog_name or not trigger or not title:
                continue
            if dialog_name in m.screens:
                continue
            parent = find_parent_screen_for_navit_trigger(m, trigger)
            items = [_menu_item_from_descriptor(x) for x in d.get("items") or []]
            sc = MenuScreen(
                name=dialog_name,
                title=title,
                items=list(items),
                dirty=True,
                screen_type="runtime_dialog",
            )
            if parent:
                m.add_screen(sc)
                _ensure_link_to_screen(m, parent, dialog_name)
            else:
                unmatched.append(d)
        if unmatched:
            if RUNTIME_DIALOGS_GROUP not in m.screens:
                grp = MenuScreen(
                    name=RUNTIME_DIALOGS_GROUP,
                    title=RUNTIME_DIALOGS_GROUP,
                    items=[],
                    dirty=True,
                    screen_type="static",
                )
                m.add_screen(grp)
            for d in unmatched:
                dn = (d.get("dialog_name") or "").strip()
                if not dn or dn in m.screens:
                    continue
                tit = (d.get("title") or dn).strip()
                items = [_menu_item_from_descriptor(x) for x in d.get("items") or []]
                sc = MenuScreen(
                    name=dn,
                    title=tit,
                    items=list(items),
                    dirty=True,
                    screen_type="runtime_dialog",
                )
                m.add_screen(sc)
                _ensure_link_to_screen(m, RUNTIME_DIALOGS_GROUP, dn)
        return m


def find_parent_screen_for_navit_trigger(model: MenuModel, trigger: str) -> str | None:
    t = trigger.strip()
    if not t:
        return None
    tl = t.lower()
    for screen_name, sc in model.screens.items():
        for it in sc.items:
            if not isinstance(it, (MenuButton, MenuFormButton)):
                continue
            cmd = onclick_navit_command_name(it.onclick)
            if cmd and cmd.lower() == tl:
                return screen_name
    return None


def _ensure_link_to_screen(model: MenuModel, parent_screen: str, target_screen: str) -> None:
    src = model.get(parent_screen)
    if src is None:
        return
    tgt = target_screen.strip()
    if any(isinstance(x, MenuLink) and x.target.strip() == tgt for x in src.items):
        return
    src.items.append(
        MenuLink(
            target=tgt,
            img_src="gui_forward",
            img_onclick=f'menu("#{tgt}")',
            label=tgt,
        )
    )
    src.dirty = True


def menu_item_kind(item: MenuItem) -> Literal["link", "button", "form_button"]:
    if isinstance(item, MenuLink):
        return "link"
    if isinstance(item, MenuFormButton):
        return "form_button"
    return "button"
