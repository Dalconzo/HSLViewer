# Performance Pipeline

## Implemented slice (2026-08-23)
- Read/decode runs in a worker; Tk insertion, deterministic parsing, category
  tagging, and pipetting presentation run through an 8 ms time-sliced runner.
- The incremental parser shares exact semantics with the batch parser and
  produces the timestamp index in the same pass.
- Block summaries are computed on first collapse and cached. Unique elision
  tags are created only when a block is hidden or collapsed.
- Automatic pipetting presentation is deferred above 250,000 lines and skipped
  for individual blocks above 2,000 lines.
- Load actions are generation-scoped, cancellable, and ignore stale worker or
  event-loop callbacks.
- Expected state, Tk, parsing, and file errors are handled specifically; the two
  remaining broad handlers are documented event-loop/worker isolation
  boundaries.

## Guardrails
- First paint target: <200ms on typical logs; enrich progressively after.
- Avoid blocking the Tk mainloop; prefer `after()` scheduling for chunked work.
- Keep pure logic in non‑UI modules for testability; UI only orchestrates.

## Metrics & QA
- `LoadMetrics` records read, parse, first-paint, ready, chunk-count, and maximum
  work-slice timings.
- A real visible-window Tk benchmark records a 58.5 ms first paint and 10.7 ms
  maximum slice at 100,000 lines, meeting both guardrails on the recorded host.
- The 1,000,000-line run records a 334.7 ms first paint and 61.3 ms maximum
  slice. Million-line responsiveness remains a tracked stretch problem.
- See `benchmarks/README.md` and the linked JSON records for method and hardware.

## Remaining ceiling
- Stream or stage read/decode so first paint does not wait for all input bytes.
- Replace whole-document accumulation of disjoint Tk tag ranges with
  viewport-driven tagging plus lookahead.
- Time-slice bulk collapse/expand/hide/show and broad search operations at the
  million-line scale.
