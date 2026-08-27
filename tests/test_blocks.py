"""Tests for deterministic line classification and block construction."""

from __future__ import annotations

import unittest

from hslviewer.blocks import block_ranges, classify_line, classify_lines, summarize_block
from hslviewer.rules import CategoryRule


class ClassifyLineTests(unittest.TestCase):
    def test_each_supported_category(self) -> None:
        cases = {
            "Critical": "2026-01-15 09:30:00> ERROR : synthetic fault",
            "USER Trace": "2026-01-15 09:30:00> USER : Trace - complete; note",
            "Pipetting": "2026-01-15 09:30:00> SYSTEM : Aspirate - complete;",
            "CO-RE Gripper": "2026-01-15 09:30:00> SYSTEM : CO-RE Grip : Get - complete;",
            "Heater/Shaker (HSL)": "2026-01-15 09:30:00> SYSTEM : HSLHamHeaterShakerLib StartShaker",
            "System/Other": "2026-01-15 09:30:00> SYSTEM : Initialize - complete;",
        }
        for expected, line in cases.items():
            with self.subTest(expected=expected):
                self.assertEqual(classify_line(line), expected)

    def test_critical_rule_takes_precedence(self) -> None:
        line = "SYSTEM : Aspirate - ERROR; synthetic overlap"
        self.assertEqual(classify_line(line), "Critical")

    def test_errors_and_warnings_are_critical_case_insensitively(self) -> None:
        for marker in ("ERROR", "Error", "WARNING", "Warning"):
            with self.subTest(marker=marker):
                self.assertEqual(
                    classify_line(f"2026-01-15 09:30:00> {marker} : synthetic event"),
                    "Critical",
                )

    def test_malformed_input_has_safe_fallback(self) -> None:
        self.assertEqual(classify_line("MALFORMED SYNTHETIC LINE"), "System/Other")
        self.assertEqual(classify_line(""), "System/Other")

    def test_custom_ordered_rules_are_supported(self) -> None:
        rules = [
            CategoryRule("Synthetic Alert", r"ALERT", "#ff0000", "bold"),
            CategoryRule("Synthetic Device", r"DEVICE", "#00ff00"),
        ]
        self.assertEqual(classify_line("DEVICE ALERT", rules), "Synthetic Alert")
        self.assertEqual(classify_line("DEVICE ready", rules), "Synthetic Device")

    def test_custom_rules_reject_blank_names_and_patterns(self) -> None:
        with self.assertRaises(ValueError):
            CategoryRule("", r"valid", "#ffffff")
        with self.assertRaises(ValueError):
            CategoryRule("Valid", "", "#ffffff")


class BlockRangeTests(unittest.TestCase):
    def test_categories_are_one_based_and_group_contiguous_runs(self) -> None:
        lines = [
            "SYSTEM : first",
            "SYSTEM : second",
            "USER : Trace - complete; third",
            "Aspirate - complete; fourth",
            "Dispense - complete; fifth",
            "WARNING : sixth",
        ]
        categories = classify_lines(lines)
        self.assertEqual(categories[0], "")
        self.assertEqual(
            block_ranges(categories),
            [
                (1, 2, "System/Other"),
                (3, 3, "USER Trace"),
                (4, 5, "Pipetting"),
                (6, 6, "Critical"),
            ],
        )

    def test_empty_and_single_line_inputs(self) -> None:
        self.assertEqual(block_ranges(classify_lines([])), [])
        self.assertEqual(
            block_ranges(classify_lines(["SYSTEM : only"])),
            [(1, 1, "System/Other")],
        )

    def test_category_summaries_do_not_raise_on_malformed_lines(self) -> None:
        malformed = ["Aspirate channel x: missing fields", "\x00\udcff"]
        for category in (
            "Critical",
            "USER Trace",
            "Pipetting",
            "CO-RE Gripper",
            "Heater/Shaker (HSL)",
            "System/Other",
        ):
            with self.subTest(category=category):
                self.assertIsInstance(summarize_block(malformed, category), str)


if __name__ == "__main__":
    unittest.main()
