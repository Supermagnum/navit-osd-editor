# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Documentation

- Added [User manual](docs/user/manual.md) (workflows, all main menus, `navit.xml` vs `navit_shipped.xml`, `xi:include` behaviour). Linked from Sphinx `docs/index.rst`, [user index](docs/user/index.rst), and README.
- Refreshed [quickstart](docs/user/quickstart.md), [OSD editor](docs/user/osd_editor.md), [menu editor](docs/user/menu_editor.md), [export](docs/user/export.md), and [installation](docs/user/installation.md).
- Debian: `debian/navit-osd-editor.docs` installs user-facing Markdown under `/usr/share/doc/navit-osd-editor/`; [man page](debian/navit-osd-editor.1) references it.

## [0.1.0] - 2026-03-21

### Added

- **Step 1** — Project scaffold, package layout, entry points, golden test layout.
- **Step 2** — Core models: coordinates, `OsdElement`, `OsdCollection`, `LoadedConfig`, include resolver and provenance, basic canvas and properties.
- **Step 3** — Menu HTML parser/writer, `MenuModel`, menu tree UI, screen preview, undo for menu operations.
- **Step 4** — Heuristic C source scanner and menu diff vs XML-derived model.
- **Step 5** — Plugin JSON descriptors (schema, loader, merge OSD types and menu screens), `LayoutScaler`, `NavitOsdExporter` with `xi:include` handling, preferences, palette by category, integration tests for plugins and export.
- **Step 6** — CDATA source scan mode, complete built-in OSD registry, multi-select OSD drag, zoom/fit, status bar, recent files, close/revert guards, app metadata and global exception hook, integration smoke tests.
- **Step 7** — Packaging (`pyproject` extras, ruff/mypy/coverage config, Debian scaffold, Makefile, Sphinx docs, README, CI workflow, packaging tests).

### Fixed

- Debian `0.1.0-2`: PyQt6 zoom shortcuts via `QKeySequence.StandardKey`; build central `EditorGraphicsView` before menus; debhelper compat only via `debhelper-compat`; `pybuild-plugin-pyproject` in `Build-Depends`.
- Plugin descriptor directories: recursive `*.json` discovery with skipped build/cache path segments; documentation clarifies Navit C/XML UI vs editor JSON and `navit-driver-break`-style checkouts without a descriptor file.

[0.1.0]: https://github.com/Supermagnum/navit-osd-editor
