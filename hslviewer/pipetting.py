from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Iterator, Literal, Sequence


@dataclass(frozen=True)
class PipettingChannel:
    channel: int
    labware: str | None
    position: str | None
    volume_ul: float | None
    labware_span: tuple[int, int] | None = None
    position_span: tuple[int, int] | None = None
    volume_span: tuple[int, int] | None = None


@dataclass(frozen=True)
class PipettingEvent:
    kind: Literal["aspirate", "dispense"]
    line: int
    label: str | None
    channels: tuple[PipettingChannel, ...]


@dataclass(frozen=True)
class SequenceStats:
    events: tuple[PipettingEvent, ...]
    labware: tuple[str, ...]
    first_positions: tuple[str, ...]
    last_positions: tuple[str, ...]
    increments_by_channel: dict[int, bool]
    all_incrementing: bool | None


@dataclass(frozen=True)
class PipettingSelectionSummary:
    aspirate: SequenceStats | None
    dispense: SequenceStats | None


@dataclass(frozen=True)
class PipettingHighlightSpan:
    """Semantic character range for progressive UI highlighting."""

    kind: Literal["labware", "source", "destination", "volume"]
    line: int
    start: int
    end: int


@dataclass(frozen=True)
class PipettingBlockPresentation:
    """Pure presentation data for one contiguous pipetting block."""

    start_line: int
    end_line: int
    aligned_lines: tuple[tuple[int, str], ...]
    summary: PipettingSelectionSummary
    highlights: tuple[PipettingHighlightSpan, ...]


_CHANNEL_WITH_LABWARE = re.compile(
    r"channel\s*(\d+)\s*:\s*([^,>]+),\s*([A-Za-z]\d{1,2})\s*,\s*([\d\.]+)",
    re.IGNORECASE,
)
_CHANNEL_96 = re.compile(r"channel\s*(\d+)\s*:\s*([A-H]\d{1,2})", re.IGNORECASE)
_HEAD_INFO = re.compile(r"CO-RE\s*96\s*Head\s*:\s*([^,>]+)(?:,\s*([\d\.]+))?", re.IGNORECASE)
_WELL_RE = re.compile(r"([A-Za-z])(\d{1,2})")
_ALIGN_CHANNEL = re.compile(
    r"(?P<prefix>>\s*channel\s*\d+\s*:\s*)"
    r"(?P<labware>[^,>]+),\s*(?P<position>[^,>]+),\s*"
    r"(?P<volume>[\d\.]+)\s*(?P<unit>[^\s>]+)",
    re.IGNORECASE,
)


def analyze_pipetting_selection(lines: Sequence[tuple[int, str]]) -> PipettingSelectionSummary:
    """Derive pipetting statistics for a contiguous text selection.

    Args:
        lines: Iterable of (1-based line number, raw text) pairs from the selection.

    Returns:
        Aggregated aspirate/dispense statistics for the selection.
    """
    events = tuple(_extract_events(lines))
    aspirates = tuple(evt for evt in events if evt.kind == "aspirate")
    dispenses = tuple(evt for evt in events if evt.kind == "dispense")
    return PipettingSelectionSummary(
        aspirate=_sequence_stats(aspirates),
        dispense=_sequence_stats(dispenses),
    )


def build_pipetting_presentation(
    lines: Sequence[tuple[int, str]],
) -> PipettingBlockPresentation | None:
    """Align and analyze a block without reading from or mutating Tk widgets."""

    if not lines:
        return None
    aligned_lines = _align_channel_columns(lines)
    summary = analyze_pipetting_selection(aligned_lines)
    highlights = tuple(_highlight_spans(summary, dict(aligned_lines)))
    return PipettingBlockPresentation(
        start_line=aligned_lines[0][0],
        end_line=aligned_lines[-1][0],
        aligned_lines=aligned_lines,
        summary=summary,
        highlights=highlights,
    )


def _align_channel_columns(
    lines: Sequence[tuple[int, str]],
) -> tuple[tuple[int, str], ...]:
    widths = [0, 0, 0]
    matches_by_line: dict[int, tuple[re.Match[str], ...]] = {}
    for line_number, line in lines:
        matches = tuple(_ALIGN_CHANNEL.finditer(line))
        if not matches:
            continue
        matches_by_line[line_number] = matches
        for match in matches:
            widths[0] = max(widths[0], len(match.group("labware").strip()))
            widths[1] = max(widths[1], len(match.group("position").strip()))
            widths[2] = max(widths[2], len(match.group("volume").strip()))

    aligned: list[tuple[int, str]] = []
    for line_number, original in lines:
        matches = matches_by_line.get(line_number)
        if not matches:
            aligned.append((line_number, original))
            continue
        rebuilt: list[str] = []
        previous_end = 0
        for match in matches:
            rebuilt.append(original[previous_end : match.start()])
            rebuilt.append(
                f"{match.group('prefix')}"
                f"{match.group('labware').strip().ljust(widths[0])} , "
                f"{match.group('position').strip().ljust(widths[1])} , "
                f"{match.group('volume').strip().rjust(widths[2])} "
                f"{match.group('unit').strip()}"
            )
            previous_end = match.end()
        rebuilt.append(original[previous_end:])
        aligned.append((line_number, "".join(rebuilt)))
    return tuple(aligned)


