# Contributing

End-user documentation (how to run the editor, menus, save, tools) lives under `docs/user/`, starting with the [User manual](../user/manual.md). This page is for developers changing the codebase.

## Clone and virtual environment

Always use a **virtual environment** for development installs. Do not run `pip install` against the system Python without a venv (and avoid `sudo pip`), to avoid conflicting with distribution packages.

```bash
git clone <repository-url> navit-osd-editor
cd navit-osd-editor
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,lint,docs]"
```

Or use `make install-dev` from the repository root (creates `.venv` if missing).

## Tests

```bash
export QT_QPA_PLATFORM=offscreen
pytest tests/ -q
```

Coverage:

```bash
pytest --cov=navit_osd_editor --cov-report=term-missing tests/
```

## Lint

```bash
ruff check navit_osd_editor/
mypy navit_osd_editor/
```

PyQt6 stubs are incomplete; `mypy` is configured with `ignore_missing_imports = true`. Fix clear typing issues in our code; third-party import noise is expected.

## Branching

Use short-lived feature branches off `main`, open a pull request with a concise description and test results. Match existing code style (ruff-enforced line length 100, import sorting).

## Golden test fixtures

Add XML (or HTML) files under `tests/golden/` and list them in `tests/golden/README.md`. Tests should assert semantic equivalence (attributes, structure) rather than byte-identical serialisation unless the goal is explicitly to lock formatter output.
