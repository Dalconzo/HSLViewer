"""Pure timestamp parsing and indexing for Hamilton-style trace lines."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re
from typing import Sequence


_DATETIME_PATTERN = re.compile(
    r"(\d{4}-\d{2}-\d{2})[ T](\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,6}))?"
)
_TIME_PATTERN = re.compile(
    r"\b(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,6}))?\b"
)


@dataclass(frozen=True)
class LineTimestamp:
    """Timestamp values parsed from one source line."""

    datetime_value: datetime | None
    seconds_since_midnight: float | None


@dataclass(frozen=True)
class TimeIndex:
    """One-based timestamp arrays aligned with Tk text line numbers."""

    datetimes: tuple[datetime | None, ...]
    seconds_since_midnight: tuple[float | None, ...]


def parse_line_timestamp(line: str) -> LineTimestamp:
    """Parse the first full datetime and time-of-day value in *line*."""

    datetime_value = _parse_datetime_match(_DATETIME_PATTERN.search(line))
    time_match = _TIME_PATTERN.search(line)
    seconds = _seconds_from_match(time_match)
    return LineTimestamp(datetime_value, seconds)


def build_time_index(lines: Sequence[str]) -> TimeIndex:
    """Build reusable one-based timestamp indexes for source lines."""

    datetimes: list[datetime | None] = [None]
    seconds: list[float | None] = [None]
    for line in lines:
        parsed = parse_line_timestamp(line)
        datetimes.append(parsed.datetime_value)
        seconds.append(parsed.seconds_since_midnight)
    return TimeIndex(tuple(datetimes), tuple(seconds))


def format_datetime(value: datetime) -> str:
    """Format a datetime without losing leading fractional-second zeros."""

    base = value.strftime("%Y-%m-%d %H:%M:%S")
    fraction = _format_microseconds(value.microsecond)
    return f"{base}.{fraction}" if fraction else base


def format_time_of_day(seconds: float) -> str:
    """Format seconds since midnight using up to six fractional digits."""

    whole_seconds, microseconds = _split_seconds(seconds)
    whole_seconds %= 24 * 60 * 60
    hour, remainder = divmod(whole_seconds, 3600)
    minute, second = divmod(remainder, 60)
    base = f"{hour:02d}:{minute:02d}:{second:02d}"
    fraction = _format_microseconds(microseconds)
    return f"{base}.{fraction}" if fraction else base


def nearest_datetime_line(
    values: Sequence[datetime | None], target: datetime
) -> int | None:
    """Return the one-based line whose datetime is closest to *target*."""

    candidates = (
        (abs((value - target).total_seconds()), line_number)
        for line_number, value in enumerate(values)
        if line_number > 0 and value is not None
    )
    return _nearest_line(candidates)


def nearest_time_line(
    values: Sequence[float | None], target_seconds: float
) -> int | None:
    """Return the one-based line whose time of day is closest to *target*."""

    candidates = (
        (abs(value - target_seconds), line_number)
        for line_number, value in enumerate(values)
        if line_number > 0 and value is not None
    )
    return _nearest_line(candidates)


def _parse_datetime_match(match: re.Match[str] | None) -> datetime | None:
    if match is None:
        return None
    try:
        date_text = match.group(1)
        return datetime(
            int(date_text[0:4]),
            int(date_text[5:7]),
            int(date_text[8:10]),
            int(match.group(2)),
            int(match.group(3)),
            int(match.group(4)),
            _parse_microseconds(match.group(5)),
        )
    except ValueError:
        return None


def _seconds_from_match(match: re.Match[str] | None) -> float | None:
    if match is None:
        return None
    try:
        hour = int(match.group(1))
        minute = int(match.group(2))
        second = int(match.group(3))
        if hour > 23 or minute > 59 or second > 59:
            return None
        return hour * 3600 + minute * 60 + second + _parse_microseconds(match.group(4)) / 1_000_000
    except ValueError:
        return None


def _parse_microseconds(value: str | None) -> int:
    return int((value or "0").ljust(6, "0")[:6])


def _format_microseconds(value: int) -> str:
    return f"{value:06d}".rstrip("0")


def _split_seconds(seconds: float) -> tuple[int, int]:
    total_microseconds = round(seconds * 1_000_000)
    whole_seconds, microseconds = divmod(total_microseconds, 1_000_000)
    return whole_seconds, microseconds


def _nearest_line(candidates) -> int | None:
    try:
        _difference, line_number = min(candidates)
    except ValueError:
        return None
    return line_number
