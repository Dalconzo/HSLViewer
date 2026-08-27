from __future__ import annotations

import ctypes
import sys
import tkinter as tk
from collections.abc import Mapping
from typing import Literal, cast
from tkinter import ttk


ThemeName = Literal["dark", "light"]
Palette = Mapping[str, str]

# Fonts
DEFAULT_FONT_FAMILY = "Consolas"
DEFAULT_FONT_SIZE = 11
DEFAULT_THEME: ThemeName = "dark"


# Surface and semantic colors are kept together so a runtime theme change can
# update every Tk surface and text tag without rebuilding the document.
DARK: dict[str, str] = {
    "bg": "#0e1116",
    "fg": "#e6edf3",
    "panel": "#11161d",
    "panel_alt": "#0b0f14",
    "border": "#2b3138",
    "border_soft": "#20252b",
    "accent_dim": "#264f78",
    "selection": "#2a2f36",
    "muted": "#8b949e",
    "gutter_bg": "#0c1015",
    "gutter_fg": "#8b949e",
    "danger": "#ff7b72",
    "search_hit_bg": "#343b45",
    "search_current_bg": "#4c5270",
    "mark_bg": "#3a3a15",
    "hover_bg": "#161b22",
    "pipette_lab_fg": "#8ab8ff",
    "pipette_src_fg": "#79c0ff",
    "pipette_dst_fg": "#9dd6ff",
    "pipette_volume_fg": "#d2a8ff",
    "pipette_row_even": "#111a28",
    "pipette_row_odd": "#0d1521",
    "tree_bg": "#0b121d",
    "tree_fg": "#e6edf3",
    "tree_sel_bg": "#1f4060",
    "tree_sel_fg": "#ffffff",
    "tree_hdr_bg": "#151d29",
    "tree_hdr_fg": "#e6edf3",
    "category_critical": "#ff7b72",
    "category_user_trace": "#7ee787",
    "category_pipetting": "#58a6ff",
    "category_gripper": "#ffb86c",
    "category_hsl": "#d2a8ff",
    "category_system": "#8b949e",
}

LIGHT: dict[str, str] = {
    "bg": "#ffffff",
    "fg": "#1f2328",
    "panel": "#f6f8fa",
    "panel_alt": "#eaeef2",
    "border": "#d0d7de",
    "border_soft": "#afb8c1",
    "accent_dim": "#c7ddf8",
    "selection": "#b6d7fe",
    "muted": "#57606a",
    "gutter_bg": "#f3f5f7",
    "gutter_fg": "#57606a",
    "danger": "#cf222e",
    "search_hit_bg": "#dbeafe",
    "search_current_bg": "#adcdf5",
    "mark_bg": "#fff1a8",
    "hover_bg": "#eef2f6",
    "pipette_lab_fg": "#0550ae",
    "pipette_src_fg": "#0969da",
    "pipette_dst_fg": "#0a3069",
    "pipette_volume_fg": "#6639ba",
    "pipette_row_even": "#fcfdff",
    "pipette_row_odd": "#f5f7f9",
    "tree_bg": "#fbfcfd",
    "tree_fg": "#1f2328",
    "tree_sel_bg": "#0969da",
    "tree_sel_fg": "#ffffff",
    "tree_hdr_bg": "#e7ebef",
    "tree_hdr_fg": "#1f2328",
    "category_critical": "#cf222e",
    "category_user_trace": "#116329",
    "category_pipetting": "#0969da",
    "category_gripper": "#855400",
    "category_hsl": "#6639ba",
    "category_system": "#57606a",
}

PALETTES: dict[ThemeName, dict[str, str]] = {"dark": DARK, "light": LIGHT}

_CATEGORY_KEYS = {
    "Critical": "category_critical",
    "USER Trace": "category_user_trace",
    "Pipetting": "category_pipetting",
    "CO-RE Gripper": "category_gripper",
    "Heater/Shaker (HSL)": "category_hsl",
    "System/Other": "category_system",
}


def normalize_theme_name(value: object) -> ThemeName:
    """Return a supported theme name, falling back to the project default."""

    return cast(ThemeName, value) if value in PALETTES else DEFAULT_THEME


def palette_for(theme_name: object) -> dict[str, str]:
    """Return the immutable-by-convention palette for ``theme_name``."""

    return PALETTES[normalize_theme_name(theme_name)]


def category_color(palette: Palette, category: str, fallback: str) -> str:
    """Return the semantic color for a built-in category.

    Extension rules keep their declared fallback color because the core theme
    cannot infer the intended semantics of a third-party rule.
    """

    key = _CATEGORY_KEYS.get(category)
    return palette.get(key, fallback) if key else fallback


