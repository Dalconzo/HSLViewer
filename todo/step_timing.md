# Step Timing (Conceptual + Program)

## Goal
Compute durations for meaningful, hierarchical steps (conceptual and program-level), and surface them in the UI and exports.

## Scope
- Normalize heterogeneous log lines into start/end events with names, categories, timestamps.
- Support nested steps and aggregate totals.

## Normalized Schema
Fields: `RunId`, `EventId`, `ParentId`, `StepName`, `Phase` (`start`|`end`), `Ts`, `Level`, `Category`, `Attrs` (dict).

## Behavior
- Pair start/end events; handle nesting and concurrent steps.
- Flag malformed or unmatched pairs; never block UI.

## UI Surfaces
- Per-line hover: show step context and elapsed.
- Collapsed block suffix: optional timing summary.
- Panel: compact list of top steps by duration with filters.

## Exports
- CSV/JSON of per-step durations with RunId and hierarchy path.

## Acceptance Criteria
- Given well-formed pairs, durations compute correctly across nested steps and collapsed ranges.
- Malformed pairs are clearly flagged without breaking rendering.

## Implementation Pointers
- Modules: `hslviewer/trace.py` (schema + normalizers), `hslviewer/metrics.py` (pairing + duration calc).
- Indexing: reuse `line_times`/`line_tod_seconds`; map text index -> (RunId, file, line).
- Perf: stream-parse and compute in chunks via `after()`; cache results.

## Integration Notes (`hslviewer` package)
- While migrating, emit normalized events alongside original lines to seed timing without breaking current parsing.
- Provide a helper to batch-load multiple files with a default `RunId` per file.

## Open Questions
- Canonical step naming: glossary + mapping for legacy names?
- Minimum viable formatter set for current logs?
