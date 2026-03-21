# Installation

## System requirements

- **Python** 3.10 or newer
- **PyQt6** 6.5 or newer (desktop session for normal use)
- **lxml** 5.0 or newer

On Debian or Ubuntu, runtime packages are typically `python3-pyqt6` and `python3-lxml`.

## Install from source with pip

Always use a **virtual environment**; avoid installing into the system site-packages (no `sudo pip`).

From a clone of the repository:

```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

This installs the application in editable mode with test dependencies. Run the editor with:

```bash
python -m navit_osd_editor
```

or the console script `navit-osd-editor` if your `PATH` includes the venv `bin` directory.

## Install the Debian package

On a Debian or Ubuntu system with build tools:

```bash
sudo apt install build-essential debhelper dh-python pybuild-plugin-pyproject \
  python3-all python3-setuptools python3-pytest python3-pyqt6 python3-lxml
dpkg-buildpackage -us -uc -b
```

`python3-pytest` is a **build** dependency so the package build runs the project test suite.

Install the `.deb` path printed at the end of the build (in the parent directory), matching `debian/changelog`, for example:

```bash
sudo apt install "$(pwd)/../navit-osd-editor_0.3.0-2_all.deb"
```

Some `apt` versions reject a relative path like `../foo.deb` (“unsupported file”); use `$(pwd)/../…` or `sudo dpkg -i ../navit-osd-editor_….deb`. If several `navit-osd-editor_*_all.deb` files exist in `..`, list them with `ls -1t ../*navit-osd-editor*_all.deb` and install the newest you intend.

The package installs the `navit-osd-editor` command, a `.desktop` file, and a man page.

## Optional dependency groups

| Group   | Purpose                                      |
|---------|----------------------------------------------|
| `dev`   | pytest, pytest-cov                           |
| `lint`  | ruff, mypy                                   |
| `docs`  | Sphinx, MyST, sphinx-autodoc-typehints       |

Example:

```bash
pip install -e ".[dev,lint,docs]"
```

## Headless / CI

Automated tests set `QT_QPA_PLATFORM=offscreen` so Qt does not require a display. The `--version` and `--help` CLI options never construct `QApplication` and work without any display or Qt platform plugin.
