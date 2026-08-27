# Performance benchmarks

All benchmark inputs are deterministically generated from fictional templates.
No production trace is read or transformed.

## Tk load/render pipeline

Run the visible-window benchmark from the repository root:

```powershell
python scripts/benchmark_render.py --generate-lines 100000 --show-window --output benchmarks/render_windows_100k_2026-08-23.json
python scripts/benchmark_render.py --generate-lines 1000000 --show-window --output benchmarks/render_windows_1m_2026-08-23.json
```

The benchmark opens a real Tk window, loads a temporary synthetic trace through
the application controller, and measures read/decode, incremental parsing,
first paint, total readiness, runner work-slice duration, and a 5 ms Tk
heartbeat. The heartbeat includes operating-system and unrelated Tk scheduling
delays, so the runner's maximum work-slice duration is the direct callback
guardrail measurement.

### Visible-window baseline: 2026-08-23

Environment: CPython 3.13.5, Tk 8.6, Windows 11, six logical CPUs, Intel64
Family 6 Model 158. Each row is one measured run, so these are evidence and
diagnostics rather than statistically stable regression thresholds.

| Lines | UTF-8 size | First paint | Parse | Ready | Max work slice | Result |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 100,000 | 8,216,064 bytes | 58.5 ms | 1.599 s | 2.653 s | 10.7 ms | Meets <200 ms paint and 8--12 ms slice guardrails |
| 1,000,000 | 82,165,888 bytes | 334.7 ms | 14.854 s | 17.219 s | 61.3 ms | Misses both guardrails; million-line responsiveness is not claimed |

The million-line ceiling is caused by whole-file read/decode before first
insertion and increasingly expensive accumulation of disjoint Tk tag ranges.
Automatic pipetting presentation is deferred above 250,000 lines. A future
viewport-driven tagging design is tracked separately rather than hidden by the
100,000-line result.

Raw records: `render_windows_100k_2026-08-23.json` and
`render_windows_1m_2026-08-23.json`.

## Pure parser

Run the privacy-safe benchmark from the repository root:

```powershell
python -m scripts.benchmark_parser --lines 100000 1000000 --trials 1
```

The command generates data in memory and measures only the deterministic pure
parser. It does not measure Tk text insertion, tag application, first paint,
scrolling, or an end-user debugging task. Results therefore must not be used as
a GUI responsiveness or time-savings claim.

Checked-in JSON results record Python, operating system, CPU metadata, UTF-8
corpus size, line and block counts, and parser throughput. Regenerate results
when the parser or benchmark hardware changes.

## Baseline: 2026-08-23

Environment: CPython 3.13.14, Windows 11, six logical CPUs, Intel64 Family 6
Model 158. Each checked-in large-corpus result uses one measured parser trial;
use three or more trials for regression decisions.

| Lines | UTF-8 size | Blocks | Parser time | Throughput |
| ---: | ---: | ---: | ---: | ---: |
| 100,000 | 8,116,064 bytes | 1,563 | 1.518 s | 65,858 lines/s |
| 1,000,000 | 81,165,888 bytes | 15,625 | 18.050 s | 55,402 lines/s |

The raw record is in `parser_windows_2026-08-23.json`. The pure-parser and Tk
records were captured with different patch versions of CPython 3.13; consult
each JSON file before making comparisons.
