"""Deterministic, UI-independent log parsing pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from .blocks import classify_line, summarize_block
from .time_index import TimeIndex, parse_line_timestamp


class LogReadError(RuntimeError):
    """Raised when a log file cannot be read."""


@dataclass(frozen=True)
class ParsedBlock:
    """A contiguous category range with its deterministic summary."""

    start_line: int
    end_line: int
    category: str
    summary: str


@dataclass(frozen=True)
class ParsedLog:
    """UI-independent representation of one decoded log."""

    lines: tuple[str, ...]
    categories: tuple[str, ...]
    blocks: tuple[ParsedBlock, ...]
    time_index: TimeIndex


class IncrementalLogParser:
    """Build a ``ParsedLog`` one source line at a time."""

    def __init__(
        self, lines: Sequence[str], *, summarize_blocks: bool = True
    ) -> None:
        self._lines = lines if isinstance(lines, tuple) else tuple(lines)
        self._summarize_blocks = summarize_blocks
        self._cursor = 0
        self._categories: list[str] = []
        self._datetimes: list = [None]
        self._seconds: list[float | None] = [None]
        self._blocks: list[ParsedBlock] = []
        self._block_start = 1
        self._block_category: str | None = None

    @property
    def complete(self) -> bool:
        """Return whether every source line has been consumed."""

        return self._cursor >= len(self._lines)

    def step(self) -> bool:
        """Consume one line and return whether another line remains."""

        if self.complete:
            return False
        line = self._lines[self._cursor]
        line_number = self._cursor + 1
        category = classify_line(line)
        timestamp = parse_line_timestamp(line)
        self._categories.append(category)
        self._datetimes.append(timestamp.datetime_value)
        self._seconds.append(timestamp.seconds_since_midnight)
        if self._block_category is None:
            self._block_category = category
        elif category != self._block_category:
            self._finish_block(line_number - 1)
            self._block_start = line_number
            self._block_category = category
        self._cursor += 1
        return not self.complete

    def finish(self) -> ParsedLog:
        """Return the completed immutable result."""

        if not self.complete:
            raise RuntimeError("cannot finish before every line is consumed")
        if self._block_category is not None:
            self._finish_block(len(self._lines))
            self._block_category = None
        return ParsedLog(
            lines=self._lines,
            categories=tuple(self._categories),
            blocks=tuple(self._blocks),
            time_index=TimeIndex(tuple(self._datetimes), tuple(self._seconds)),
        )

    def _finish_block(self, end_line: int) -> None:
        assert self._block_category is not None
        summary = ""
        if self._summarize_blocks:
            summary = summarize_block(
                self._lines[self._block_start - 1 : end_line],
                self._block_category,
            )
        self._blocks.append(
            ParsedBlock(
                self._block_start,
                end_line,
                self._block_category,
                summary,
            )
        )


def parse_log_text(text: str) -> ParsedLog:
    """Classify, group, summarize, and timestamp decoded log text."""

    return parse_log_lines(tuple(text.splitlines()))


def parse_log_lines(lines: Sequence[str]) -> ParsedLog:
    """Parse already-decoded lines without duplicating their text storage."""

    stable_lines = lines if isinstance(lines, tuple) else tuple(lines)
    parser = IncrementalLogParser(stable_lines)
    while not parser.complete:
        parser.step()
    return parser.finish()


def decode_log_bytes(data: bytes) -> str:
    """Decode UTF-8 logs safely, consuming a BOM and replacing bad bytes."""

    return data.decode("utf-8-sig", errors="replace")


def read_log(path: Path) -> tuple[str, ParsedLog]:
    """Read and parse *path*, raising an actionable domain error on failure."""

    try:
        text = decode_log_bytes(path.read_bytes())
    except OSError as exc:
        raise LogReadError(f"Unable to read log '{path}': {exc}") from exc
    return text, parse_log_text(text)