def color_mapping(old_palette: Palette, new_palette: Palette) -> dict[str, str]:
    """Map exact old palette values to their new-theme counterparts."""

    return {
        old_value.lower(): new_palette[key]
        for key, old_value in old_palette.items()
        if key in new_palette
    }


def apply_base_style(
    root: tk.Misc,
    palette: Palette = DARK,
    *,
    dark_titlebar: bool = True,
) -> None:
    """Apply the centralized ttk styles for one appearance palette."""

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    for widget_class in (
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
            widget_class,
            background=palette["panel"],
            foreground=palette["fg"],
            bordercolor=palette["border"],
            relief="flat",
        )

    _configure_buttons(style, palette)
    _configure_inputs(style, palette)
    _configure_checkbuttons(style, palette)
    _configure_layout_styles(style, palette)
    _configure_option_database(root, palette)

    apply_window_titlebar(root, dark_titlebar)


def _configure_buttons(style: ttk.Style, palette: Palette) -> None:
    style.configure("TButton", padding=(10, 4), borderwidth=0)
    style.map(
        "TButton",
        background=[("!disabled", palette["panel"]), ("active", palette["panel_alt"])],
        relief=[("pressed", "sunken")],
        foreground=[("disabled", palette["muted"]), ("!disabled", palette["fg"])],
    )
    for style_name in ("CommandBar.TButton", "Dialog.TButton"):
        style.configure(
            style_name,
            padding=(8, 4),
            borderwidth=0,
            background=palette["panel"],
            foreground=palette["fg"],
        )
        style.map(
            style_name,
            background=[
                ("active", palette["border_soft"]),
                ("!disabled", palette["panel"]),
            ],
            relief=[("pressed", "sunken")],
            foreground=[
                ("disabled", palette["muted"]),
                ("!disabled", palette["fg"]),
            ],
        )
    style.configure(
        "Popover.TButton",
        padding=(10, 4),
        borderwidth=0,
        background=palette["panel"],
        foreground=palette["fg"],
    )
    style.map("Popover.TButton", background=[("active", palette["panel_alt"])])


def _configure_inputs(style: ttk.Style, palette: Palette) -> None:
    style.configure(
        "TEntry",
        fieldbackground=palette["bg"],
        foreground=palette["fg"],
        insertcolor=palette["fg"],
        bordercolor=palette["border"],
        selectbackground=palette["selection"],
        selectforeground=palette["fg"],
    )
    style.configure(
        "TCombobox",
        fieldbackground=palette["bg"],
        foreground=palette["fg"],
        background=palette["panel"],
        bordercolor=palette["border"],
        arrowcolor=palette["fg"],
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", palette["bg"]), ("active", palette["bg"])],
        selectbackground=[("readonly", palette["selection"])],
        selectforeground=[("readonly", palette["fg"])],
    )


def _configure_option_database(root: tk.Misc, palette: Palette) -> None:
    """Theme Tk-owned popdowns that ttk does not expose through Style."""

    options = {
        "*TCombobox*Listbox.background": palette["bg"],
        "*TCombobox*Listbox.foreground": palette["fg"],
        "*TCombobox*Listbox.selectBackground": palette["selection"],
        "*TCombobox*Listbox.selectForeground": palette["fg"],
    }
    for pattern, value in options.items():
        try:
            root.option_add(pattern, value, "widgetDefault")
        except tk.TclError:
            continue


def _configure_checkbuttons(style: ttk.Style, palette: Palette) -> None:
    style.map(
        "TCheckbutton",
        background=[
            ("selected", palette["panel"]),
            ("active", palette["panel_alt"]),
            ("!selected", palette["panel"]),
        ],
        foreground=[("disabled", palette["muted"]), ("!disabled", palette["fg"])],
    )
    for style_name, active_color in (
        ("CommandBar.TCheckbutton", palette["border_soft"]),
        ("Popover.TCheckbutton", palette["panel_alt"]),
    ):
        style.configure(
            style_name,
            background=palette["panel"],
            foreground=palette["fg"],
        )
        style.map(
            style_name,
            background=[
                ("active", active_color),
                ("selected", palette["panel"]),
            ],
            foreground=[
                ("disabled", palette["muted"]),
                ("!disabled", palette["fg"]),
            ],
        )


def _configure_layout_styles(style: ttk.Style, palette: Palette) -> None:
    style.configure(
        "TPanedwindow",
        background=palette["panel"],
        bordercolor=palette["border"],
        relief="flat",
    )
    style.configure("TSeparator", background=palette["border"])
    for orientation in ("Vertical", "Horizontal"):
        style_name = f"{orientation}.TScrollbar"
        style.configure(
            style_name,
            background=palette["panel"],
            troughcolor=palette["panel_alt"],
            bordercolor=palette["border"],
            arrowcolor=palette["fg"],
        )
        style.map(
            style_name,
            background=[
                ("!disabled", palette["panel"]),
                ("active", palette["panel_alt"]),
            ],
        )


