"""Measure the real Tk loading pipeline with a synthetic or supplied trace."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
from tempfile import TemporaryDirectory
from time import perf_counter
import tkinter as tk

from hslviewer.app import HighlighterApp

try:
    from scripts.benchmark_parser import generate_lines
except ModuleNotFoundError:  # Direct ``python scripts/benchmark_render.py`` use.
    from benchmark_parser import generate_lines


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TRACE = REPOSITORY_ROOT / "examples" / "synthetic_demo.trc"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path, default=DEFAULT_TRACE)
    parser.add_argument("--output", type=Path, help="optional JSON result path")
    parser.add_argument(
        "--generate-lines",
        type=int,
        metavar="COUNT",
        help="benchmark a temporary deterministic trace with COUNT lines",
    )
    parser.add_argument(
        "--show-window",
        action="store_true",
        help="show the window so first-paint timing includes an actual mapped window",
    )
    parser.add_argument("--timeout", type=float, default=120.0)
    return parser


def benchmark(path: Path, *, show_window: bool, timeout: float) -> dict:
    """Run one Tk load and return environment, latency, and heartbeat evidence."""

    root = tk.Tk()
    root.geometry("1280x800+100+80")
    if not show_window:
        root.withdraw()
    app = HighlighterApp(root, path.resolve())
    started_at = perf_counter()
    heartbeat_count = 0
    max_heartbeat_gap_ms = 0.0
    max_heartbeat_gap_by_phase: dict[str, float] = {}
    previous_heartbeat = started_at
    result: dict | None = None

    def heartbeat() -> None:
        nonlocal heartbeat_count, max_heartbeat_gap_ms, previous_heartbeat
        now = perf_counter()
        heartbeat_count += 1
        gap_ms = (now - previous_heartbeat) * 1000.0
        max_heartbeat_gap_ms = max(max_heartbeat_gap_ms, gap_ms)
        session = getattr(app, "_load_session", None)
        phase = session.phase if session is not None else "complete"
        max_heartbeat_gap_by_phase[phase] = max(
            max_heartbeat_gap_by_phase.get(phase, 0.0), gap_ms
        )
        previous_heartbeat = now
        root.after(5, heartbeat)

    def inspect_completion() -> None:
        nonlocal result
        if app.last_load_metrics is not None:
            result = _result_payload(
                app,
                path,
                show_window,
                heartbeat_count,
                max_heartbeat_gap_ms,
                max_heartbeat_gap_by_phase,
            )
            root.after_idle(root.destroy)
            return
        if perf_counter() - started_at >= timeout:
            root.destroy()
            return
        root.after(10, inspect_completion)

    root.after(5, heartbeat)
    root.after(10, inspect_completion)
    root.mainloop()
    if result is None:
        raise TimeoutError(f"Tk load did not finish within {timeout:g} seconds")
    return result


def _result_payload(
    app: HighlighterApp,
    path: Path,
    show_window: bool,
    heartbeat_count: int,
    max_heartbeat_gap_ms: float,
    max_heartbeat_gap_by_phase: dict[str, float],
) -> dict:
    assert app.last_load_metrics is not None
    return {
        "scope": "Tk insertion, deterministic parsing, tagging, and enrichment",
        "methodology": "one process, one trial; heartbeat scheduled every 5 ms",
        "window_visible": show_window,
        "environment": {
            "python": platform.python_version(),
            "tk": str(tk.TkVersion),
            "platform": platform.platform(),
            "processor": platform.processor(),
            "logical_cpu_count": os.cpu_count(),
        },
        "input": {
            "path": str(path.resolve()),
            "size_bytes": path.stat().st_size,
        },
        "load": app.last_load_metrics.as_dict(),
        "responsiveness": {
            "heartbeat_count": heartbeat_count,
            "max_heartbeat_gap_ms": round(max_heartbeat_gap_ms, 3),
            "max_heartbeat_gap_by_phase_ms": {
                phase: round(duration, 3)
                for phase, duration in sorted(max_heartbeat_gap_by_phase.items())
            },
        },
    }


def main() -> int:
    arguments = build_parser().parse_args()
    if arguments.generate_lines is not None and arguments.generate_lines <= 0:
        raise SystemExit("--generate-lines must be positive")
    if arguments.generate_lines is None:
        result = benchmark(
            arguments.path,
            show_window=arguments.show_window,
            timeout=arguments.timeout,
        )
    else:
        with TemporaryDirectory(prefix="hslviewer-render-") as directory:
            path = Path(directory) / "synthetic_render_benchmark.trc"
            path.write_text(
                "\n".join(generate_lines(arguments.generate_lines)) + "\n",
                encoding="utf-8",
            )
            result = benchmark(
                path,
                show_window=arguments.show_window,
                timeout=arguments.timeout,
            )
            result["input"]["path"] = "generated synthetic trace (temporary)"
            result["input"]["generated_line_count"] = arguments.generate_lines
            result["load"]["path"] = "generated synthetic trace (temporary)"
    rendered = json.dumps(result, indent=2)
    print(rendered)
    if arguments.output:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(rendered + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
