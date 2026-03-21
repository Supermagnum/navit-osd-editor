"""Persistent application settings via QSettings."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QMainWindow, QWidget

ORG = "navit-gps"
APP = "navit-osd-editor"

_RECENT_MAX = 5


class AppSettings:
    def __init__(self) -> None:
        self._s = QSettings(ORG, APP)

    def last_open_dir(self) -> str:
        return str(self._s.value("last_open_dir", "", str))

    def set_last_open_dir(self, path: str) -> None:
        self._s.setValue("last_open_dir", path)

    def icon_dir(self) -> str:
        return str(self._s.value("icon_dir", "", str))

    def set_icon_dir(self, path: str) -> None:
        self._s.setValue("icon_dir", path)

    def icon_dir_path(self) -> Path:
        p = self.icon_dir().strip()
        if not p:
            return Path.home()
        return Path(p).expanduser()

    def descriptor_dirs(self) -> list[str]:
        raw = self._s.value("descriptor_dirs")
        if raw is None:
            return []
        if isinstance(raw, str):
            return [raw] if raw else []
        if isinstance(raw, list):
            return [str(x) for x in raw]
        return []

    def set_descriptor_dirs(self, paths: list[str]) -> None:
        self._s.setValue("descriptor_dirs", paths)

    def recent_files(self) -> list[str]:
        raw = self._s.value("recent_files")
        if raw is None:
            return []
        if isinstance(raw, str):
            return [raw] if raw else []
        if isinstance(raw, list):
            return [str(x) for x in raw if str(x).strip()][: _RECENT_MAX]
        return []

    def add_recent_file(self, path: str) -> None:
        p = str(Path(path).expanduser())
        cur = [x for x in self.recent_files() if Path(x).resolve() != Path(p).resolve()]
        cur.insert(0, p)
        self._s.setValue("recent_files", cur[:_RECENT_MAX])

    def grid_size(self) -> int:
        return int(self._s.value("grid_size", 10, int))

    def set_grid_size(self, n: int) -> None:
        self._s.setValue("grid_size", max(2, n))

    def grid_enabled(self) -> bool:
        return bool(self._s.value("grid_enabled", False, bool))

    def set_grid_enabled(self, on: bool) -> None:
        self._s.setValue("grid_enabled", on)

    def save_geometry(self, window: QWidget) -> None:
        self._s.setValue("window_geometry", window.saveGeometry())
        self._s.setValue("window_state", window.saveState())

    def restore_geometry(self, window: QWidget) -> None:
        geo = self._s.value("window_geometry")
        if geo is not None:
            window.restoreGeometry(geo)
        st = self._s.value("window_state")
        if st is not None and isinstance(window, QMainWindow):
            window.restoreState(st)
