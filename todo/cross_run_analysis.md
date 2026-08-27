# Cross-Run Analysis (Errors & Timepoints)

## Goal
Compare runs for presence/absence of key events and timing deltas for named steps; highlight outliers and regressions.

## Behavior
- Define event keys and acceptable windows; flag deviations.
- Quick diff view of durations for selected steps across runs.
- Link findings to source lines and allow quick navigation.

## Acceptance Criteria
- Reports clearly indicate mismatches, deltas, and outliers with links back to lines.
- Works across varied run counts without UI stalls.

## Implementation Pointers
- Build on normalized events (`trace.py`) and step timings (`metrics.py`).
- Add comparators/summaries to `metrics.py` or `results.py`.
- UI: small Analysis view (or embed in Runs panel) with filters and copy/export.

## Open Questions
- Baseline selection (best run, previous, median)?
- Threshold configuration per category/step.
