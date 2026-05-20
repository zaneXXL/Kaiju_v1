"""Resolve EROS_HOME for standalone skill scripts.

Skill scripts may run outside the Eros process (e.g. system Python,
nix env, CI) where ``eros_constants`` is not importable.  This module
provides the same ``get_eros_home()`` and ``display_eros_home()``
contracts as ``eros_constants`` without requiring it on ``sys.path``.

When ``eros_constants`` IS available it is used directly so that any
future enhancements (profile resolution, Docker detection, etc.) are
picked up automatically.  The fallback path replicates the core logic
from ``eros_constants.py`` using only the stdlib.

All scripts under ``google-workspace/scripts/`` should import from here
instead of duplicating the ``EROS_HOME = Path(os.getenv(...))`` pattern.
"""

from __future__ import annotations

import os
from pathlib import Path

try:
    from eros_constants import display_eros_home as display_eros_home
    from eros_constants import get_eros_home as get_eros_home
except (ModuleNotFoundError, ImportError):

    def get_eros_home() -> Path:
        """Return the Eros home directory (default: ~/.eros).

        Mirrors ``eros_constants.get_eros_home()``."""
        val = os.environ.get("EROS_HOME", "").strip()
        return Path(val) if val else Path.home() / ".eros"

    def display_eros_home() -> str:
        """Return a user-friendly ``~/``-shortened display string.

        Mirrors ``eros_constants.display_eros_home()``."""
        home = get_eros_home()
        try:
            return "~/" + str(home.relative_to(Path.home()))
        except ValueError:
            return str(home)
