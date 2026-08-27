"""Integration tests for processing the generated privacy-safe traces."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from hslviewer.blocks import block_ranges, classify_lines, summarize_block
from hslviewer.pipetting import analyze_pipetting_selection
from scripts.generate_synthetic_trace import (
    ENCODING_FILENAME,
    TRACE_FILENAME,
    build_encoding_edge_case_bytes,
    build_trace_lines,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
EXAMPLES_DIRECTORY = REPOSITORY_ROOT / "examples"


class SyntheticTraceIntegrationTests(unittest.TestCase):
    def test_checked_in_trace_matches_deterministic_generator(self) -> None:
        trace_path = EXAMPLES_DIRECTORY / TRACE_FILENAME
        expected = "\n".join(build_trace_lines()) + "\n"
        self.assertEqual(trace_path.read_text(encoding="utf-8"), expected)

    def test_trace_processes_through_domain_pipeline(self) -> None:
        trace_path = EXAMPLES_DIRECTORY / TRACE_FILENAME
        lines = trace_path.read_text(encoding="utf-8").splitlines()
        categories = classify_lines(lines)
        ranges = block_ranges(categories)
        summaries = [
            summarize_block(lines[start - 1 : end], category)
            for start, end, category in ranges
        ]
        pipetting = analyze_pipetting_selection(list(enumerate(lines, start=1)))

        self.assertEqual(
            set(categories[1:]),
            {
                "Critical",
                "USER Trace",
                "Pipetting",
                "CO-RE Gripper",
                "Heater/Shaker (HSL)",
                "System/Other",
            },
        )
        self.assertTrue(ranges)
        self.assertEqual(ranges[0][0], 1)
        self.assertEqual(ranges[-1][1], len(lines))
        self.assertTrue(any(summary for summary in summaries))
        self.assertIsNotNone(pipetting.aspirate)
        self.assertIsNotNone(pipetting.dispense)
        self.assertEqual(sum("SEARCH_TOKEN_ALPHA_7C2D" in line for line in lines), 3)
        self.assertTrue(any("MALFORMED SYNTHETIC LINE" in line for line in lines))
        self.assertTrue(any("ERROR" in line for line in lines))
        self.assertTrue(any("WARNING" in line for line in lines))

    def test_trace_has_whole_and_fractional_timestamps(self) -> None:
        text = (EXAMPLES_DIRECTORY / TRACE_FILENAME).read_text(encoding="utf-8")
        timestamps = re.findall(
            r"\b\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?",
            text,
        )
        self.assertTrue(any("." not in timestamp for timestamp in timestamps))
        self.assertTrue(any(timestamp.endswith(".0012") for timestamp in timestamps))
        self.assertTrue(any(timestamp.endswith(".000009") for timestamp in timestamps))

    def test_encoding_fixture_matches_generator_and_decodes_safely(self) -> None:
        raw = (EXAMPLES_DIRECTORY / ENCODING_FILENAME).read_bytes()
        self.assertEqual(raw, build_encoding_edge_case_bytes())
        decoded = raw.decode("utf-8", errors="replace")
        self.assertTrue(decoded.startswith("\ufeff# GENERATED SYNTHETIC"))
        self.assertIn("café", decoded)
        self.assertIn("µL", decoded)
        self.assertIn("🧪", decoded)
        self.assertIn("\ufffd", decoded)


if __name__ == "__main__":
    unittest.main()
