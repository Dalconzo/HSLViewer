"""PyInstaller entry point for the standalone HSLViewer desktop bundle."""

from __future__ import annotations

from hslviewer.cli import main


if __name__ == "__main__":
    raise SystemExit(main())
