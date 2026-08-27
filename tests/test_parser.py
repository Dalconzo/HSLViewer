"""Tests for the UI-independent parsing pipeline."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from hslviewer.app import Block, HighlighterApp
from hslviewer.parser import (
    IncrementalLogParser,
    LogReadError,
    ParsedLog,
    decode_log_bytes,
    parse_log_text,
    read_log,
)
from scripts.generate_synthetic_trace import build_encoding_edge_case_bytes, build_trace_lines


class DecodeLogBytesTests(unittest.TestCase):
    def test_utf8_bom_is_consumed(self) -> None:
        decoded = decode_log_bytes("\ufeffcafé µL".encode("utf-8"))
        self.assertEqual(decoded, "café µL")

    def test_invalid_utf8_is_replaced(self) -> None:
        decoded = decode_log_bytes(build_encoding_edge_case_bytes())
        self.assertNotIn("\ufeff", decoded[:1])
        self.assertIn("café", decoded)
        self.assertIn("\ufffd", decoded)


class ParseLogTests(unittest.TestCase):
    def test_empty_text_produces_empty_one_based_indexes(self) -> None:
        parsed = parse_log_text("")
        self.assertEqual(parsed.lines, ())
        self.assertEqual(parsed.categories, ())
        self.assertEqual(parsed.blocks, ())
        self.assertEqual(parsed.time_index.datetimes, (None,))
        self.assertEqual(parsed.time_index.seconds_since_midnight, (None,))

    def test_malformed_text_falls_back_without_dropping_lines(self) -> None:
        parsed = parse_log_text("MALFORMED\n\x00 partial\n2026-99-99 88:77:66")
        self.assertEqual(len(parsed.lines), 3)
        self.assertEqual(parsed.categories, ("System/Other",) * 3)
        self.assertEqual(len(parsed.blocks), 1)
        self.assertIsNone(parsed.time_index.datetimes[3])
        self.assertIsNone(parsed.time_index.seconds_since_midnight[3])

    def test_synthetic_trace_returns_complete_parsed_log(self) -> None:
        text = "\n".join(build_trace_lines()) + "\n"
        parsed = parse_log_text(text)

        self.assertIsInstance(parsed, ParsedLog)
        self.assertEqual(len(parsed.lines), len(build_trace_lines()))
        self.assertEqual(len(parsed.categories), len(parsed.lines))
        self.assertEqual(parsed.blocks[0].start_line, 1)
        self.assertEqual(parsed.blocks[-1].end_line, len(parsed.lines))
        self.assertEqual(parsed.time_index.datetimes[3].microsecond, 1_200)
        self.assertIn("Pipetting", parsed.categories)
        self.assertIn("Critical", parsed.categories)

    def test_read_log_decodes_and_parses_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bom.trc"
            path.write_bytes("\ufeff2026-01-15 09:30:00> WARNING : café".encode("utf-8"))
            text, parsed = read_log(path)

        self.assertFalse(text.startswith("\ufeff"))
        self.assertIn("café", text)
        self.assertEqual(parsed.categories, ("Critical",))

    def test_read_log_wraps_file_errors(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / "missing.trc"
            with self.assertRaisesRegex(LogReadError, "Unable to read log"):
                read_log(missing)


class IncrementalLogParserTests(unittest.TestCase):
    def test_result_exactly_matches_eager_parser_for_varied_inputs(self) -> None:
        cases = {
            "synthetic": "\n".join(build_trace_lines()) + "\n",
            "empty": "",
            "malformed": "MALFORMED\n\x00 partial\n2026-99-99 88:77:66\nWARNING",
        }
        for name, text in cases.items():
            with self.subTest(name=name):
                lines = tuple(text.splitlines())
                parser = IncrementalLogParser(lines)
                while not parser.complete:
                    parser.step()
                self.assertEqual(parser.finish(), parse_log_text(text))

    def test_step_consumes_exactly_one_line_and_reports_remaining_work(self) -> None:
        lines = (
            "2026-01-15 09:30:00> SYSTEM : first",
            "2026-01-15 09:30:01.0012> WARNING : second",
            "MALFORMED third",
        )
        parser = IncrementalLogParser(lines)

        self.assertFalse(parser.complete)
        self.assertTrue(parser.step())
        self.assertFalse(parser.complete)
        self.assertTrue(parser.step())
        self.assertFalse(parser.complete)
        self.assertFalse(parser.step())
        self.assertTrue(parser.complete)
        self.assertFalse(parser.step())

        parsed = parser.finish()
        self.assertEqual(parsed.lines, lines)
        self.assertEqual(len(parsed.categories), 3)
        self.assertEqual(parsed.time_index.datetimes[2].microsecond, 1_200)

    def test_without_summaries_preserves_all_other_parsed_data(self) -> None:
        text = "\n".join(build_trace_lines()) + "\n"
        eager = parse_log_text(text)
        parser = IncrementalLogParser(eager.lines, summarize_blocks=False)
        while not parser.complete:
            parser.step()
        incremental = parser.finish()

        self.assertEqual(incremental.lines, eager.lines)
        self.assertEqual(incremental.categories, eager.categories)
        self.assertEqual(incremental.time_index, eager.time_index)
        self.assertEqual(
            [(block.start_line, block.end_line, block.category) for block in incremental.blocks],
            [(block.start_line, block.end_line, block.category) for block in eager.blocks],
        )
        self.assertTrue(any(block.summary for block in eager.blocks))
        self.assertTrue(all(block.summary == "" for block in incremental.blocks))

    def test_finish_before_all_lines_are_consumed_raises(self) -> None:
        parser = IncrementalLogParser(("SYSTEM : first", "WARNING : second"))
        with self.assertRaisesRegex(RuntimeError, "cannot finish"):
            parser.finish()
        parser.step()
        with self.assertRaisesRegex(RuntimeError, "cannot finish"):
            parser.finish()

    def test_empty_parser_is_immediately_finishable(self) -> None:
        parser = IncrementalLogParser(())
        self.assertTrue(parser.complete)
        self.assertEqual(parser.finish(), parse_log_text(""))


class LazyBlockSummaryTests(unittest.TestCase):
    def test_summary_is_computed_on_first_request_and_cached(self) -> None:
        app = HighlighterApp.__new__(HighlighterApp)
        app._document_lines = (
            "Aspirate - complete; > channel 1: SOURCE, A1, 5.0 uL",
            "Dispense - complete; > channel 1: TARGET, B1, 5.0 uL",
        )
        block = Block(1, 2, "Pipetting")

        with patch("hslviewer.app.summarize_block", return_value="lazy summary") as summarize:
            HighlighterApp._ensure_block_summary(app, block)
            HighlighterApp._ensure_block_summary(app, block)

        self.assertTrue(block.summary_ready)
        self.assertEqual(block.summary_text, "lazy summary")
        summarize.assert_called_once_with(app._document_lines, "Pipetting")


if __name__ == "__main__":
    unittest.main()
