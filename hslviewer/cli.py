"""Command-line entry point for HSLViewer."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

DEFAULT_GEOMETRY = "1280x800+100+80"
MINIMUM_SIZE = (900, 550)


class LaunchEnvironmentError(RuntimeError):
    """Raised when the local system cannot create the desktop UI."""


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser without importing the GUI toolkit."""
    parser = argparse.ArgumentParser(
        prog="hslviewer",
        description="Open and inspect a Hamilton automation trace log.",
    )
    parser.add_argument(
        "path",
        nargs="?",
        type=Path,
        metavar="PATH",
        help="trace log to open at startup",
    )
    return parser


def _validated_path(parser: argparse.ArgumentParser, path: Path | None) -> Path | None:
    """Return a normalized input file path or terminate with a CLI error."""
    if path is None:
        return None

    normalized_path = path.expanduser().resolve()
    if not normalized_path.is_file():
        parser.error(f"trace log does not exist or is not a file: {path}")
    return normalized_path


def launch(initial_path: Path | None) -> None:
    """Create the application window and run the Tk event loop."""
    try:
        import tkinter as tk
    except ImportError as error:
        raise LaunchEnvironmentError(
            "Tk is unavailable; install the Tk support package for this Python interpreter"
        ) from error

    from .app import HighlighterApp

    try:
        root = tk.Tk()
    except tk.TclError as error:
        raise LaunchEnvironmentError(
            "could not create a window; verify that Tk is installed and a display is available"
        ) from error

    root.geometry(DEFAULT_GEOMETRY)
    root.minsize(*MINIMUM_SIZE)
    HighlighterApp(root, initial_path)
    root.mainloop()


def main(argv: Sequence[str] | None = None) -> int:
    """Parse command-line arguments and launch HSLViewer."""
    parser = build_parser()
    arguments = parser.parse_args(argv)
    initial_path = _validated_path(parser, arguments.path)

    try:
        launch(initial_path)
    except LaunchEnvironmentError as error:
        print(f"hslviewer: {error}", file=sys.stderr)
        return 1
    return 0
