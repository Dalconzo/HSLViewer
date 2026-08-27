"""GUI-controller regression tests that do not require a display."""

from __future__ import annotations

from types import SimpleNamespace
import unittest

from hslviewer.app import HighlighterApp
from hslviewer.panels import _do_goto
from hslviewer.search import SearchController


class _Value:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value


class SearchPanelStateTests(unittest.TestCase):
    def test_live_pattern_reads_uncommitted_panel_controls(self) -> None:
        statuses: list[str] = []
        controller = SearchController(
            SimpleNamespace(_set_status=statuses.append), SimpleNamespace()
        )
        controller.query = "stale"
        controller._entry = _Value("LIVE_[0-9]+")
        controller._case_var = _Value(True)
        controller._regex_var = _Value(True)
        controller._whole_var = _Value(False)

        pattern = controller._pattern(from_panel=True)

        self.assertIsNotNone(pattern)
        assert pattern is not None
        self.assertIsNotNone(pattern.search("LIVE_42"))
        self.assertIsNone(pattern.search("live_42"))
        self.assertEqual(statuses, [])


class TimingPresentationTests(unittest.TestCase):
    def test_subsecond_duration_is_not_truncated_to_zero(self) -> None:
        formatted = HighlighterApp._format_duration(None, 0.0012)
        self.assertEqual(formatted, "0.0012s")

    def test_fractional_time_of_day_is_preserved(self) -> None:
        formatted = HighlighterApp._format_tod_label(None, 9 * 3600 + 0.0012)
        self.assertEqual(formatted, "09:00:00.0012")


class EmptyGoToTests(unittest.TestCase):
    def test_empty_log_reports_failure_without_revealing_a_line(self) -> None:
        statuses: list[str] = []
        revealed: list[int] = []
        app = SimpleNamespace(
            total_lines=0,
            _set_status=statuses.append,
            _reveal_and_see_line=revealed.append,
        )

        _do_goto(app, "1", "")

        self.assertEqual(statuses, ["Go To: the log is empty"])
        self.assertEqual(revealed, [])


if __name__ == "__main__":
    unittest.main()
