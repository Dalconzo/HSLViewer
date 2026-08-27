"""Tests for standard-channel and 96-head pipetting analysis."""

from __future__ import annotations

import re
import unittest

from hslviewer.pipetting import analyze_pipetting_selection, build_pipetting_presentation
from scripts.generate_synthetic_trace import build_trace_lines


class StandardPipettingTests(unittest.TestCase):
    def test_standard_events_capture_labware_volume_and_increments(self) -> None:
        lines = [
            (line_number, line)
            for line_number, line in enumerate(build_trace_lines(), start=1)
            if "SYNTH_SOURCE_PLATE" in line or "SYNTH_TARGET_PLATE" in line
        ]
        summary = analyze_pipetting_selection(lines)

        self.assertIsNotNone(summary.aspirate)
        self.assertIsNotNone(summary.dispense)
        assert summary.aspirate is not None
        assert summary.dispense is not None
        standard_aspirates = [
            event
            for event in summary.aspirate.events
            if event.channels[0].labware == "SYNTH_SOURCE_PLATE"
        ]
        standard_dispenses = [
            event
            for event in summary.dispense.events
            if event.channels[0].labware == "SYNTH_TARGET_PLATE"
        ]
        self.assertEqual(len(standard_aspirates), 2)
        self.assertEqual(len(standard_dispenses), 2)
        self.assertEqual(len(standard_aspirates[0].channels), 4)
        self.assertEqual(standard_aspirates[0].channels[0].position, "A1")
        self.assertEqual(standard_aspirates[0].channels[0].volume_ul, 25.0)
        self.assertEqual(standard_aspirates[1].channels[0].position, "A2")
        self.assertTrue(summary.aspirate.increments_by_channel[1])
        self.assertTrue(summary.dispense.increments_by_channel[4])

    def test_incomplete_and_malformed_events_are_ignored(self) -> None:
        lines = [
            (1, "Aspirate - start; channel 1: PLATE, A1, 5.0 uL"),
            (2, "Aspirate - complete; channel X: PLATE, A1, nope uL"),
            (3, "unrelated malformed line"),
        ]
        summary = analyze_pipetting_selection(lines)
        self.assertIsNone(summary.aspirate)
        self.assertIsNone(summary.dispense)


class HeadPipettingTests(unittest.TestCase):
    def test_96_head_events_capture_all_channels(self) -> None:
        lines = list(enumerate(build_trace_lines(), start=1))
        summary = analyze_pipetting_selection(lines)
        assert summary.aspirate is not None
        assert summary.dispense is not None
        aspirate = next(
            event
            for event in summary.aspirate.events
            if event.channels[0].labware == "SYNTH_96_SOURCE"
        )
        dispense = next(
            event
            for event in summary.dispense.events
            if event.channels[0].labware == "SYNTH_96_TARGET"
        )

        self.assertEqual(len(aspirate.channels), 96)
        self.assertEqual(len(dispense.channels), 96)
        self.assertEqual((aspirate.channels[0].channel, aspirate.channels[0].position), (1, "A1"))
        self.assertEqual((aspirate.channels[-1].channel, aspirate.channels[-1].position), (96, "H12"))
        self.assertEqual(aspirate.channels[0].volume_ul, 10.0)
        self.assertEqual(dispense.channels[-1].volume_ul, 10.0)


class PipettingPresentationTests(unittest.TestCase):
    def test_alignment_preserves_semantics_and_highlights_aligned_text(self) -> None:
        lines = (
            (
                10,
                "Aspirate - complete; > channel 1: SRC, A1, 5 uL, "
                "> channel 2: LONG_SOURCE, B12, 25.5 uL",
            ),
            (
                11,
                "Dispense - complete; > channel 1: TARGET, C2, 5 uL, "
                "> channel 2: T, D12, 25.5 uL",
            ),
        )
        original_summary = analyze_pipetting_selection(lines)
        presentation = build_pipetting_presentation(lines)

        self.assertIsNotNone(presentation)
        assert presentation is not None
        self.assertEqual((presentation.start_line, presentation.end_line), (10, 11))
        self.assertEqual([line_number for line_number, _ in presentation.aligned_lines], [10, 11])
        self.assertEqual(
            self._semantic_events(presentation.summary),
            self._semantic_events(original_summary),
        )
        self.assertEqual(len(presentation.highlights), 12)

        aligned_by_line = dict(presentation.aligned_lines)
        semantic_values = {"SRC", "LONG_SOURCE", "TARGET", "T", "A1", "B12", "C2", "D12"}
        for span in presentation.highlights:
            highlighted = aligned_by_line[span.line][span.start : span.end]
            with self.subTest(kind=span.kind, line=span.line, highlighted=highlighted):
                if span.kind == "volume":
                    self.assertRegex(highlighted, r"^(?:5|25\.5) uL$")
                else:
                    self.assertIn(highlighted.strip(), semantic_values)

        channel_segments = [
            segment
            for _line_number, line in presentation.aligned_lines
            for segment in re.split(r"(?=> channel \d+:)", line)
            if segment.startswith("> channel")
        ]
        comma_columns = [segment.index(",") for segment in channel_segments]
        self.assertEqual(len(set(comma_columns)), 1)

    def test_empty_block_has_no_presentation(self) -> None:
        self.assertIsNone(build_pipetting_presentation(()))

    @staticmethod
    def _semantic_events(summary) -> tuple:
        sequences = []
        for kind in ("aspirate", "dispense"):
            sequence = getattr(summary, kind)
            events = () if sequence is None else tuple(
                (
                    event.kind,
                    event.line,
                    tuple(
                        (channel.channel, channel.labware, channel.position, channel.volume_ul)
                        for channel in event.channels
                    ),
                )
                for event in sequence.events
            )
            sequences.append((kind, events))
        return tuple(sequences)


if __name__ == "__main__":
    unittest.main()
