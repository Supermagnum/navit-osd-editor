.PHONY: install-dev test coverage lint docs deb clean

PYTHON ?= python3
VENV := .venv
PIP := $(VENV)/bin/pip
PY := $(VENV)/bin/python

install-dev:
	@test -d $(VENV) || $(PYTHON) -m venv $(VENV)
	$(PIP) install -U pip
	$(PIP) install -e ".[dev,lint,docs]"

test: install-dev
	QT_QPA_PLATFORM=offscreen $(VENV)/bin/pytest tests/ -q

coverage: install-dev
	QT_QPA_PLATFORM=offscreen $(VENV)/bin/pytest --cov=navit_osd_editor --cov-report=term-missing tests/

lint: install-dev
	$(VENV)/bin/ruff check navit_osd_editor/
	-$(VENV)/bin/mypy navit_osd_editor/

docs: install-dev
	$(VENV)/bin/sphinx-build -b html docs/ docs/_build/html

deb:
	dpkg-buildpackage -us -uc -b

clean:
	find . -type d -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
	rm -rf .mypy_cache dist build docs/_build
	find . -type d -name "*.egg-info" -prune -exec rm -rf {} + 2>/dev/null || true