def retheme_widget_tree(
    root: tk.Misc,
    old_palette: Palette,
    new_palette: Palette,
    *,
    dark_titlebar: bool | None = None,
) -> None:
    """Replace exact palette colors on existing Tk widgets and canvases."""

    mapping = color_mapping(old_palette, new_palette)
    for widget in _walk_widgets(root):
        if dark_titlebar is not None and isinstance(widget, (tk.Tk, tk.Toplevel)):
            apply_window_titlebar(widget, dark_titlebar)
        _retheme_widget_options(widget, mapping)
        if isinstance(widget, tk.Canvas):
            _retheme_canvas_items(widget, mapping)
        elif isinstance(widget, ttk.Combobox):
            _retheme_combobox_popdown(widget, new_palette)


def _walk_widgets(root: tk.Misc):
    yield root
    children = tuple(getattr(root, "children", {}).values())
    for child in children:
        yield from _walk_widgets(child)


def _retheme_widget_options(widget: tk.Misc, mapping: Mapping[str, str]) -> None:
    color_options = (
        "background",
        "foreground",
        "activebackground",
        "activeforeground",
        "disabledforeground",
        "highlightbackground",
        "highlightcolor",
        "insertbackground",
        "selectbackground",
        "selectforeground",
        "troughcolor",
    )
    try:
        supported = set(widget.keys())
    except tk.TclError:
        return
    updates: dict[str, str] = {}
    for option in color_options:
        if option not in supported:
            continue
        try:
            current = str(widget.cget(option)).lower()
        except tk.TclError:
            continue
        if current in mapping:
            updates[option] = mapping[current]
    if updates:
        try:
            widget.configure(**updates)
        except tk.TclError:
            pass


def _retheme_canvas_items(canvas: tk.Canvas, mapping: Mapping[str, str]) -> None:
    try:
        item_ids = canvas.find_all()
    except tk.TclError:
        return
    for item_id in item_ids:
        updates: dict[str, str] = {}
        for option in ("fill", "outline"):
            try:
                current = str(canvas.itemcget(item_id, option)).lower()
            except tk.TclError:
                continue
            if current in mapping:
                updates[option] = mapping[current]
        if updates:
            try:
                canvas.itemconfigure(item_id, **updates)
            except tk.TclError:
                pass


def _retheme_combobox_popdown(combobox: ttk.Combobox, palette: Palette) -> None:
    """Update the Tk-owned listbox behind an existing ttk combobox."""

    try:
        popdown = combobox.tk.call("ttk::combobox::PopdownWindow", str(combobox))
        listbox = f"{popdown}.f.l"
        combobox.tk.call(
            listbox,
            "configure",
            "-background",
            palette["bg"],
            "-foreground",
            palette["fg"],
            "-selectbackground",
            palette["selection"],
            "-selectforeground",
            palette["fg"],
        )
    except tk.TclError:
        pass


def contrast_ratio(foreground: str, background: str) -> float:
    """Return the WCAG contrast ratio for two six-digit hex colors."""

    lighter = max(_relative_luminance(foreground), _relative_luminance(background))
    darker = min(_relative_luminance(foreground), _relative_luminance(background))
    return (lighter + 0.05) / (darker + 0.05)


def _relative_luminance(color: str) -> float:
    value = color.removeprefix("#")
    if len(value) != 6:
        raise ValueError(f"Expected a six-digit hex color, got {color!r}")
    channels = [int(value[index : index + 2], 16) / 255 for index in (0, 2, 4)]
    linear = [
        channel / 12.92
        if channel <= 0.04045
        else ((channel + 0.055) / 1.055) ** 2.4
        for channel in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def apply_window_titlebar(root: tk.Misc, enabled: bool) -> None:
    """Request a dark or light native Windows titlebar, degrading safely."""

    if not sys.platform.startswith("win"):
        return
    try:
        hwnd = root.winfo_id()
        set_attribute = ctypes.windll.dwmapi.DwmSetWindowAttribute
        value = ctypes.c_int(int(enabled))
        result = set_attribute(
            ctypes.c_void_p(hwnd),
            ctypes.c_uint(20),
            ctypes.byref(value),
            ctypes.sizeof(value),
        )
        if result != 0:
            set_attribute(
                ctypes.c_void_p(hwnd),
                ctypes.c_uint(19),
                ctypes.byref(value),
                ctypes.sizeof(value),
            )
    except (AttributeError, OSError, RuntimeError, tk.TclError, ctypes.ArgumentError):
        pass
