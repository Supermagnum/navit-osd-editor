"""
JSON plugin descriptor schema (typed structures + hand validation).

No jsonschema dependency: :func:`validate_descriptor` walks the dict shape explicitly.
"""

from __future__ import annotations

import re
from typing import Any, TypedDict, cast

SCHEMA_VERSION = 2
_SUPPORTED_SCHEMA_VERSIONS = frozenset({1, 2})
_ALLOWED_DESCRIPTOR_ROOT_KEYS = frozenset(
    {"schema_version", "plugin_id", "display_name", "osd_types", "menu_screens", "dialogs"}
)

_ITEM_TYPES = frozenset({"link", "button", "form_button"})


class DescriptorValidationError(ValueError):
    """Raised when a descriptor dict fails structural or type validation."""


class MenuItemDescriptor(TypedDict, total=False):
    item_type: str
    src: str
    onclick: str
    href: str
    cond: str
    text: str


class MenuScreenDescriptor(TypedDict, total=False):
    screen_name: str
    parent_path: list[str]
    title: str
    items: list[MenuItemDescriptor]


class DialogDescriptor(TypedDict, total=False):
    dialog_name: str
    title: str
    trigger_command: str
    description: str
    items: list[MenuItemDescriptor]


class OsdTypeDescriptor(TypedDict, total=False):
    type_name: str
    display_name: str
    category: str
    default_w: int
    default_h: int
    supported_attributes: list[str]
    supports_resize: bool
    fill_color: str
    description: str


class PluginDescriptor(TypedDict, total=False):
    schema_version: int
    plugin_id: str
    display_name: str
    osd_types: list[OsdTypeDescriptor]
    menu_screens: list[MenuScreenDescriptor]
    dialogs: list[DialogDescriptor]


def _req(d: dict[str, Any], key: str, ctx: str) -> Any:
    if key not in d:
        raise DescriptorValidationError(f"{ctx}: missing required field {key!r}")
    return d[key]


def _str(v: Any, ctx: str) -> str:
    if not isinstance(v, str) or not v.strip():
        raise DescriptorValidationError(f"{ctx}: expected non-empty string, got {type(v).__name__!r}")
    return v


def _int(v: Any, ctx: str) -> int:
    if not isinstance(v, int) or isinstance(v, bool):
        raise DescriptorValidationError(f"{ctx}: expected int, got {type(v).__name__!r}")
    return v


def _bool(v: Any, ctx: str) -> bool:
    if not isinstance(v, bool):
        raise DescriptorValidationError(f"{ctx}: expected bool, got {type(v).__name__!r}")
    return v


def _opt_str(v: Any) -> str | None:
    if v is None:
        return None
    if not isinstance(v, str):
        raise DescriptorValidationError(f"expected string or null, got {type(v).__name__!r}")
    return v


