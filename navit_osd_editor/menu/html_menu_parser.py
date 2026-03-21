"""
Build :class:`~navit_osd_editor.model.menu_model.MenuModel` from ``<gui>`` CDATA.

Uses :class:`html.parser.HTMLParser` (not lxml) so ``&`` in ``cond`` / ``onclick`` survives.
Tag handling mirrors ``gui_internal_html.c`` (``html_tag_map`` and ``text``/``p`` early return).
"""

from __future__ import annotations

import logging
import re
from html.parser import HTMLParser
from typing import Literal

from lxml import etree

from navit_osd_editor.model.menu_model import (
    MenuButton,
    MenuFormButton,
    MenuItem,
    MenuLink,
    MenuModel,
    MenuScreen,
)

logger = logging.getLogger(__name__)

_ALLOWED = frozenset({"a", "h1", "html", "img", "script", "form", "input", "div"})
_IGNORED = frozenset({"text", "p"})


def _attr(attrs: list[tuple[str, str | None]], name: str) -> str | None:
    for k, v in attrs:
        if k == name:
            return v
    return None


def _norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip())


class MenuHtmlParser(HTMLParser):
    """Parse Navit internal GUI HTML-like menu document."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)

    def reset(self) -> None:
        super().reset()
        self.model = MenuModel()
        self._stack: list[Literal["named"] | Literal["href"] | Literal["form"] | Literal["div"]] = []
        self._named_screen = None
        self._title_buf: list[str] = []
        self._title_open = False
        self._href_link = None
        self._sink: list[MenuItem] | None = None
        self._div_stack: list[list[MenuItem]] = []
        self._form_onsubmit = None
        self._script_target: MenuButton | MenuFormButton | MenuLink | None = None
        self._script_buf: list[str] = []
        self._in_script = False
        self._last_interactive: MenuButton | MenuFormButton | MenuLink | None = None

    def parse(self, cdata: str) -> MenuModel:
        self.reset()
        self.feed(cdata)
        self.close()
        for sc in self.model.screens.values():
            sc.title = _norm_ws(sc.title) if sc.title else sc.title
        return self.model

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_l = [(k.lower(), v) for k, v in attrs]
        if tag in _IGNORED:
            return
        if tag not in _ALLOWED:
            logger.debug("unknown menu HTML tag ignored: %s", tag)
            return

        if tag == "html":
            return

        if tag == "h1":
            self._close_title_if_needed()
            return

        if tag == "div":
            self._close_title_if_needed()
            if self._sink is None:
                logger.debug("div outside screen; ignored")
                return
            self._div_stack.append(self._sink)
            self._sink = []
            self._stack.append("div")
            return

        if tag == "form":
            self._close_title_if_needed()
            if self._sink is None:
                logger.debug("form outside screen; ignored")
                return
            self._form_onsubmit = _attr(attrs_l, "onsubmit")
            self._stack.append("form")
            return

        if tag == "a":
            name = _attr(attrs_l, "name")
            href = _attr(attrs_l, "href")
            if name:
                self._close_title_if_needed()
                self._start_named_anchor(
                    name,
                    onclick=_attr(attrs_l, "onclick"),
                    refresh_cond=_attr(attrs_l, "refresh_cond"),
                    cond=_attr(attrs_l, "cond"),
                )
                return
            if href and href.startswith("#"):
                self._close_title_if_needed()
                self._start_href_link(
                    href[1:],
                    cond=_attr(attrs_l, "cond"),
                    refresh_cond=_attr(attrs_l, "refresh_cond"),
                )
                return
            logger.debug("ignored <a> without name or #-href")
            return

        if tag == "img":
            self._close_title_if_needed()
            self._handle_img(attrs_l)
            return

        if tag == "input":
            self._close_title_if_needed()
            t = (_attr(attrs_l, "type") or "").lower()
            if t == "image":
                self._handle_input_image(attrs_l)
            return

        if tag == "script":
            self._in_script = True
            self._script_buf.clear()
            return

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_l = [(k.lower(), v) for k, v in attrs]
        if tag in _IGNORED:
            return
        if tag == "img":
            self._close_title_if_needed()
            self._handle_img(attrs_l)
            return
        if tag == "input":
            self._close_title_if_needed()
            t = (_attr(attrs_l, "type") or "").lower()
            if t == "image":
                self._handle_input_image(attrs_l)
            return

    def handle_endtag(self, tag: str) -> None:
        if tag in _IGNORED:
            return
        if tag == "script" and self._in_script:
            self._flush_script()
            return
        if tag == "div" and self._stack and self._stack[-1] == "div":
            self._stack.pop()
            inner = self._sink or []
            if self._div_stack:
                self._sink = self._div_stack.pop()
                self._sink.extend(inner)
            else:
                self._sink = None
            return
        if tag == "form" and self._stack and self._stack[-1] == "form":
            self._stack.pop()
            self._form_onsubmit = None
            return
        if tag == "a":
            if self._stack and self._stack[-1] == "href":
                self._stack.pop()
                if self._href_link and self._sink is not None:
                    self._href_link.label = _norm_ws(self._href_link.label)
                    self._sink.append(self._href_link)
                self._href_link = None
                self._last_interactive = None
                return
            if self._stack and self._stack[-1] == "named":
                self._stack.pop()
                if self._named_screen is not None:
                    raw = "".join(self._title_buf)
                    self._named_screen.title = _norm_ws(raw) if raw.strip() else self._named_screen.name
                    self._title_buf.clear()
                    self._named_screen = None
                    self._title_open = False
                self._sink = None
                return
        if tag == "html":
            return

    def handle_data(self, data: str) -> None:
        if self._in_script:
            self._script_buf.append(data)
            return
        if self._href_link is not None:
            self._href_link.label += data
            return
        if self._named_screen is not None and self._title_open:
            self._title_buf.append(data)
            return
        if self._last_interactive is not None and isinstance(
            self._last_interactive, (MenuButton, MenuFormButton, MenuLink)
        ):
            if isinstance(self._last_interactive, MenuLink):
                self._last_interactive.label += data
            else:
                self._last_interactive.label += data

    # --- internals ---

    def _close_title_if_needed(self) -> None:
        if self._named_screen is not None and self._title_open:
            self._title_open = False

    def _start_named_anchor(
        self,
        name: str,
        *,
        onclick: str | None,
        refresh_cond: str | None,
        cond: str | None,
    ) -> None:
        sc = MenuScreen(
            name=name,
            title="",
            onclick=onclick,
            refresh_cond=refresh_cond,
            cond=cond,
            dirty=False,
            screen_type="static",
        )
        self.model.add_screen(sc)
        self._named_screen = sc
        self._sink = sc.items
        self._title_open = True
        self._title_buf.clear()
        self._stack.append("named")

    def _start_href_link(self, target: str, *, cond: str | None, refresh_cond: str | None) -> None:
        if self._sink is None:
            logger.debug("href link outside any screen; ignored")
            return
        link = MenuLink(target=target, cond=cond, refresh_cond=refresh_cond)
        self._href_link = link
        self._stack.append("href")
        self._last_interactive = link

    def _handle_img(self, attrs_l: list[tuple[str, str | None]]) -> None:
        src = _attr(attrs_l, "src")
        if not src:
            return
        onclick = _attr(attrs_l, "onclick")
        size = _attr(attrs_l, "size")
        cls = _attr(attrs_l, "class")
        cond = _attr(attrs_l, "cond")
        if self._href_link is not None:
            self._href_link.img_src = src
            self._href_link.img_onclick = onclick
            self._href_link.img_size = size
            self._href_link.img_class = cls
            if cond is not None:
                self._href_link.cond = cond
            self._script_target = self._href_link
            self._last_interactive = self._href_link
            return
        if self._sink is None:
            logger.debug("img outside screen; ignored")
            return
        btn = MenuButton(src=src, onclick=onclick, size=size, class_attr=cls, cond=cond)
        self._sink.append(btn)
        self._script_target = btn
        self._last_interactive = btn

    def _handle_input_image(self, attrs_l: list[tuple[str, str | None]]) -> None:
        src = _attr(attrs_l, "src")
        if not src or self._sink is None:
            return
        fb = MenuFormButton(
            src=src,
            onclick=_attr(attrs_l, "onclick"),
            size=_attr(attrs_l, "size"),
            class_attr=_attr(attrs_l, "class"),
            name=_attr(attrs_l, "name"),
            cond=_attr(attrs_l, "cond"),
            form_onsubmit=self._form_onsubmit,
        )
        self._sink.append(fb)
        self._script_target = fb
        self._last_interactive = fb

    def _flush_script(self) -> None:
        self._in_script = False
        text = "".join(self._script_buf).strip()
        self._script_buf.clear()
        if text and self._script_target is not None:
            self._script_target.script = text
        self._script_target = None

    def error(self, message: str) -> None:
        logger.debug("HTMLParser error: %s", message)


def extract_gui_cdata(gui_elem: etree._Element) -> str:
    """
    Concatenate textual / serialized content under ``<gui>``.

    Handles CDATA stored as element text, as ``CDATA`` nodes, or mixed tails.
    """
    parts: list[str] = []
    if gui_elem.text:
        parts.append(gui_elem.text)
    for child in gui_elem:
        parts.append(etree.tostring(child, encoding="unicode", with_tail=False))
        if child.tail:
            parts.append(child.tail)
    return "".join(parts)


def parse_gui_element(gui_elem: etree._Element) -> MenuModel:
    return MenuHtmlParser().parse(extract_gui_cdata(gui_elem))


def parse_gui_cdata(cdata: str) -> MenuModel:
    """Public helper: parse raw CDATA string."""
    return MenuHtmlParser().parse(cdata)


def find_gui_element(root: etree._Element) -> etree._Element | None:
    """Return the first ``<gui>`` element in document order, if any."""
    for el in root.iter():
        if type(el.tag) is not str:
            continue
        if etree.QName(el).localname == "gui":
            return el
    return None
