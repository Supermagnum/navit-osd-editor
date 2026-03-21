"""Sphinx configuration for navit-osd-editor."""

from __future__ import annotations

import sys
from pathlib import Path

_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_root))

project = "navit-osd-editor"
copyright = "navit-osd-editor contributors"
author = "navit-osd-editor contributors"
release = version = "0.2.0"

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
    "sphinx_autodoc_typehints",
    "myst_parser",
]

templates_path = ["_templates"]
exclude_patterns = ["_build", "Thumbs.db", ".DS_Store"]

html_theme = "alabaster"
html_static_path = ["_static"]

autodoc_mock_imports = [
    "PyQt6",
    "PyQt6.QtCore",
    "PyQt6.QtGui",
    "PyQt6.QtWidgets",
]

autodoc_default_options = {
    "members": True,
    "undoc-members": True,
}

nitpicky = False

# PyQt6 signals confuse docutils when autodoc picks up binding docstrings.
_SKIP_AUTODOC_ATTRS = frozenset(
    {"selection_changed", "geometry_committed", "cursor_scene_pos"},
)


def setup(app):
    def skip_member(app, what, name, obj, skip, options):
        if name in _SKIP_AUTODOC_ATTRS:
            return True
        return skip

    app.connect("autodoc-skip-member", skip_member)