def _highlight_spans(
    summary: PipettingSelectionSummary,
    lines_by_number: dict[int, str],
) -> Iterator[PipettingHighlightSpan]:
    seen: set[tuple[str, int, int, int]] = set()
    for sequence, position_kind in (
        (summary.aspirate, "source"),
        (summary.dispense, "destination"),
    ):
        if not sequence:
            continue
        for event in sequence.events:
            line_text = lines_by_number.get(event.line, "")
            for channel in event.channels:
                candidates = (
                    ("labware", channel.labware_span),
                    (position_kind, channel.position_span),
                    ("volume", channel.volume_span),
                )
                for kind, span in candidates:
                    if not span or span[0] >= span[1]:
                        continue
                    start, end = span
                    if kind == "volume" and end + 3 <= len(line_text):
                        suffix = line_text[end : end + 3]
                        if suffix.replace("\N{MICRO SIGN}", "u").lower() == " ul":
                            end += 3
                    key = (kind, event.line, start, end)
                    if key in seen:
                        continue
                    seen.add(key)
                    yield PipettingHighlightSpan(kind, event.line, start, end)


def _extract_events(lines: Sequence[tuple[int, str]]) -> Iterator[PipettingEvent]:
    for line_no, raw in lines:
        kind = _detect_kind(raw)
        if not kind:
            continue
        channels = _parse_channels(raw)
        if not channels:
            continue
        label = _extract_label(raw)
        yield PipettingEvent(kind=kind, line=line_no, label=label, channels=tuple(channels))


def _detect_kind(line: str) -> Literal["aspirate", "dispense"] | None:
    lower = line.lower()
    if "complete" not in lower:
        return None
    if "aspirate" in lower:
        return "aspirate"
    if "dispense" in lower:
        return "dispense"
    return None


def _parse_channels(line: str) -> list[PipettingChannel]:
    head = _HEAD_INFO.search(line)
    if head:
        return _parse_head_channels(line, head)
    return _parse_standard_channels(line)


def _parse_standard_channels(line: str) -> list[PipettingChannel]:
    channels: list[PipettingChannel] = []
    for match in _CHANNEL_WITH_LABWARE.finditer(line):
        try:
            channel_idx = int(match.group(1))
        except ValueError:
            continue
        labware = match.group(2).strip()
        lab_span = match.span(2)
        position = match.group(3).strip().upper()
        volume = _safe_float(match.group(4))
        channels.append(
            PipettingChannel(
                channel=channel_idx,
                labware=labware,
                position=position,
                volume_ul=volume,
                labware_span=lab_span,
                position_span=match.span(3),
                volume_span=match.span(4) if match.group(4) else None,
            )
        )
    channels.sort(key=lambda c: c.channel)
    return channels


def _parse_head_channels(line: str, head: re.Match[str]) -> list[PipettingChannel]:
    base_labware = head.group(1).strip()
    lab_span = head.span(1)
    volume = _safe_float(head.group(2))
    span_volume = head.span(2) if head.group(2) else None
    channels: list[PipettingChannel] = []
    for match in _CHANNEL_96.finditer(line):
        try:
            channel_idx = int(match.group(1))
        except ValueError:
            continue
        position = match.group(2).strip().upper()
        channels.append(
            PipettingChannel(
                channel=channel_idx,
                labware=base_labware,
                position=position,
                volume_ul=volume,
                labware_span=lab_span,
                position_span=match.span(2),
                volume_span=span_volume,
            )
        )
    channels.sort(key=lambda c: c.channel)
    return channels


def _extract_label(line: str) -> str | None:
    parts = line.split(":", 2)
    if len(parts) < 3:
        return None
    tail = parts[2].strip()
    marker = tail.lower().find("- complete")
    if marker != -1:
        tail = tail[:marker]
    return tail.strip() or None


def _sequence_stats(events: Sequence[PipettingEvent]) -> SequenceStats | None:
    if not events:
        return None
    labware = _unique_preserve(
        ch.labware for evt in events for ch in evt.channels if ch.labware
    )
    first_positions = _positions_for_event(events[0])
    last_positions = _positions_for_event(events[-1])
    increments = _compute_increments(events)
    if len(events) <= 1:
        all_incrementing: bool | None = None
    elif increments:
        all_incrementing = all(increments.values())
    else:
        all_incrementing = None
    return SequenceStats(
        events=tuple(events),
        labware=labware,
        first_positions=first_positions,
        last_positions=last_positions,
        increments_by_channel=increments,
        all_incrementing=all_incrementing,
    )


def _unique_preserve(values: Iterable[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            ordered.append(value)
    return tuple(ordered)


def _positions_for_event(event: PipettingEvent) -> tuple[str, ...]:
    pairs = [(ch.channel, ch.position) for ch in event.channels if ch.position]
    pairs.sort(key=lambda item: item[0])
    return tuple(pos for _idx, pos in pairs)


def _compute_increments(events: Sequence[PipettingEvent]) -> dict[int, bool]:
    per_channel: dict[int, list[int]] = {}
    for event in events:
        for ch in event.channels:
            ordinal = _well_ordinal(ch.position)
            if ordinal is None:
                continue
            per_channel.setdefault(ch.channel, []).append(ordinal)
    results: dict[int, bool] = {}
    for channel, ordinals in per_channel.items():
        if len(ordinals) < 2:
            continue
        results[channel] = all(b > a for a, b in zip(ordinals, ordinals[1:]))
    return results


def _well_ordinal(well: str | None) -> int | None:
    if not well:
        return None
    match = _WELL_RE.fullmatch(well.strip())
    if not match:
        return None
    row = ord(match.group(1).upper()) - ord("A")
    col = int(match.group(2)) - 1
    if row < 0 or col < 0:
        return None
    return row * 100 + col


def _safe_float(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        return None
