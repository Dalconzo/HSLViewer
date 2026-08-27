# Rollout Plan

## Phases
1) Theme foundation
   - Enforce centralized light/dark tokens everywhere; synchronize the native
     Windows titlebar with the active appearance.
   - Ensure ttk widgets exclusively for controls (checkboxes, comboboxes, etc.).
2) Custom CommandBar
   - Replace native menubar with a styled bar and dark popovers.
3) Panels polish
   - Restyle Find / Go To / Jump with consistent theme-aware UI and spacing;
     add match counts in Find.
4) Lazy/tagging pipeline
   - Background parse + chunked tagging; cache summaries on collapse.
5) Search optimizations
   - Lazy next/prev; mass‑tag only for Find All/Mark All.
6) Step timing (conceptual + program)
   - Normalize traces into start/end events; compute nested durations; surface timings in UI and export CSV/JSON.
   - See `todo/step_timing.md`.
7) Multi‑run ingestion & stitching
   - Load multiple files as runs; stitch by timestamp into a virtual timeline with scope toggles.
   - See `todo/multi_run_stitching.md`.
8) Multi‑file / multi‑run search
   - Add search scope selector; grouped results; next/prev across files.
   - See `todo/multi_file_search.md`.
9) Cross‑run analysis
   - Compare key events and step durations across runs; flag timepoint deviations.
   - See `todo/cross_run_analysis.md`.
10) Metrics & QA
   - Instrument load/search latencies; validate UI on large inputs; track regressions.

## Acceptance Criteria
- No light elements remain (titlebar, menu, scrollbars, toggles) in dark mode.
- Smooth first paint (<200ms on typical logs; progressive enrichment after).
- Find Next/Prev correctness across collapsed blocks (no regressions).
- Collapsed stripes do NOT display count badges.
- Consistent padding/hover/focus styles across components.
- Step durations compute correctly for well‑formed start/end pairs; malformed pairs are flagged without UI stalls.
- Multi‑run timeline maintains stable ordering; scope changes update UI without glitches.
- Multi‑file search navigates across file boundaries and respects caps for very large result sets.
- Cross‑run analysis reports mismatches and timing deltas clearly, with links to source.
