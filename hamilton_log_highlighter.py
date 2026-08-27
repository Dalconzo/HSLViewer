#!/usr/bin/env python3
"""Backward-compatible launcher for older HSLViewer shortcuts.

The canonical entry point is ``python -m hslviewer`` or the installed
``hslviewer`` console command.
"""

from __future__ import annotations

from hslviewer.cli import main


if __name__ == "__main__":
    raise SystemExit(main())
