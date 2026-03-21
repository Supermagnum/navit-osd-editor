"""Load and merge JSON plugin descriptors (OSD types + menu screens)."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from navit_osd_editor.core.osd_types import OsdTypeMeta, OsdTypeRegistry
from navit_osd_editor.model.menu_model import (
    MenuButton,
    MenuFormButton,
    MenuItem,
    MenuLink,
    MenuModel,
    MenuScreen,
)
from navit_osd_editor.plugins.descriptor_schema import (
    DescriptorValidationError,
    DialogDescriptor,
    MenuItemDescriptor,
    MenuScreenDescriptor,
    OsdTypeDescriptor,
    PluginDescriptor,
    validate_descriptor,
)

logger = logging.getLogger(__name__)

# Skip these path segments under a configured root so `rglob("*.json")` does not
# walk entire build trees (e.g. Android/Gradle, CMake, Python envs).
_SKIP_DESCRIPTOR_PATH_PARTS = frozenset(
    {
        ".git",
        ".gradle",
        "__pycache__",
        ".venv",
        "venv",
        "node_modules",
        "dist",
        "build",
        ".eggs",
        ".pybuild",
        "CMakeFiles",
        ".mypy_cache",
        ".ruff_cache",
    },
)


def _descriptor_json_files_under(root: Path) -> list[Path]:
    """All ``*.json`` under ``root``, excluding files under skipped directory names."""
    root = root.expanduser()
    if not root.is_dir():
        return []
    out: list[Path] = []
    for p in sorted(root.rglob("*.json")):
        try:
            rel_parts = p.relative_to(root).parts[:-1]
        except ValueError:
            continue
        if any(part in _SKIP_DESCRIPTOR_PATH_PARTS for part in rel_parts):
            continue
        out.append(p)
    return out


def _hex_to_rgb(h: str) -> tuple[int, int, int]:
    s = h.strip().lstrip("#")
    if len(s) >= 6:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    raise ValueError(h)


def _osd_meta_from_descriptor(ot: OsdTypeDescriptor) -> OsdTypeMeta:
    rgb = _hex_to_rgb(ot["fill_color"])
    attrs = tuple(ot.get("supported_attributes") or [])
    desc = ot.get("description")
    return OsdTypeMeta(
        label=ot["display_name"],
        fill_rgb=rgb,
        default_w=max(1, int(ot["default_w"])),
        default_h=max(1, int(ot["default_h"])),
        supports_explicit_wh=bool(ot["supports_resize"]),
        category=ot["category"],
        description=desc,
        supported_attributes=attrs,
    )


def _menu_item_from_descriptor(mid: MenuItemDescriptor) -> MenuItem:
    it = mid["item_type"]
    if it == "link":
        href = (mid.get("href") or "").strip().lstrip("#")
        lbl = (mid.get("text") or href or "link").strip()
        return MenuLink(
            target=href,
            img_src=mid.get("src") or "gui_forward",
            img_onclick=mid.get("onclick") or f'menu("#{href}")',
            label=lbl,
            cond=mid.get("cond") or None,
        )
    if it == "form_button":
        return MenuFormButton(
            src=mid["src"],
            onclick=mid.get("onclick"),
            label=(mid.get("text") or "").strip(),
            cond=mid.get("cond") or None,
        )
    return MenuButton(
        src=mid["src"],
        onclick=mid.get("onclick"),
        label=(mid.get("text") or "").strip(),
        cond=mid.get("cond") or None,
    )


def _has_link_to(screen: MenuScreen, target: str) -> bool:
    t = target.strip()
    return any(isinstance(x, MenuLink) and x.target.strip() == t for x in screen.items)


def _ensure_link_between(model: MenuModel, from_screen: str, to_screen: str) -> None:
    src = model.get(from_screen)
    if src is None:
        return
    if _has_link_to(src, to_screen):
        return
    src.items.append(
        MenuLink(
            target=to_screen,
            img_src="gui_forward",
            img_onclick=f'menu("#{to_screen}")',
            label=to_screen,
        )
    )
    src.dirty = True


def _ensure_placeholder_screen(model: MenuModel, name: str) -> None:
    if name in model.screens:
        return
    sc = MenuScreen(name=name, title=name, items=[], dirty=True, screen_type="placeholder")
    model.add_screen(sc)
    logger.debug("created placeholder menu screen %r", name)


@dataclass
class LoadResult:
    descriptors: list[PluginDescriptor]
    errors: list[tuple[Path, Exception]]

    @property
    def osd_types(self) -> list[OsdTypeDescriptor]:
        out: list[OsdTypeDescriptor] = []
        for d in self.descriptors:
            out.extend(d.get("osd_types") or [])
        return out

    @property
    def menu_screens(self) -> list[MenuScreenDescriptor]:
        out: list[MenuScreenDescriptor] = []
        for d in self.descriptors:
            out.extend(d.get("menu_screens") or [])
        return out

    @property
    def dialogs(self) -> list[DialogDescriptor]:
        out: list[DialogDescriptor] = []
        for d in self.descriptors:
            out.extend(d.get("dialogs") or [])
        return out


class DescriptorLoader:
    """Scan descriptor directories recursively for ``*.json`` plugin descriptors."""

    def __init__(self, descriptor_dirs: list[Path]) -> None:
        self._dirs = [Path(p).expanduser() for p in descriptor_dirs]

    def load_all(self) -> LoadResult:
        descriptors: list[PluginDescriptor] = []
        errors: list[tuple[Path, Exception]] = []
        seen: set[Path] = set()
        for d in self._dirs:
            if not d.is_dir():
                continue
            for fp in _descriptor_json_files_under(d):
                rp = fp.resolve()
                if rp in seen:
                    continue
                seen.add(rp)
                try:
                    text = fp.read_text(encoding="utf-8")
                    raw = json.loads(text)
                    if not isinstance(raw, dict):
                        raise DescriptorValidationError("root must be a JSON object")
                    descriptors.append(validate_descriptor(cast(dict[str, Any], raw)))
                except (OSError, json.JSONDecodeError, DescriptorValidationError, ValueError) as e:
                    errors.append((fp, e))
        return LoadResult(descriptors=descriptors, errors=errors)


def merge_osd_types(base_registry: OsdTypeRegistry, load_result: LoadResult) -> OsdTypeRegistry:
    """Return a new registry: ``base_registry`` plus plugin OSD types (no builtin override)."""
    out: OsdTypeRegistry = dict(base_registry)
    for ot in load_result.osd_types:
        name = ot["type_name"]
        if name in base_registry:
            logger.warning("plugin OSD type %r conflicts with built-in; skipping", name)
            continue
        if name in out:
            logger.warning("duplicate plugin OSD type %r; skipping", name)
            continue
        out[name] = _osd_meta_from_descriptor(ot)
    return out


def merge_menu_screens(base_model: MenuModel, load_result: LoadResult) -> MenuModel:
    """
    Clone ``base_model`` and insert each ``menu_screens`` entry from load results.

    Ensures ``parent_path`` chain exists (placeholder screens + links). Skips
    ``screen_name`` if that screen already exists (logs warning).
    """
    model = base_model.clone()
    for desc in load_result.menu_screens:
        screen_name = desc["screen_name"]
        parent_path = list(desc["parent_path"])
        title = desc["title"]
        items = [_menu_item_from_descriptor(x) for x in desc.get("items") or []]
        if screen_name in model.screens:
            logger.warning("menu screen %r already exists; skipping plugin insertion", screen_name)
            continue
        for n in parent_path:
            _ensure_placeholder_screen(model, n)
        for i in range(len(parent_path) - 1):
            _ensure_link_between(model, parent_path[i], parent_path[i + 1])
        new_sc = MenuScreen(
            name=screen_name,
            title=title,
            items=list(items),
            dirty=True,
            screen_type="static",
        )
        model.add_screen(new_sc)
        if parent_path:
            _ensure_link_between(model, parent_path[-1], screen_name)
        else:
            logger.debug("menu screen %r has empty parent_path (orphan until linked manually)", screen_name)
    return model


def merge_runtime_dialogs(base_model: MenuModel, load_result: LoadResult) -> MenuModel:
    """Merge :class:`DialogDescriptor` entries from load results into a menu clone."""
    return base_model.merge_runtime_dialogs(load_result.dialogs)


def plugin_types_from_load_result(load_result: LoadResult, builtin_keys: frozenset[str]) -> dict[str, OsdTypeMeta]:
    """Build plugin-only type map (excludes names that collide with ``builtin_keys``)."""
    out: dict[str, OsdTypeMeta] = {}
    for ot in load_result.osd_types:
        name = ot["type_name"]
        if name in builtin_keys:
            logger.warning("plugin OSD type %r conflicts with built-in; skipping", name)
            continue
        if name in out:
            logger.warning("duplicate plugin OSD type %r; skipping", name)
            continue
        out[name] = _osd_meta_from_descriptor(ot)
    return out


def load_plugin_osd_metas(paths: list[str | Path]) -> dict[str, OsdTypeMeta]:
    """
    Back-compat: scan directories for JSON descriptors and register OSD types globally.

    Prefer :class:`DescriptorLoader` + :func:`plugin_types_from_load_result` for tests.
    """
    from navit_osd_editor.core.osd_types import builtin_type_names, install_plugin_types

    loader = DescriptorLoader([Path(p) for p in paths])
    lr = loader.load_all()
    builtins = frozenset(builtin_type_names())
    plugin_part = plugin_types_from_load_result(lr, builtins)
    install_plugin_types(plugin_part)
    return dict(plugin_part)
