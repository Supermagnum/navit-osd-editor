"""Shared pytest fixtures."""

from __future__ import annotations

import os
import sys

import pytest

# Headless CI / sandbox: avoid connecting to a real display.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="session")
def qapp():
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    yield app
