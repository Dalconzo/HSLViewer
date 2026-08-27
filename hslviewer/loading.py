"""Infrastructure for responsive, measurable document loading.

The worker-facing result objects contain no Tk state. ``TimeSlicedRunner`` is
toolkit-agnostic so scheduling and cancellation can be tested without a
graphical display.
"""

from __future__ import annotations

from dataclasses import dataclass
import gc
from pathlib import Path
from time import perf_counter
from typing import Callable, Protocol

from .parser import ParsedLog, decode_log_bytes, parse_log_lines
from .pipetting import PipettingBlockPresentation, build_pipetting_presentation


class Scheduler(Protocol):
    """Small subset of a Tk-compatible scheduler used by the runner."""

    def after(self, delay_ms: int, callback: Callable[[], None]) -> object:
        """Schedule *callback* and return an opaque cancellation handle."""

    def after_cancel(self, handle: object) -> None:
        """Cancel a previously scheduled callback."""


@dataclass(frozen=True)
class DocumentRead:
    """Decoded lines made available before full parsing completes."""

    generation: int
    path: Path
    lines: tuple[str, ...]
    byte_size: int
    started_at: float
    completed_at: float


@dataclass(frozen=True)
class DocumentParsed:
    """Fully parsed document and optional presentation enrichment."""

    generation: int
    path: Path
    parsed_log: ParsedLog
    pipetting: tuple[PipettingBlockPresentation, ...]
    started_at: float
    completed_at: float


@dataclass(frozen=True)
class DocumentLoadFailed:
    """Actionable failure produced at the worker boundary."""

    generation: int
    path: Path
    stage: str
    message: str
    completed_at: float


@dataclass(frozen=True)
class SliceStats:
    """Observed scheduling behavior for one time-sliced runner."""

    chunk_count: int
    max_chunk_ms: float


@dataclass(frozen=True)
class LoadMetrics:
    """Application-latency measurements for one completed load."""

    path: str
    outcome: str
    byte_size: int
    line_count: int
    read_ms: float
    parse_ms: float
    first_paint_ms: float
    total_ms: float
    chunk_count: int
    max_chunk_ms: float

    def as_dict(self) -> dict[str, str | int | float]:
        """Return JSON-serializable metrics for benchmarks and diagnostics."""

        return {
            "path": self.path,
            "outcome": self.outcome,
            "byte_size": self.byte_size,
            "line_count": self.line_count,
            "read_ms": round(self.read_ms, 3),
            "parse_ms": round(self.parse_ms, 3),
            "first_paint_ms": round(self.first_paint_ms, 3),
            "total_ms": round(self.total_ms, 3),
            "chunk_count": self.chunk_count,
            "max_chunk_ms": round(self.max_chunk_ms, 3),
        }


class TimeSlicedRunner:
    """Run small work units without monopolizing an event loop.

    ``step`` performs one bounded unit and returns ``True`` when another unit
    remains. At least one unit runs per tick, even with a zero budget.
    Unexpected exceptions are caught only at this scheduling boundary and are
    forwarded to ``on_error`` for a user-facing failure.
    """

    def __init__(
        self,
        scheduler: Scheduler,
        step: Callable[[], bool],
        on_complete: Callable[[SliceStats], None],
        on_error: Callable[[Exception, SliceStats], None],
        *,
        budget_ms: float = 8.0,
        delay_ms: int = 1,
        clock: Callable[[], float] = perf_counter,
    ) -> None:
        if budget_ms < 0:
            raise ValueError("budget_ms must be non-negative")
        if delay_ms < 0:
            raise ValueError("delay_ms must be non-negative")
        self._scheduler = scheduler
        self._step = step
        self._on_complete = on_complete
        self._on_error = on_error
        self._budget_seconds = budget_ms / 1000.0
        self._delay_ms = delay_ms
        self._clock = clock
        self._active = False
        self._scheduled: object | None = None
        self._yield_requested = False
        self._restore_gc_when_done = False
        self._chunk_count = 0
        self._max_chunk_seconds = 0.0

    @property
    def active(self) -> bool:
        """Return whether work can still mutate its target."""

        return self._active

    @property
    def stats(self) -> SliceStats:
        """Return a stable snapshot of observed chunk timings."""

        return SliceStats(
            chunk_count=self._chunk_count,
            max_chunk_ms=self._max_chunk_seconds * 1000.0,
        )

    def start(self) -> None:
        """Schedule the first tick without doing work synchronously."""

        if self._active:
            raise RuntimeError("runner is already active")
        self._active = True
        self._restore_gc_when_done = gc.isenabled()
        if self._restore_gc_when_done:
            gc.disable()
        self._schedule(0)

    def cancel(self) -> None:
        """Prevent scheduled or captured stale callbacks from doing work."""

        self._active = False
        scheduled = self._scheduled
        self._scheduled = None
        if scheduled is not None:
            self._scheduler.after_cancel(scheduled)
        self._restore_gc()

    def request_yield(self) -> None:
        """End the current tick after its present atomic work unit."""

        self._yield_requested = True

    def _schedule(self, delay_ms: int) -> None:
        self._scheduled = self._scheduler.after(delay_ms, self._tick)

    def _tick(self) -> None:
        self._scheduled = None
        if not self._active:
            return
        chunk_started = self._clock()
        more_work = False
        try:
            while True:
                more_work = self._step()
                if not more_work:
                    break
                if self._yield_requested:
                    self._yield_requested = False
                    break
                if self._clock() - chunk_started >= self._budget_seconds:
                    break
        except Exception as exc:  # Deliberate event-loop isolation boundary.
            self._record_chunk(chunk_started)
            self._active = False
            self._restore_gc()
            self._on_error(exc, self.stats)
            return
        self._record_chunk(chunk_started)
        if not self._active:
            return
        if more_work:
            self._schedule(self._delay_ms)
            return
        self._active = False
        self._restore_gc()
        self._on_complete(self.stats)

    def _record_chunk(self, started_at: float) -> None:
        duration = max(0.0, self._clock() - started_at)
        self._chunk_count += 1
        self._max_chunk_seconds = max(self._max_chunk_seconds, duration)

    def _restore_gc(self) -> None:
        if self._restore_gc_when_done:
            gc.enable()
            self._restore_gc_when_done = False


