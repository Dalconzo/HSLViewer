# HSLViewer — Engineering Approach & Standards

## Purpose
Defines how we build HSLViewer: principles, architecture boundaries, quality bars, and practices that keep the code concise, legible, and enterprise‑grade. Roadmaps, feature specs, and progress live under `todo/`.

## Principles
- Clarity first: small, focused functions; explicit naming; minimal state.
- Typed and documented: add type hints and clear docstrings for public APIs.
- Separation of concerns: pure domain logic isolated from UI; UI remains thin and composable.
- Performance by design: never block the Tk mainloop; prefer incremental and lazy computation.
- Accessibility and usability: keyboard navigation, clear focus states, adequate contrast.
- Reliability and observability: graceful error handling, consistent logging, light instrumentation.
- Cross‑platform safety: guard platform‑specific APIs; degrade gracefully when unavailable.

## Architecture Boundaries
- Domain logic: parsing, classification, block ranges, summarization as pure, testable functions.
- Controllers: orchestrate state and events (search, panels) with minimal presentation knowledge.
- UI layer: ttk‑based components with centralized theming; no business logic in widgets.
- Scheduling: use `after()` for background work; throttle/coalesce redraws; avoid long callbacks.
- Indexes and caches: build once, reuse across features; prefer indices over repeated regex scans.

## Code Style & Conventions
- Types: annotate inputs/outputs; use `dataclass`/`NamedTuple` for structured data.
- Naming: descriptive identifiers; avoid one‑letter names; consistent verb‑noun handlers.
- Size: functions ~40 lines max; extract helpers for branching/loops.
- Errors: fail fast with actionable messages; handle expected edge cases locally.
- Logging: structured messages with context; avoid noisy logs in hot paths.
- UI: use ttk for interactive controls; centralize tag/style configuration; theme via tokens.

## Performance Guardrails
- First paint ≤ 200ms on typical logs; enrich progressively afterward.
- Time‑slice heavy work into ≤ 8–12ms chunks using `after()`.
- Minimize Text widget ops; batch tag changes; compute for visible ranges + small lookahead.
- Avoid O(n²) scans; prefer single‑pass indexing and reuse.

## Testing & QA
- Unit tests for pure modules (parsing, blocks, summarizers, metrics).
- Integration tests for search navigation, collapse/expand, gutter redraw throttling.
- Sample corpora (small/medium/large) to validate responsiveness and correctness.
- Track metrics for load/search latencies; prevent regressions with thresholds.

## Release & Change Management
- Small, reviewable changes with clear acceptance criteria.
- Feature toggles for risky UI; safe fallbacks when disabled.
- Versioned releases with CHANGELOG entries; opt‑in experiments behind flags.

## Collaboration Workflow
- Write/update a `todo/*.md` item for any feature work; keep it concise and scoped.
- Maintain `todo/progress_log.md` for notable milestones and decisions.
- Prefer refactors that reduce complexity; document rationale when behavior changes.

## Beads Issue Tracking
- Use the project-local tracker explicitly: `bd --db .beads/beads.db --no-daemon ready`.
- Set an issue to `in_progress` before implementation and close it only after its
  acceptance criteria and relevant checks pass.
- Record newly discovered work as a child of the relevant epic and add blockers
  with `bd dep add` instead of relying on an unstructured checklist.
- Do not use or modify a user-level Beads database for repository work.
- Keep `.beads/issues.jsonl` in version control; the SQLite database is local-only.

## Where to Find Feature Specs
- Public Release: `todo/public_launch.md`
- UI Modernization: `todo/ui_modernization.md`
- Performance Pipeline: `todo/performance_pipeline.md`
- Search Optimizations: `todo/search_optimizations.md`
- Rollout & Acceptance: `todo/rollout_plan.md`
- Implementation Pointers: `todo/implementation_pointers.md`
- Additional initiatives: `todo/step_timing.md`, `todo/multi_run_stitching.md`, `todo/multi_file_search.md`, `todo/cross_run_analysis.md`
