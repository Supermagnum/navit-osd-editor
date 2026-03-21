"""Timestamped backups before overwriting configuration files."""

from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path


def backup_file(path: Path | str) -> Path:
    """
    Copy ``path`` to ``<name>.bak.<iso-timestamp>`` in the same directory.

    If that name already exists, append ``.1``, ``.2``, ...
    Raises if the backup cannot be created (``shutil.copy2`` propagates OSError).
    Skips backup when ``path`` does not exist (nothing to preserve).
    """
    p = Path(path)
    if not p.is_file():
        return p
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    dest = p.parent / f"{p.name}.bak.{ts}"
    n = 0
    while dest.exists():
        n += 1
        dest = p.parent / f"{p.name}.bak.{ts}.{n}"
    shutil.copy2(p, dest)
    return dest
