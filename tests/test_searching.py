"""Tests for pure search matching and ordered filtering."""

from __future__ import annotations

import unittest

from hslviewer.searching import (
    SearchMatch,
    SearchOptions,
    SearchQueryError,
    compile_pattern,
    count_matches,
    iter_matches,
    ordered_token_filter,
)


class PatternCompilationTests(unittest.TestCase):
    def test_blank_query_has_no_pattern(self) -> None:
        self.assertIsNone(compile_pattern(SearchOptions("")))

    def test_invalid_regular_expression_has_domain_error(self) -> None:
        with self.assertRaises(SearchQueryError):
            compile_pattern(SearchOptions("(", regular_expression=True))

    def test_whole_word_is_case_insensitive_by_default(self) -> None:
        pattern = compile_pattern(SearchOptions("cat", whole_word=True))
        assert pattern is not None
        matches = list(iter_matches(["Cat scatter cat."], pattern))
        self.assertEqual(matches, [SearchMatch(1, 0, 3), SearchMatch(1, 12, 15)])

    def test_case_sensitive_search_distinguishes_case(self) -> None:
        pattern = compile_pattern(SearchOptions("Token", case_sensitive=True))
        assert pattern is not None
        self.assertEqual(list(iter_matches(["token Token TOKEN"], pattern)), [SearchMatch(1, 6, 11)])

    def test_literal_query_escapes_regex_metacharacters(self) -> None:
        pattern = compile_pattern(SearchOptions("a+b"))
        assert pattern is not None
        self.assertEqual(list(iter_matches(["a+b aaab"], pattern)), [SearchMatch(1, 0, 3)])


class MatchIterationTests(unittest.TestCase):
    def test_prefix_lengths_hide_inline_summary_text(self) -> None:
        lines = ["needle summary | body needle"]
        pattern = compile_pattern(SearchOptions("needle"))
        assert pattern is not None
        matches = list(iter_matches(lines, pattern, prefix_lengths={1: 17}))
        self.assertEqual(matches, [SearchMatch(1, 22, 28)])

    def test_excluded_ranges_are_sorted_and_inclusive(self) -> None:
        lines = ["token one", "token two", "token three", "token four", "token five"]
        pattern = compile_pattern(SearchOptions("token"))
        assert pattern is not None
        matches = list(iter_matches(lines, pattern, excluded_ranges=((4, 5), (2, 2))))
        self.assertEqual([match.line_number for match in matches], [1, 3])

    def test_count_and_limit_share_iteration_semantics(self) -> None:
        pattern = compile_pattern(SearchOptions("x"))
        assert pattern is not None
        lines = ["xxx", "xxx"]
        self.assertEqual(count_matches(lines, pattern), 6)
        self.assertEqual(count_matches(lines, pattern, limit=4), 4)


class OrderedFilterTests(unittest.TestCase):
    def test_tokens_must_appear_in_order_and_output_order_is_preserved(self) -> None:
        values = [
            "Alpha middle Beta",
            "Beta then Alpha",
            "alpha beta gamma",
            "alphaBETAl soup",
        ]
        self.assertEqual(
            ordered_token_filter(values, "alpha beta"),
            ["Alpha middle Beta", "alpha beta gamma", "alphaBETAl soup"],
        )

    def test_blank_filter_returns_all_values_in_original_order(self) -> None:
        values = ["second", "first"]
        self.assertEqual(ordered_token_filter(values, "   "), values)


if __name__ == "__main__":
    unittest.main()
