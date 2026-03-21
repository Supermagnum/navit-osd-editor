"""Packaging, CLI, and shipped data sanity checks."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]


def test_version_importable() -> None:
    from importlib.metadata import PackageNotFoundError, version

    try:
        v = version("navit-osd-editor")
    except PackageNotFoundError:
        import tomllib

        data = tomllib.loads((_REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        v = str(data["project"]["version"])
    assert v
    assert re.match(r"^\d+\.\d+\.\d+", v)


def test_cli_version() -> None:
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": str(_REPO_ROOT)}
    r = subprocess.run(
        [sys.executable, "-m", "navit_osd_editor", "--version"],
        cwd=_REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    assert r.returncode == 0, r.stderr
    from importlib.metadata import PackageNotFoundError, version

    try:
        expected = version("navit-osd-editor")
    except PackageNotFoundError:
        import tomllib

        data = tomllib.loads((_REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        expected = str(data["project"]["version"])
    assert expected in r.stdout


def test_cli_no_display() -> None:
    """--version must not require a display or Qt platform plugin."""
    minimal_env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": os.environ.get("HOME", "/tmp"),
        "PYTHONPATH": str(_REPO_ROOT),
    }
    if "SYSTEMROOT" in os.environ:
        minimal_env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
    r = subprocess.run(
        [sys.executable, "-m", "navit_osd_editor", "--version"],
        cwd=_REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
        env=minimal_env,
    )
    assert r.returncode == 0, r.stderr + r.stdout
    assert "navit-osd-editor" in r.stdout


def test_descriptor_shipped() -> None:
    import navit_osd_editor

    base = Path(navit_osd_editor.__file__).resolve().parent
    p = base / "plugins" / "driver_break_descriptor.json"
    assert p.is_file(), p
    data = json.loads(p.read_text(encoding="utf-8"))
    assert data.get("schema_version") == 2


def test_golden_files_present() -> None:
    readme = _REPO_ROOT / "tests" / "golden" / "README.md"
    text = readme.read_text(encoding="utf-8")
    names = re.findall(r"- `([^`]+\.(?:xml|html))`", text)
    assert names, "expected backtick-listed fixtures in golden README"
    golden = readme.parent
    for name in names:
        assert (golden / name).is_file(), f"missing golden file: {name}"