_HEX_COLOR = re.compile(r"^#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


def _validate_menu_item(raw: Any, idx: int) -> MenuItemDescriptor:
    ctx = f"menu_screens[].items[{idx}]"
    if not isinstance(raw, dict):
        raise DescriptorValidationError(f"{ctx}: expected object, got {type(raw).__name__!r}")
    d = raw
    it = _req(d, "item_type", ctx)
    if it not in _ITEM_TYPES:
        raise DescriptorValidationError(f"{ctx}.item_type: must be one of {sorted(_ITEM_TYPES)}, got {it!r}")
    out: dict[str, Any] = {"item_type": it}
    if it == "link":
        href = _req(d, "href", ctx)
        out["href"] = _str(href, f"{ctx}.href")
    else:
        src = _req(d, "src", ctx)
        out["src"] = _str(src, f"{ctx}.src")
    if "onclick" in d and d["onclick"] is not None:
        out["onclick"] = _str(d["onclick"], f"{ctx}.onclick") if d["onclick"] != "" else ""
    if "cond" in d and d["cond"] is not None:
        out["cond"] = _opt_str(d["cond"]) or ""
    if "text" in d and d["text"] is not None:
        out["text"] = _opt_str(d["text"]) or ""
    return cast(MenuItemDescriptor, out)


def _validate_menu_screen(raw: Any, idx: int) -> MenuScreenDescriptor:
    ctx = f"menu_screens[{idx}]"
    if not isinstance(raw, dict):
        raise DescriptorValidationError(f"{ctx}: expected object, got {type(raw).__name__!r}")
    d = raw
    name = _str(_req(d, "screen_name", ctx), f"{ctx}.screen_name")
    pp_raw = _req(d, "parent_path", ctx)
    if not isinstance(pp_raw, list):
        raise DescriptorValidationError(f"{ctx}.parent_path: expected list, got {type(pp_raw).__name__!r}")
    parent_path: list[str] = []
    for j, p in enumerate(pp_raw):
        parent_path.append(_str(p, f"{ctx}.parent_path[{j}]"))
    title = _str(_req(d, "title", ctx), f"{ctx}.title")
    items_raw = d.get("items", [])
    if items_raw is None:
        items_raw = []
    if not isinstance(items_raw, list):
        raise DescriptorValidationError(f"{ctx}.items: expected list, got {type(items_raw).__name__!r}")
    items = [_validate_menu_item(x, k) for k, x in enumerate(items_raw)]
    return cast(
        MenuScreenDescriptor,
        {"screen_name": name, "parent_path": parent_path, "title": title, "items": items},
    )


def _validate_osd_type(raw: Any, idx: int) -> OsdTypeDescriptor:
    ctx = f"osd_types[{idx}]"
    if not isinstance(raw, dict):
        raise DescriptorValidationError(f"{ctx}: expected object, got {type(raw).__name__!r}")
    d = raw
    type_name = _str(_req(d, "type_name", ctx), f"{ctx}.type_name")
    display_name = _str(_req(d, "display_name", ctx), f"{ctx}.display_name")
    category = _str(_req(d, "category", ctx), f"{ctx}.category")
    default_w = _int(_req(d, "default_w", ctx), f"{ctx}.default_w")
    default_h = _int(_req(d, "default_h", ctx), f"{ctx}.default_h")
    sa_raw = _req(d, "supported_attributes", ctx)
    if not isinstance(sa_raw, list):
        raise DescriptorValidationError(f"{ctx}.supported_attributes: expected list of strings")
    supported_attributes: list[str] = []
    for j, a in enumerate(sa_raw):
        supported_attributes.append(_str(a, f"{ctx}.supported_attributes[{j}]"))
    supports_resize = _bool(_req(d, "supports_resize", ctx), f"{ctx}.supports_resize")
    fill_color = _str(_req(d, "fill_color", ctx), f"{ctx}.fill_color")
    if not _HEX_COLOR.match(fill_color):
        raise DescriptorValidationError(f"{ctx}.fill_color: expected CSS #RRGGBB or #RRGGBBAA, got {fill_color!r}")
    desc = d.get("description")
    description = _opt_str(desc) if desc is not None else None
    out: dict[str, Any] = {
        "type_name": type_name,
        "display_name": display_name,
        "category": category,
        "default_w": default_w,
        "default_h": default_h,
        "supported_attributes": supported_attributes,
        "supports_resize": supports_resize,
        "fill_color": fill_color,
    }
    if description is not None:
        out["description"] = description
    return cast(OsdTypeDescriptor, out)


def _validate_dialog(raw: Any, idx: int) -> DialogDescriptor:
    ctx = f"dialogs[{idx}]"
    if not isinstance(raw, dict):
        raise DescriptorValidationError(f"{ctx}: expected object, got {type(raw).__name__!r}")
    d = raw
    for k in d:
        if k not in ("dialog_name", "title", "trigger_command", "description", "items"):
            raise DescriptorValidationError(f"{ctx}: unknown field {k!r}")
    dialog_name = _str(_req(d, "dialog_name", ctx), f"{ctx}.dialog_name")
    title = _str(_req(d, "title", ctx), f"{ctx}.title")
    trigger_command = _str(_req(d, "trigger_command", ctx), f"{ctx}.trigger_command")
    desc = d.get("description")
    description = _opt_str(desc) if desc is not None else None
    items_raw = d.get("items", [])
    if items_raw is None:
        items_raw = []
    if not isinstance(items_raw, list):
        raise DescriptorValidationError(f"{ctx}.items: expected list, got {type(items_raw).__name__!r}")
    items = [_validate_menu_item(x, k) for k, x in enumerate(items_raw)]
    out: dict[str, Any] = {
        "dialog_name": dialog_name,
        "title": title,
        "trigger_command": trigger_command,
        "items": items,
    }
    if description is not None:
        out["description"] = description
    return cast(DialogDescriptor, out)


def validate_descriptor(data: dict[str, Any]) -> PluginDescriptor:
    """
    Validate ``data`` and return it narrowed as :class:`PluginDescriptor`.

    Raises :class:`DescriptorValidationError` on missing fields, wrong types, or bad ``schema_version``.
    """
    if not isinstance(data, dict):
        raise DescriptorValidationError(f"descriptor root must be object, got {type(data).__name__!r}")
    for rk in data:
        if rk not in _ALLOWED_DESCRIPTOR_ROOT_KEYS:
            raise DescriptorValidationError(f"root: unknown field {rk!r}")
    ver = _int(_req(data, "schema_version", "root"), "root.schema_version")
    if ver not in _SUPPORTED_SCHEMA_VERSIONS:
        raise DescriptorValidationError(
            f"unsupported schema_version {ver!r} (supported: {sorted(_SUPPORTED_SCHEMA_VERSIONS)})"
        )
    plugin_id = _str(_req(data, "plugin_id", "root"), "root.plugin_id")
    display_name = _str(_req(data, "display_name", "root"), "root.display_name")
    ot_raw = data.get("osd_types", [])
    if ot_raw is None:
        ot_raw = []
    if not isinstance(ot_raw, list):
        raise DescriptorValidationError(f"root.osd_types: expected list, got {type(ot_raw).__name__!r}")
    osd_types = [_validate_osd_type(x, i) for i, x in enumerate(ot_raw)]
    ms_raw = data.get("menu_screens", [])
    if ms_raw is None:
        ms_raw = []
    if not isinstance(ms_raw, list):
        raise DescriptorValidationError(f"root.menu_screens: expected list, got {type(ms_raw).__name__!r}")
    menu_screens = [_validate_menu_screen(x, i) for i, x in enumerate(ms_raw)]
    dlg_raw = data.get("dialogs", [])
    if ver == 1:
        dlg_raw = []
    if dlg_raw is None:
        dlg_raw = []
    if not isinstance(dlg_raw, list):
        raise DescriptorValidationError(f"root.dialogs: expected list, got {type(dlg_raw).__name__!r}")
    dialogs = [_validate_dialog(x, i) for i, x in enumerate(dlg_raw)]
    return cast(
        PluginDescriptor,
        {
            "schema_version": ver,
            "plugin_id": plugin_id,
            "display_name": display_name,
            "osd_types": osd_types,
            "menu_screens": menu_screens,
            "dialogs": dialogs,
        },
    )
