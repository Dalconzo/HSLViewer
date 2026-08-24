from __future__ import annotations

import sys
import tkinter as tk
from tkinter import ttk

# Fonts
DEFAULT_FONT_FAMILY = "Consolas"
DEFAULT_FONT_SIZE = 11

# Dark theme palette
DARK = {
    "bg": "#0e1116",
    "fg": "#e6edf3",
    "panel": "#11161d",
    "panel_alt": "#0b0f14",
    "border": "#2b3138",
    "border_soft": "#20252b",
    "accent_dim": "#264f78",
    # Selection highlight (neutral gray, dark-mode friendly)
    "selection": "#2a2f36",
    "muted": "#8b949e",
    "gutter_bg": "#0c1015",
    "gutter_fg": "#5b6a79",
    "danger": "#ff6b6b",
    "search_hit_bg": "#3b3f4a",
    "search_current_bg": "#4c5270",
    "mark_bg": "#3a3a15",
    "pipette_lab_fg": "#8ab8ff",
    "pipette_src_fg": "#79c0ff",
    "pipette_dst_fg": "#9dd6ff",
    "pipette_volume_fg": "#b7dcff",
    "pipette_row_even": "#111a28",
    "pipette_row_odd": "#0d1521",
    "tree_bg": "#0b121d",
    "tree_fg": "#e6edf3",
    "tree_sel_bg": "#1f4060",
    "tree_sel_fg": "#e6edf3",
    "tree_hdr_bg": "#111a28",
    "tree_hdr_fg": "#e6edf3",
}


def apply_base_style(root: tk.Misc) -> None:
    """Apply the base ttk style for the dark theme and attempt dark titlebar on Windows."""
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    # Base surfaces
    for cls in (
        "TFrame",
        "TLabelframe",
        "TLabel",
        "TButton",
        "TMenubutton",
        "TPanedwindow",
        "TSeparator",
        "TCheckbutton",
        "TScrollbar",
    ):
        style.configure(
            cls,
            background=DARK["panel"],
            foreground=DARK["fg"],
            bordercolor=DARK["border"],
            relief="flat",
        )

    # Buttons
    style.configure("TButton", padding=(10, 4), borderwidth=0)
    style.map(
        "TButton",
        background=[("!disabled", DARK["panel"]), ("active", DARK["panel_alt"])],
        relief=[("pressed", "sunken")],
        foreground=[("disabled", DARK["muted"]), ("!disabled", DARK["fg"])],
    )
    # CommandBar Buttons (stronger hover)
    style.configure("CommandBar.TButton", padding=(8, 4), borderwidth=0, background=DARK["panel"], foreground=DARK["fg"])
    style.map(
        "CommandBar.TButton",
        background=[("active", DARK["border_soft"]), ("!disabled", DARK["panel"])],
        relief=[("pressed", "sunken")],
        foreground=[("disabled", DARK["muted"]), ("!disabled", DARK["fg"])],
    )
    # Dialog Buttons (find/go-to etc.)
    style.configure("Dialog.TButton", padding=(8, 4), borderwidth=0, background=DARK["panel"], foreground=DARK["fg"])
    style.map(
        "Dialog.TButton",
        background=[("active", DARK["border_soft"]), ("!disabled", DARK["panel"])],
        relief=[("pressed", "sunken")],
        foreground=[("disabled", DARK["muted"]), ("!disabled", DARK["fg"])],
    )

    # Entries / Comboboxes
    style.configure("TEntry", fieldbackground=DARK["bg"], foreground=DARK["fg"], insertcolor=DARK["fg"], bordercolor=DARK["border"]) 
    style.configure("TCombobox", fieldbackground=DARK["bg"], foreground=DARK["fg"], background=DARK["panel"], bordercolor=DARK["border"]) 
    style.map("TCombobox", fieldbackground=[("readonly", DARK["bg"]), ("active", DARK["bg"])])

    # Checkbuttons (ensure no light flash on active/selected)
    style.map(
        "TCheckbutton",
        background=[("selected", DARK["panel"]), ("active", DARK["panel_alt"]), ("!selected", DARK["panel"])],
        foreground=[("disabled", DARK["muted"]), ("!disabled", DARK["fg"])],
    )
    style.configure("CommandBar.TCheckbutton", background=DARK["panel"], foreground=DARK["fg"])
    style.map(
        "CommandBar.TCheckbutton",
        background=[("active", DARK["border_soft"]), ("selected", DARK["panel"])],
        foreground=[("disabled", DARK["muted"]), ("!disabled", DARK["fg"])],
    )
    style.configure("Popover.TCheckbutton", background=DARK["panel"], foreground=DARK["fg"])
    style.map(
        "Popover.TCheckbutton",
        background=[("active", DARK["panel_alt"]), ("selected", DARK["panel"])],
        foreground=[("disabled", DARK["muted"]), ("!disabled", DARK["fg"])],
    )

    # Paned, separators
    style.configure("TPanedwindow", background=DARK["panel"], bordercolor=DARK["border"], relief="flat")
    style.configure("TSeparator", background=DARK["border"])

    # Scrollbars (consistent dark trough/thumb)
    style.configure("Vertical.TScrollbar", background=DARK["panel"], troughcolor=DARK["panel_alt"], bordercolor=DARK["border"]) 
    style.configure("Horizontal.TScrollbar", background=DARK["panel"], troughcolor=DARK["panel_alt"], bordercolor=DARK["border"]) 
    style.map(
        "Vertical.TScrollbar",
        background=[("!disabled", DARK["panel"]), ("active", DARK["panel_alt"])],
    )
    style.map(
        "Horizontal.TScrollbar",
        background=[("!disabled", DARK["panel"]), ("active", DARK["panel_alt"])],
    )
    # Popover Buttons
    style.configure("Popover.TButton", padding=(10, 4), borderwidth=0, background=DARK["panel"], foreground=DARK["fg"])
    style.map("Popover.TButton", background=[("active", DARK["panel_alt"])])

    # Try to apply dark titlebar on Windows
    try:
        if sys.platform.startswith("win"):
            _apply_windows_dark_titlebar(root)
    except Exception:
        pass


def _apply_windows_dark_titlebar(root: tk.Misc) -> None:
    """Attempt to enable dark titlebar on Windows 10/11 via DwmSetWindowAttribute.

    Uses attributes 20 (DWMWA_USE_IMMERSIVE_DARK_MODE) or 19 for older builds.
    No-ops on failure.
    """
    try:
        import ctypes
        hwnd = root.winfo_id()
        DWMWA_USE_IMMERSIVE_DARK_MODE = 20
        DWMWA_USE_IMMERSIVE_DARK_MODE_BEFORE_20H1 = 19
        set_attr = ctypes.windll.dwmapi.DwmSetWindowAttribute
        value = ctypes.c_int(1)
        # Try modern first
        res = set_attr(ctypes.c_void_p(hwnd), ctypes.c_uint(DWMWA_USE_IMMERSIVE_DARK_MODE), ctypes.byref(value), ctypes.sizeof(value))
        if res != 0:
            # Fallback
            set_attr(ctypes.c_void_p(hwnd), ctypes.c_uint(DWMWA_USE_IMMERSIVE_DARK_MODE_BEFORE_20H1), ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass
