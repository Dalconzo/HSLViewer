"""Tests for safe per-log state persistence."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

from hslviewer.state import StateError, load, reset, save, state_path


class FontStub:
    def __init__(self) -> None:
        self.size: int | None = None

    def configure(self, *, size: int) -> None:
        self.size = size


class RootStub:
    def __init__(self) -> None:
        self.current_geometry = "1280x800+20+20"

    def geometry(self, value: str | None = None) -> str:
        if value is not None:
            self.current_geometry = value
        return self.current_geometry


def make_app(filepath: Path | None) -> SimpleNamespace:
    """Return the minimum application-shaped object needed by state.py."""
    return SimpleNamespace(
        filepath=filepath,
        base_font_size=14,
        base_font=FontStub(),
        bold_font=FontStub(),
        italic_font=FontStub(),
        gutter_font=FontStub(),
        compact_lines=True,
        focus_category="Critical",
        hidden_categories={"System/Other", "USER Trace"},
        hover_enabled=False,
        colorize_summaries=False,
        show_collapsed_stripes=False,
        focus_summary_colors_exclusive=False,
        root=RootStub(),
    )


class StatePersistenceTests(unittest.TestCase):
    def test_first_save_succeeds_when_outline_visible_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            log_path = Path(directory) / "synthetic.trc"
            log_path.write_text("synthetic", encoding="utf-8")
            app = make_app(log_path)
            save(app)
            saved_path = state_path(app)
            assert saved_path is not None
            stored = json.loads(saved_path.read_text(encoding="utf-8"))

        self.assertFalse(stored["outline"])
        self.assertEqual(stored["hidden"], ["System/Other", "USER Trace"])
        self.assertEqual(stored["geometry"], "1280x800+20+20")

    def test_corrupt_json_raises_state_error(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            log_path = Path(directory) / "synthetic.trc"
            app = make_app(log_path)
            saved_path = state_path(app)
            assert saved_path is not None
            saved_path.write_text("{not-json", encoding="utf-8")
            with self.assertRaisesRegex(StateError, "Unable to load settings"):
                load(app)

    def test_valid_json_with_invalid_hidden_schema_raises_state_error(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            log_path = Path(directory) / "synthetic.trc"
            app = make_app(log_path)
            saved_path = state_path(app)
            assert saved_path is not None
            saved_path.write_text('{"hidden": null}', encoding="utf-8")

            with self.assertRaisesRegex(StateError, "hidden"):
                load(app)

            reset(app)
            self.assertEqual(app.hidden_categories, set())
            self.assertIsNone(app.focus_category)

    def test_no_state_file_applies_defaults_and_returns_false(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            app = make_app(Path(directory) / "synthetic.trc")
            loaded = load(app)

        self.assertFalse(loaded)
        self.assertEqual(app.base_font_size, 11)
        self.assertFalse(app.compact_lines)
        self.assertIsNone(app.focus_category)
        self.assertEqual(app.hidden_categories, set())
        self.assertTrue(app.hover_enabled)
        self.assertFalse(app.outline_visible)
        self.assertTrue(app.colorize_summaries)
        self.assertTrue(app.show_collapsed_stripes)
        self.assertTrue(app.focus_summary_colors_exclusive)
        self.assertEqual(app.base_font.size, 11)
        self.assertEqual(app.gutter_font.size, 10)

    def test_no_log_path_has_no_state_path_and_save_is_noop(self) -> None:
        app = make_app(None)
        self.assertIsNone(state_path(app))
        self.assertIsNone(save(app))


if __name__ == "__main__":
    unittest.main()
