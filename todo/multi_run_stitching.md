# Multi-Run Ingestion & Stitching

## Goal
Load multiple run files, retain provenance, and stitch by timestamp into a coherent timeline with scope controls.

## Data Model
- `RunCollection`: holds runs/files, per-run indices, and view mapping (view line -> (RunId, file, line)).

## Behavior
- Stable ordering by (timestamp, then source order) to avoid jitter.
- Scope toggle: `current file | all files | selected runs`.

## Acceptance Criteria
- Mixed files load without blocking; UI remains responsive.
- Switching scope updates counts/search/gutter consistently.

## Implementation Pointers
- Module: `hslviewer/multifile.py` (RunCollection, stitching, scope filters).
- Indexing: build per-run `line_times`/`line_tod_seconds` once at parse; share with panels.
- UI: add a `Runs` panel (manage loaded files, filters, scope selector).
- Perf: stream parse; interleave with UI via `after()`; summarize as you go.

## Open Questions
- Clock skew and per-run offset calibration?
- RunId naming conventions and collision handling.
