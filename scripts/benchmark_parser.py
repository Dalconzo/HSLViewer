"""Benchmark deterministic parsing on generated, privacy-safe log lines.

This measures text generation plus the pure parser separately. It does not
measure Tk insertion, tag application, first paint, or interactive rendering.
"""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import platform
import statistics
import sys
from time import perf_counter
from typing import Iterator, Sequence

from hslviewer.parser import parse_log_text


@dataclass(frozen=True)
class BenchmarkResult:
    """Serializable measurements for one generated corpus size."""

    line_count: int
    utf8_bytes: int
    block_count: int
    generation_seconds: float
    parse_seconds_median: float
    parse_seconds_trials: tuple[float, ...]
    parse_lines_per_second: float
    categories: dict[str, int]


def generate_lines(line_count: int) -> Iterator[str]:
    """Yield deterministic synthetic lines spanning all viewer categories."""

    templates = (
        "SYSTEM : Initialize synthetic module - complete",
        "USER : Trace - complete; synthetic benchmark checkpoint",
        "Microlab STAR : Aspirate - complete; channel 1: SYNTH_SOURCE, A1, 10.0 uL",
        "SYSTEM : CO-RE Grip : Get synthetic plate - complete; Barcode: SYNTH-BENCH",
        "SYSTEM : HSLHamHeaterShakerLib - StartShaker - complete; USB node (7)",
        "WARNING : Synthetic benchmark warning",
    )
    lines_per_category_block = 64
    for index in range(line_count):
        day_offset, seconds = divmod(index, 24 * 60 * 60)
        hour, seconds = divmod(seconds, 3600)
        minute, second = divmod(seconds, 60)
        template_index = (index // lines_per_category_block) % len(templates)
        yield (
            f"2026-01-{15 + day_offset:02d} "
            f"{hour:02d}:{minute:02d}:{second:02d}> {templates[template_index]}"
        )


def run_benchmark(line_count: int, trials: int) -> BenchmarkResult:
    """Generate and repeatedly parse one corpus size."""

    generation_started = perf_counter()
    text = "\n".join(generate_lines(line_count)) + "\n"
    generation_seconds = perf_counter() - generation_started
    utf8_bytes = len(text.encode("utf-8"))

    durations: list[float] = []
    parsed = None
    for _trial in range(trials):
        started = perf_counter()
        parsed = parse_log_text(text)
        durations.append(perf_counter() - started)
    assert parsed is not None
    median_seconds = statistics.median(durations)
    categories = dict(sorted(Counter(parsed.categories).items()))
    return BenchmarkResult(
        line_count=line_count,
        utf8_bytes=utf8_bytes,
        block_count=len(parsed.blocks),
        generation_seconds=round(generation_seconds, 6),
        parse_seconds_median=round(median_seconds, 6),
        parse_seconds_trials=tuple(round(value, 6) for value in durations),
        parse_lines_per_second=round(line_count / median_seconds, 1),
        categories=categories,
    )


def environment_metadata() -> dict[str, str | int | None]:
    """Return the runtime and hardware metadata needed to interpret results."""

    return {
        "python": sys.version.split()[0],
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "machine": platform.machine() or "unknown",
        "processor": platform.processor() or "unknown",
        "logical_cpu_count": os.cpu_count(),
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line options."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--lines",
        type=int,
        nargs="+",
        default=[100_000],
        help="generated corpus sizes (default: 100000)",
    )
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--output", type=Path, help="optional JSON result path")
    args = parser.parse_args(argv)
    if any(value <= 0 for value in args.lines):
        parser.error("--lines values must be positive")
    if args.trials <= 0:
        parser.error("--trials must be positive")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    """Run requested benchmarks and print machine-readable JSON."""

    args = parse_args(argv)
    payload = {
        "scope": "pure parser only; Tk render and first paint are not measured",
        "environment": environment_metadata(),
        "results": [asdict(run_benchmark(size, args.trials)) for size in args.lines],
    }
    rendered = json.dumps(payload, indent=2, sort_keys=True)
    print(rendered)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
