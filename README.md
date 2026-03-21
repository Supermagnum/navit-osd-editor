# navit-osd-editor

Standalone desktop application for editing [Navit](https://navit.sourceforge.net/) **on-screen display (OSD)** layouts and the **internal HTML GUI menu** without hand-editing XML. It loads `navit.xml` (with `xi:include` expansion), offers a graphical canvas, property editor, menu tree with preview, undo/redo, plugin descriptor integration, and safe save/backup behaviour.

**Repository:** [github.com/Supermagnum/navit-osd-editor](https://github.com/Supermagnum/navit-osd-editor)

![Screenshot placeholder](docs/_static/screenshot-placeholder.svg)

*(Replace with a real screenshot in `docs/_static/` when available.)*

## Features

- Visual OSD layout on a resolution-aware canvas (pixels, percent, negative edge anchoring).
- Typed palette of built-in Navit OSD types plus plugin-contributed types (JSON descriptors).
- Properties panel and coordinate editing with undo.
- Internal menu editor: parse/write `<gui>` CDATA, tree + preview, reorder, source scan diff.
- Export: standalone `navitOSD.xml`, optional `xi:include` wiring, proportional scale layout.
- Timestamped backups before overwriting configuration files.
- CLI `--version` / `--help` without starting the GUI (no display required).

## Installation

### pip (from source)

Requires **Python ≥ 3.10**, **PyQt6 ≥ 6.5**, **lxml ≥ 5.0**.

Use a **virtual environment** so dependencies are not installed into the system interpreter:

```bash
git clone https://github.com/Supermagnum/navit-osd-editor.git
cd navit-osd-editor
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

Avoid `sudo pip` or `pip install` without a venv; that can break distro-managed Python packages.

Run:

```bash
python -m navit_osd_editor
# or
navit-osd-editor
```

### Debian / Ubuntu (.deb)

Install build dependencies, then build from the package root (the directory that contains `debian/`):

```bash
sudo apt install build-essential debhelper dh-python pybuild-plugin-pyproject \
  python3-all python3-setuptools python3-pyqt6 python3-lxml
dpkg-buildpackage -us -uc -b
```

The last lines of the build name the generated `.deb` (under the parent of the source tree). **Install that exact file**, not an older `.deb` still sitting in `..` from a previous build:

```bash
ls -1 ../*navit-osd-editor*_all.deb
sudo apt install "$(pwd)/../navit-osd-editor_0.2.0-1_all.deb"
```

`apt` treats a path as a local `.deb` only if it starts with `./` or `/` (or ends with `.deb` in some versions). A bare `../file.deb` can be rejected as “unsupported”; use `$(pwd)/../…` or `sudo dpkg -i ../navit-osd-editor_…_all.deb`.

Use the filename that `ls` shows after you build. If that version is not listed, run `dpkg-buildpackage` again so `debian/changelog` matches.

Adjust the version to match `debian/changelog` and the filename `dpkg-deb` reported. If you run `apt install` on `navit-osd-editor_0.1.0-1_all.deb` after building `0.2.0-1`, you reinstall the old package and will not see new features.

See `debian/control` for runtime dependencies. The Debian revision (after the hyphen) is independent of the Python wheel version printed during `pybuild`; both are driven by `debian/changelog`.

## Quick usage

1. **File → Open…** — choose your `navit.xml`.
2. Drag OSD items on the canvas; edit attributes in **Properties**.
3. Edit the internal menu in the bottom dock if your file has a `<gui type="internal">` block.
4. **File → Save** writes the full configuration (and fragments as needed).

CLI:

```bash
navit-osd-editor --version
navit-osd-editor --help
```

## Configuration

Persistent settings use Qt (`QSettings`) under organisation **navit-gps** and application **navit-osd-editor** (typically under `~/.config/` on Linux).

- **Descriptor directories** — extra folder trees scanned recursively for `*.json` plugin descriptors (common build/cache directory names are skipped; see [docs/user/plugins.md](docs/user/plugins.md)), in addition to the built-in `navit_osd_editor/plugins/`.
- **Icon directory** — optional search path for menu preview assets.

Configure via **Edit → Preferences…**.

### If you add a path but no extra plugin types or menus appear

That is normal when the folder contains **no** valid descriptor JSON the editor can read.

1. **Check that files exist** — Descriptors are separate from Navit’s C plugin and from on-device `gui_internal_*` menus. A checkout of a plugin such as Driver Break may include **no** `*.json` for this editor at all.
2. **Built-in copy** — This package already ships Driver Break metadata as `navit_osd_editor/plugins/driver_break_descriptor.json` (palette + declarative menu stubs). You do not need to add a path for that unless you use a custom descriptor.
3. **If you want the editor to load from another tree** — Copy or symlink a valid descriptor (for example `driver_break_descriptor.json` from this repository) into that tree **outside** skipped directories such as `build/`, or add in Preferences the folder that **actually contains** the JSON files.

More detail: [docs/user/plugins.md](docs/user/plugins.md) (including Navit runtime UI vs editor JSON).

## Contributing

See [docs/developer/contributing.md](docs/developer/contributing.md) for the virtual environment, `pytest`, `ruff`, `mypy`, and how to add golden fixtures.

The full catalog of automated tests, what each one checks, and a recent pass/fail snapshot is in [docs/developer/test_suite.md](docs/developer/test_suite.md).

Full documentation can be built with `make docs` (Sphinx).

## License

GPL-3.0-or-later (see `debian/copyright` and `pyproject.toml`).
