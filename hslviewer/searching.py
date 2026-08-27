"""Pure search and ordered-filter helpers used by Tk controllers."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Iterable, Iterator, Pattern, Sequence


class SearchQueryError(ValueError):
    """Raised when a regular-expression query is invalid."""


@dataclass(frozen=True)
class SearchOptions:
    """Deterministic search options independent of the UI."""

    query: str
    case_sensitive: bool = False
    regular_expression: bool = False
    whole_word: bool = False


@dataclass(frozen=True)
class SearchMatch:
    """One zero-based character range on a one-based source line."""

    line_number: int
    start: int
    end: int


def compile_pattern(options: SearchOptions) -> Pattern[str] | None:
    """Compile *options* into a Python pattern, or return ``None`` if blank."""

    if not options.query:
        return None
    pattern_text = options.query if options.regular_expression else re.escape(options.query)
    if options.whole_word:
        pattern_text = rf"\b{pattern_text}\b"
    flags = 0 if options.case_sensitive else re.IGNORECASE
    try:
        return re.compile(pattern_text, flags)
    except re.error as exc:
        raise SearchQueryError(str(exc)) from exc


def iter_matches(
    lines: Sequence[str],
    pattern: Pattern[str],
    *,
    prefix_lengths: dict[int, int] | None = None,
    excluded_ranges: Iterable[tuple[int, int]] = (),
    limit: int | None = None,
) -> Iterator[SearchMatch]:
    """Yield matches while respecting inline prefixes and excluded line ranges."""

    prefixes = prefix_lengths or {}
    excluded = tuple(sorted(excluded_ranges))
    emitted = 0
    for line_number, line in enumerate(lines, start=1):
        if _line_in_ranges(line_number, excluded):
            continue
        prefix = min(prefixes.get(line_number, 0), len(line))
        for match in pattern.finditer(line[prefix:]):
            yield SearchMatch(line_number, prefix + match.start(), prefix + match.end())
            emitted += 1
            if limit is not None and emitted >= limit:
                return


def count_matches(
    lines: Sequence[str],
    pattern: Pattern[str],
    *,
    prefix_lengths: dict[int, int] | None = None,
    excluded_ranges: Iterable[tuple[int, int]] = (),
    limit: int | None = None,
) -> int:
    """Count matches with the same semantics as :func:`iter_matches`."""

    return sum(
        1
        for _match in iter_matches(
            lines,
            pattern,
            prefix_lengths=prefix_lengths,
            excluded_ranges=excluded_ranges,
            limit=limit,
        )
    )


def ordered_token_filter(values: Iterable[str], query: str) -> list[str]:
    """Return values containing whitespace-delimited query tokens in order."""

    tokens = query.casefold().split()
    if not tokens:
        return list(values)
    return [value for value in values if _contains_tokens_in_order(value.casefold(), tokens)]


def _contains_tokens_in_order(value: str, tokens: Sequence[str]) -> bool:
    position = 0
    for token in tokens:
        position = value.find(token, position)
        if position < 0:
            return False
        position += len(token)
    return True


def _line_in_ranges(line_number: int, ranges: Sequence[tuple[int, int]]) -> bool:
    for start, end in ranges:
        if line_number < start:
            return False
        if start <= line_number <= end:
            return True
    return False
