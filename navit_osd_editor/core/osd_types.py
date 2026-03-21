"""
Built-in Navit OSD types: labels, default sizes, fill colours, resize support.

Attribute lists follow the Navit OSD documentation (on-screen display types).
Plugin descriptors extend the registry at runtime.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TypeAlias


@dataclass(frozen=True)
class OsdTypeMeta:
    """Metadata used by the canvas and palette."""

    label: str
    fill_rgb: tuple[int, int, int]
    default_w: int
    default_h: int
    supports_explicit_wh: bool
    category: str = "General"
    description: str | None = None
    supported_attributes: tuple[str, ...] = ()


OsdTypeRegistry: TypeAlias = dict[str, OsdTypeMeta]


def _rgb(r: int, g: int, b: int) -> tuple[int, int, int]:
    return (r, g, b)


def _attrs(*extra: str) -> tuple[str, ...]:
    """Core OSD XML attributes plus type-specific keys (deduplicated, stable order)."""
    base = (
        "type",
        "x",
        "y",
        "w",
        "h",
        "enabled",
        "background_padding",
        "osd_configuration",
        "use_overlay",
    )
    seen: dict[str, None] = {}
    for a in base + extra:
        if a not in seen:
            seen[a] = None
    return tuple(seen.keys())


# Categories spread built-ins across toolbox sections; colours use distinct hues (no near-adjacent match).
_BUILTIN: dict[str, OsdTypeMeta] = {
    "button": OsdTypeMeta(
        "Button",
        _rgb(88, 132, 214),
        64,
        64,
        True,
        category="Controls",
        supported_attributes=_attrs(
            "label",
            "src",
            "font_size",
            "accesskey",
            "html",
            "timeout",
            "command",
            "keyboard_mask",
        ),
    ),
    "text": OsdTypeMeta(
        "Text",
        _rgb(214, 118, 92),
        160,
        48,
        True,
        category="Information",
        supported_attributes=_attrs(
            "label",
            "font_size",
            "label_metrix",
            "label_x",
            "label_y",
            "background_color",
            "instruction",
            "keyboard_mask",
            "refresh_period",
        ),
    ),
    "compass": OsdTypeMeta(
        "Compass",
        _rgb(92, 188, 118),
        60,
        60,
        True,
        category="Map",
        supported_attributes=_attrs(
            "width",
            "src",
            "direction",
            "orientation",
            "timeout",
        ),
    ),
    "image": OsdTypeMeta(
        "Image",
        _rgb(196, 92, 196),
        48,
        48,
        True,
        category="Map",
        supported_attributes=_attrs(
            "src",
            "rel_x",
            "rel_y",
        ),
    ),
    "navigation_next_turn": OsdTypeMeta(
        "Navigation next turn",
        _rgb(214, 196, 72),
        120,
        80,
        True,
        category="Navigation",
        supported_attributes=_attrs(
            "icon_src",
            "icon_src_svg",
            "label_dist",
            "label_dir",
            "label_active",
            "turn_label",
            "turn_graphics",
            "active",
            "background_color",
            "font_size",
            "timeout",
        ),
    ),
    "navigation_status": OsdTypeMeta(
        "Navigation status",
        _rgb(72, 164, 214),
        200,
        56,
        True,
        category="Navigation",
        supported_attributes=_attrs(
            "label_routing",
            "label_glyph",
            "label_compass",
            "label_eta",
            "label_speed",
            "label_height",
            "font_size",
            "background_color",
            "refresh_period",
        ),
    ),
    "gps_status": OsdTypeMeta(
        "GPS status",
        _rgb(118, 118, 220),
        72,
        48,
        False,
        category="Status",
        supported_attributes=_attrs(
            "orientation",
            "font_size",
            "timeout",
        ),
    ),
    "cmd_interface": OsdTypeMeta(
        "Command interface",
        _rgb(220, 118, 160),
        200,
        120,
        True,
        category="Controls",
        supported_attributes=_attrs(
            "font_size",
            "prompt",
            "keyboard_mask",
            "refresh_period",
        ),
    ),
    "odometer": OsdTypeMeta(
        "Odometer",
        _rgb(160, 200, 88),
        96,
        40,
        True,
        category="Vehicle",
        supported_attributes=_attrs(
            "label",
            "label_dist",
            "font_size",
            "name",
            "distance",
            "refresh_period",
        ),
    ),
    "route_guard": OsdTypeMeta(
        "Route guard",
        _rgb(214, 88, 88),
        64,
        48,
        True,
        category="Navigation",
        supported_attributes=_attrs(
            "label",
            "font_size",
            "timeout",
        ),
    ),
    "scale": OsdTypeMeta(
        "Scale",
        _rgb(88, 200, 200),
        120,
        24,
        False,
        category="Map",
        supported_attributes=_attrs(
            "font_size",
            "background_color",
        ),
    ),
    "speed_cam": OsdTypeMeta(
        "Speed cam",
        _rgb(200, 140, 72),
        64,
        48,
        False,
        category="Vehicle",
        supported_attributes=_attrs(
            "label",
            "font_size",
            "timeout",
        ),
    ),
    "speed_warner": OsdTypeMeta(
        "Speed warner",
        _rgb(118, 72, 200),
        80,
        48,
        True,
        category="Vehicle",
        supported_attributes=_attrs(
            "label",
            "font_size",
            "threshold_percent",
            "timeout",
        ),
    ),
    "stopwatch": OsdTypeMeta(
        "Stopwatch",
        _rgb(72, 118, 118),
        72,
        40,
        False,
        category="Vehicle",
        supported_attributes=_attrs(
            "label",
            "font_size",
            "timeout",
        ),
    ),
    "toggle_announcer": OsdTypeMeta(
        "Toggle announcer",
        _rgb(200, 72, 140),
        64,
        48,
        False,
        category="Controls",
        supported_attributes=_attrs(
            "label",
            "src",
            "font_size",
            "timeout",
        ),
    ),
    "auxmap": OsdTypeMeta(
        "Auxiliary map",
        _rgb(140, 214, 140),
        120,
        100,
        True,
        category="Map",
        supported_attributes=_attrs(
            "name",
            "width",
            "height",
            "timeout",
        ),
    ),
}

_UNKNOWN = OsdTypeMeta("Unknown", _rgb(140, 140, 145), 64, 64, True)

_plugin_extra: dict[str, OsdTypeMeta] = {}


def register_plugin_type_metas(meta: dict[str, OsdTypeMeta]) -> None:
    """Merge plugin-provided type metadata (Driver Break, etc.)."""
    _plugin_extra.update(meta)


def install_plugin_types(meta: dict[str, OsdTypeMeta]) -> None:
    """Replace all plugin-contributed entries (built-ins unchanged)."""
    _plugin_extra.clear()
    _plugin_extra.update(meta)


def clear_plugin_types() -> None:
    """Remove plugin contributions (tests / reload)."""
    _plugin_extra.clear()


def builtin_registry() -> OsdTypeRegistry:
    """Shallow copy of built-in types only (no plugin overlay)."""
    return dict(_BUILTIN)


def builtin_type_names() -> frozenset[str]:
    return frozenset(_BUILTIN.keys())


def merged_type_registry() -> dict[str, OsdTypeMeta]:
    out = dict(_BUILTIN)
    out.update(_plugin_extra)
    return out


def type_meta(osd_type: str) -> OsdTypeMeta:
    return merged_type_registry().get(osd_type) or _UNKNOWN


def fill_rgb_for_type(osd_type: str) -> tuple[int, int, int]:
    return type_meta(osd_type).fill_rgb


def supports_explicit_wh(osd_type: str) -> bool:
    return type_meta(osd_type).supports_explicit_wh


def default_size_for_type(osd_type: str) -> tuple[int, int]:
    m = type_meta(osd_type)
    return m.default_w, m.default_h


def palette_entries() -> list[tuple[str, str]]:
    """(type_name, label) sorted by label for the palette."""
    reg = merged_type_registry()
    pairs = [(name, m.label) for name, m in reg.items()]
    pairs.sort(key=lambda x: x[1].lower())
    return pairs


def palette_entries_by_category() -> list[tuple[str, list[tuple[str, str]]]]:
    """``(category, [(type_name, label), ...])`` sorted by category then label."""
    reg = merged_type_registry()
    buckets: dict[str, list[tuple[str, str]]] = {}
    for name, m in reg.items():
        buckets.setdefault(m.category, []).append((name, m.label))
    for cat in buckets:
        buckets[cat].sort(key=lambda x: x[1].lower())
    return sorted(buckets.items(), key=lambda x: x[0].lower())


def builtin_osd_type_names() -> list[str]:
    return sorted(_BUILTIN.keys())


def builtin_osd_types() -> list[tuple[str, str]]:
    return [(k, v.label) for k, v in sorted(_BUILTIN.items(), key=lambda x: x[0])]
