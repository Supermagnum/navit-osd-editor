"""Emit ``<gui>`` CDATA from :class:`~navit_osd_editor.model.menu_model.MenuModel`."""

from __future__ import annotations

from lxml import etree

from navit_osd_editor.model.menu_model import (
    RUNTIME_DIALOGS_GROUP,
    MenuButton,
    MenuFormButton,
    MenuItem,
    MenuLink,
    MenuModel,
    MenuScreen,
)


def _attr(name: str, value: str) -> str:
    if "'" not in value:
        return f" {name}='{value}'"
    return f' {name}="{value}"'


class MenuHtmlWriter:
    """Serialize menu model to Navit internal GUI HTML-like markup."""

    def serialize(self, model: MenuModel) -> str:
        chunks: list[str] = ["<html>"]
        for sc in model.screens.values():
            if sc.screen_type == "runtime_dialog" or sc.name == RUNTIME_DIALOGS_GROUP:
                continue
            chunks.append(self._screen_block(model, sc))
        chunks.append("</html>")
        return "".join(chunks)

    def _nl(self, screen: MenuScreen) -> str:
        return "\n" if screen.dirty else ""

    def _pad(self, screen: MenuScreen, depth: int) -> str:
        return ("  " * depth) if screen.dirty else ""

    def _screen_block(self, model: MenuModel, sc: MenuScreen) -> str:
        nl = self._nl(sc)
        p0 = self._pad(sc, 1)
        p1 = self._pad(sc, 2)
        parts: list[str] = [f"{p0}<a"]
        parts.append(_attr("name", sc.name))
        if sc.onclick:
            parts.append(_attr("onclick", sc.onclick))
        if sc.refresh_cond:
            parts.append(_attr("refresh_cond", sc.refresh_cond))
        if sc.cond:
            parts.append(_attr("cond", sc.cond))
        parts.append(f">{nl}{p1}<text>")
        parts.append(sc.title if sc.title else sc.name)
        parts.append(f"</text>{nl}")
        for it in sc.items:
            parts.append(self._item(model, sc, it))
        parts.append(f"{p0}</a>{nl}")
        return "".join(parts)

    def _item(self, model: MenuModel, screen: MenuScreen, it: MenuItem) -> str:
        nl = self._nl(screen)
        p1 = self._pad(screen, 2)
        p2 = self._pad(screen, 3)
        if isinstance(it, MenuLink):
            sub = model.get(it.target.strip())
            if sub is not None and sub.screen_type == "runtime_dialog":
                return ""
            buf: list[str] = [f"{p1}<a"]
            buf.append(_attr("href", f"#{it.target}"))
            if it.cond:
                buf.append(_attr("cond", it.cond))
            if it.refresh_cond:
                buf.append(_attr("refresh_cond", it.refresh_cond))
            buf.append(f">{nl}")
            if it.img_src:
                buf.append(self._img_open(screen, it, p2))
                buf.append(self._script_block(screen, it.script, p2))
            elif it.script:
                buf.append(self._script_block(screen, it.script, p2))
            if it.label:
                buf.append(f"{p2}<text>")
                buf.append(it.label)
                buf.append(f"</text>{nl}")
            buf.append(f"{p1}</a>{nl}")
            return "".join(buf)
        if isinstance(it, MenuFormButton):
            buf = [f"{p1}<form"]
            if it.form_onsubmit:
                buf.append(_attr("onsubmit", it.form_onsubmit))
            buf.append(f">{nl}")
            buf.append(f"{p2}<input type='image'")
            buf.append(_attr("src", it.src))
            if it.onclick:
                buf.append(_attr("onclick", it.onclick))
            if it.size:
                buf.append(_attr("size", it.size))
            if it.class_attr:
                buf.append(_attr("class", it.class_attr))
            if it.name:
                buf.append(_attr("name", it.name))
            if it.cond:
                buf.append(_attr("cond", it.cond))
            buf.append("/>")
            buf.append(self._script_block(screen, it.script, p2))
            if it.label:
                buf.append(f"{nl}{p2}<text>")
                buf.append(it.label)
                buf.append("</text>")
            buf.append(f"{nl}{p1}</form>{nl}")
            return "".join(buf)
        assert isinstance(it, MenuButton)
        buf = [self._img_open(screen, it, p1)]
        buf.append(self._script_block(screen, it.script, p1))
        if it.label:
            buf.append(f"{nl}{p1}<text>")
            buf.append(it.label)
            buf.append(f"</text>{nl}")
        return "".join(buf)

    def _img_open(self, screen: MenuScreen, it: MenuButton | MenuLink, pad: str) -> str:
        if isinstance(it, MenuLink):
            src = it.img_src or ""
            onclick = it.img_onclick
            size = it.img_size
            cls = it.img_class
        else:
            src = it.src
            onclick = it.onclick
            size = it.size
            cls = it.class_attr
        parts = [f"{pad}<img"]
        parts.append(_attr("src", src))
        if onclick:
            parts.append(_attr("onclick", onclick))
        if size:
            parts.append(_attr("size", size))
        if cls:
            parts.append(_attr("class", cls))
        if isinstance(it, MenuButton) and it.cond:
            parts.append(_attr("cond", it.cond))
        parts.append("/>")
        return "".join(parts)

    def _script_block(self, screen: MenuScreen, script: str | None, pad: str) -> str:
        if not script:
            return ""
        nl = self._nl(screen)
        return f"{nl}{pad}<script>{script}</script>"

    @staticmethod
    def write_to_gui_element(gui_elem: etree._Element, menu_model: MenuModel) -> None:
        """Replace children / text under ``<gui>`` with serialized CDATA payload."""
        data = MenuHtmlWriter().serialize(menu_model)
        for ch in list(gui_elem):
            gui_elem.remove(ch)
        gui_elem.text = None
        try:
            gui_elem.text = etree.CDATA(data)
        except (TypeError, AttributeError):
            gui_elem.text = data


def write_gui_cdata(menu_model: MenuModel) -> str:
    return MenuHtmlWriter().serialize(menu_model)
