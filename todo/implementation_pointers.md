# Implementation Pointers & Quick Wins

## Summary Coloring
- Configure `summary_text` and per‑category `summary_cat_<slug>` tags to apply rule colors to inline summaries.
- Optional: with `focus_summary_colors_exclusive` and a focus category, remove non‑focused `summary_cat_*` tags from collapsed lines to dim other summaries.

## Focus Dimming
- Tag `dim_all` to meaningfully dim non‑focused content.

## CommandBar (Custom Menu)
- Dark `ttk.Frame` hosting `ttk.Menubutton`‑driven popovers; replace native `tk.Menu`.

## Panels Polish
- Use `ttk.Entry`/`ttk.Button`; add a subtle status label for match counts; unify spacing.

## Time Index
- `_build_time_index()` to populate `line_times` and `line_tod_seconds`; panels consume this index.

## Lazy/Tagging Pipeline
- Split initial pass into background classification (chunks via `after`), initial viewport tagging, then idle expansion.
- Compute and cache summaries on‑demand during collapse; avoid upfront work on huge blocks.

## Understanding Changes
- Collapsed stripes: no count badges.
- USER Trace: auto summaries suppressed; Jump palette shows cleaned trace text (no framing chars).
- Summary colors: per‑category coloring for inline summary text via `summary_cat_*` tags.

## Known Gaps / Quick Wins
- Gutter expand glyph shows mojibake when expanded; swap to a standard minus '-' for crisp UI.
- Go To time references `line_times`/`line_tod_seconds` but may not be built; implement index build.
- Some controls still use `tk.*`; migrate interactive controls to ttk to avoid light artifacts.
