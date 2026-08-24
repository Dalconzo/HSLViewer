from __future__ import annotations

import json
from pathlib import Path


def state_path(app) -> Path | None:
    try:
        return app.filepath.with_suffix(app.filepath.suffix + ".state.json") if app.filepath else None
    except Exception:
        return None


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
        "outline": app.outline_visible,
        "color_summ": app.colorize_summaries,
        "stripes": app.show_collapsed_stripes,
        "focus_summary_colors": app.focus_summary_colors_exclusive,
        "geometry": app.root.geometry(),
    }
    try:
        sp.write_text(json.dumps(st, indent=2), encoding="utf-8")
    except Exception:
        pass


def load(app) -> None:
    sp = state_path(app)
    if not sp or not sp.exists():
        return
    try:
        st = json.loads(sp.read_text(encoding="utf-8"))
    except Exception:
        return
    # Fonts / zoom
    try:
        z = int(st.get("zoom", app.base_font_size))
        app.base_font_size = z
        app.base_font.configure(size=z)
        app.bold_font.configure(size=z)
        app.italic_font.configure(size=z)
        app.gutter_font.configure(size=max(8, z - 1))
    except Exception:
        pass
    # Booleans / options
    app.compact_lines = bool(st.get("compact", False))
    app.focus_category = st.get("focus")
    app.hidden_categories = set(st.get("hidden", []))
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
        except Exception:
            pass