def load_document_in_worker(
    path: Path,
    generation: int,
    emit: Callable[[DocumentRead | DocumentParsed | DocumentLoadFailed], None],
    *,
    started_at: float | None = None,
    clock: Callable[[], float] = perf_counter,
) -> None:
    """Read and parse a document, emitting immutable cross-thread results."""

    captured: list[DocumentRead | DocumentLoadFailed] = []
    read_document_in_worker(
        path,
        generation,
        captured.append,
        started_at=started_at,
        clock=clock,
    )
    result = captured[0]
    emit(result)
    if isinstance(result, DocumentLoadFailed):
        return
    parse_document_in_worker(
        path,
        generation,
        result.lines,
        emit,
        clock=clock,
    )


def read_document_in_worker(
    path: Path,
    generation: int,
    emit: Callable[[DocumentRead | DocumentLoadFailed], None],
    *,
    started_at: float | None = None,
    clock: Callable[[], float] = perf_counter,
) -> None:
    """Read and decode a document without beginning CPU-heavy parsing."""

    load_started = clock() if started_at is None else started_at
    try:
        raw = path.read_bytes()
    except OSError as exc:
        emit(
            DocumentLoadFailed(
                generation,
                path,
                "read",
                f"Unable to read log '{path}': {exc}",
                clock(),
            )
        )
        return

    lines = tuple(decode_log_bytes(raw).splitlines())
    emit(
        DocumentRead(
            generation,
            path,
            lines,
            len(raw),
            load_started,
            clock(),
        )
    )


def parse_document_in_worker(
    path: Path,
    generation: int,
    lines: tuple[str, ...],
    emit: Callable[[DocumentParsed | DocumentLoadFailed], None],
    *,
    clock: Callable[[], float] = perf_counter,
) -> None:
    """Parse decoded lines after the UI has received its first-paint input."""

    parse_started = clock()
    try:
        parsed_log = parse_log_lines(lines)
        pipetting = _build_pipetting_presentations(parsed_log, lines)
    except Exception as exc:  # Deliberate worker-boundary conversion.
        emit(
            DocumentLoadFailed(
                generation,
                path,
                "parse",
                f"Unable to parse log '{path}': {exc}",
                clock(),
            )
        )
        return
    emit(
        DocumentParsed(
            generation,
            path,
            parsed_log,
            pipetting,
            parse_started,
            clock(),
        )
    )


def _build_pipetting_presentations(
    parsed_log: ParsedLog, lines: tuple[str, ...]
) -> tuple[PipettingBlockPresentation, ...]:
    presentations: list[PipettingBlockPresentation] = []
    for block in parsed_log.blocks:
        if block.category != "Pipetting":
            continue
        numbered_lines = tuple(
            (line_number, lines[line_number - 1])
            for line_number in range(block.start_line, block.end_line + 1)
        )
        presentation = build_pipetting_presentation(numbered_lines)
        if presentation is not None:
            presentations.append(presentation)
    return tuple(presentations)


def next_line_chunk(
    lines: tuple[str, ...],
    start: int,
    *,
    max_lines: int = 250,
    max_characters: int = 32_768,
) -> tuple[str, int]:
    """Return a bounded newline-joined chunk and its exclusive line cursor."""

    if start < 0 or start > len(lines):
        raise ValueError("start cursor is outside the line sequence")
    if max_lines <= 0 or max_characters <= 0:
        raise ValueError("chunk limits must be positive")
    if start == len(lines):
        return "", start

    end = start
    characters = 0
    while end < len(lines) and end - start < max_lines:
        added = len(lines[end]) + (1 if end > start else 0)
        if end > start and characters + added > max_characters:
            break
        characters += added
        end += 1
    return "\n".join(lines[start:end]), end
