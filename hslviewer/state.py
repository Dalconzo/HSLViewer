from __future__ import annotations

import json
from pathlib import Path
import tkinter as tk


class StateError(RuntimeError):
    """Raised when per-log settings cannot be read or written."""


_DEFAULTS = {
    "zoom": 11,
    "compact": False,
    "focus": None,
    "hidden": [],
    "hover": True,
    "outline": False,
    "color_summ": True,
    "stripes": True,
    "focus_summary_colors": True,
}


def state_path(app) -> Path | None:
    filepath = getattr(app, "filepath", None)
    return filepath.with_suffix(filepath.suffix + ".state.json") if filepath else None


def save(app) -> None:
    sp = state_path(app)
    if not sp:
        return
    st = {
        "zoom": app.base_font_size,
        "compact": app.compact_lines,
        "focus": app.focus_category,
        "hidden": sorted(app.hidden_categories),
        "hover": app.hover_enabled,
        "outline": getattr(app, "outline_visible", False),
        "color_summ": app.colorize_summaries,
        "stripes": app.show_collapsed_stripes,
        "focus_summary_colors": app.focus_summary_colors_exclusive,
        "geometry": app.root.geometry(),
    }
    try:
        sp.write_text(json.dumps(st, indent=2), encoding="utf-8")
    except OSError as exc:
        raise StateError(f"Unable to save settings to '{sp}': {exc}") from exc


def load(app) -> bool:
    sp = state_path(app)
    if not sp or not sp.exists():
        _apply_settings(app, _DEFAULTS)
        return False
    try:
        st = json.loads(sp.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise StateError(f"Unable to load settings from '{sp}': {exc}") from exc
    if not isinstance(st, dict):
        raise StateError(f"Settings in '{sp}' must be a JSON object")
    _apply_settings(app, {**_DEFAULTS, **st})
    return True


def reset(app) -> None:
    """Apply default per-log settings without reading or writing a sidecar."""

    _apply_settings(app, _DEFAULTS)


def _apply_settings(app, st: dict) -> None:
    """Apply validated settings values to an application instance."""

    hidden = st.get("hidden", [])
    if not isinstance(hidden, (list, tuple, set)) or not all(
        isinstance(value, str) for value in hidden
    ):
        raise StateError("The 'hidden' setting must be a list of category names")
    focus = st.get("focus")
    if focus is not None and not isinstance(focus, str):
        raise StateError("The 'focus' setting must be a category name or null")

    # Fonts / zoom
    try:
        z = int(st.get("zoom", app.base_font_size))
        app.base_font_size = z
        app.base_font.configure(size=z)
        app.bold_font.configure(size=z)
        app.italic_font.configure(size=z)
        app.gutter_font.configure(size=max(8, z - 1))
    except (TypeError, ValueError):
        z = int(_DEFAULTS["zoom"])
        app.base_font_size = z
        app.base_font.configure(size=z)
        app.bold_font.configure(size=z)
        app.italic_font.configure(size=z)
        app.gutter_font.configure(size=max(8, z - 1))
    # Booleans / options
    app.compact_lines = bool(st.get("compact", False))
    app.focus_category = focus
    app.hidden_categories = set(hidden)
    app.hover_enabled = bool(st.get("hover", True))
    app.outline_visible = bool(st.get("outline", False))
    app.colorize_summaries = bool(st.get("color_summ", True))
    app.show_collapsed_stripes = bool(st.get("stripes", True))
    app.focus_summary_colors_exclusive = bool(st.get("focus_summary_colors", True))
    # Geometry
    geom = st.get("geometry")
    if geom:
        try:
            app.root.geometry(geom)
        except (ValueError, RuntimeError, tk.TclError):
            return
