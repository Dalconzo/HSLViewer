"""Tests for pure timestamp parsing, formatting, and navigation helpers."""

from __future__ import annotations

from datetime import datetime
import unittest

from hslviewer.time_index import (
    build_time_index,
    format_datetime,
    format_time_of_day,
    nearest_datetime_line,
    nearest_time_line,
    parse_line_timestamp,
)


class TimestampParsingTests(unittest.TestCase):
    def test_fractional_timestamp_preserves_leading_zeros(self) -> None:
        parsed = parse_line_timestamp("2026-01-15 09:30:00.0012> SYSTEM : event")
        self.assertEqual(parsed.datetime_value, datetime(2026, 1, 15, 9, 30, 0, 1_200))
        self.assertAlmostEqual(parsed.seconds_since_midnight or 0.0, 34_200.0012)
        assert parsed.datetime_value is not None
        self.assertEqual(format_datetime(parsed.datetime_value), "2026-01-15 09:30:00.0012")
        self.assertEqual(format_time_of_day(parsed.seconds_since_midnight or 0.0), "09:30:00.0012")

    def test_whole_second_format_has_no_fraction(self) -> None:
        value = datetime(2026, 1, 15, 9, 30, 0)
        self.assertEqual(format_datetime(value), "2026-01-15 09:30:00")
        self.assertEqual(format_time_of_day(34_200), "09:30:00")

    def test_invalid_date_and_clock_values_are_rejected(self) -> None:
        invalid_clock = parse_line_timestamp("2026-01-15 25:61:61> SYSTEM : event")
        invalid_date = parse_line_timestamp("2026-02-30 09:30:00> SYSTEM : event")
        self.assertIsNone(invalid_clock.datetime_value)
        self.assertIsNone(invalid_clock.seconds_since_midnight)
        self.assertIsNone(invalid_date.datetime_value)
        self.assertEqual(invalid_date.seconds_since_midnight, 34_200.0)

    def test_no_timestamp_returns_empty_values(self) -> None:
        parsed = parse_line_timestamp("malformed synthetic line")
        self.assertIsNone(parsed.datetime_value)
        self.assertIsNone(parsed.seconds_since_midnight)

    def test_build_index_is_one_based_and_keeps_malformed_lines(self) -> None:
        index = build_time_index(
            ["2026-01-15 09:30:00> first", "malformed", "09:30:02.5 third"]
        )
        self.assertEqual(len(index.datetimes), 4)
        self.assertIsNone(index.datetimes[0])
        self.assertIsNone(index.datetimes[2])
        self.assertEqual(index.seconds_since_midnight[3], 34_202.5)


class NearestLineTests(unittest.TestCase):
    def test_nearest_datetime_line_ignores_missing_values(self) -> None:
        values = (
            None,
            datetime(2026, 1, 15, 9, 30, 0),
            None,
            datetime(2026, 1, 15, 9, 30, 10),
        )
        target = datetime(2026, 1, 15, 9, 30, 8)
        self.assertEqual(nearest_datetime_line(values, target), 3)

    def test_nearest_time_line_uses_earlier_line_on_tie(self) -> None:
        values = (None, 10.0, None, 20.0)
        self.assertEqual(nearest_time_line(values, 15.0), 1)

    def test_nearest_line_returns_none_without_candidates(self) -> None:
        self.assertIsNone(nearest_datetime_line((None, None), datetime.now()))
        self.assertIsNone(nearest_time_line((None, None), 1.0))


if __name__ == "__main__":
    unittest.main()
