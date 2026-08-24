from __future__ import annotations

from pathlib import Path
import sys
import tkinter as tk

from .app import HighlighterApp


def main() -> None:
    initial_file = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else None
    root = tk.Tk()
    root.title("HSLViewer")
    HighlighterApp(root, initial_file)
    root.mainloop()


if __name__ == "__main__":
    main()
