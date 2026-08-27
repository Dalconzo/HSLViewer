"""Tests for appearance palettes and persistent user preferences."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from hslviewer.preferences import PreferenceError, load_theme, save_theme
from hslviewer.theme import (
    DARK,
    LIGHT,
    PALETTES,
    category_color,
    color_mapping,
    contrast_ratio,
    normalize_theme_name,
)


class PaletteTests(unittest.TestCase):
    def test_palettes_have_identical_tokens(self) -> None:
        self.assertEqual(set(DARK), set(LIGHT))

    def test_text_colors_meet_normal_text_contrast(self) -> None:
        semantic_tokens = (
            "fg",
            "category_critical",
            "category_user_trace",
            "category_pipetting",
            "category_gripper",
            "category_hsl",
            "category_system",
            "pipette_lab_fg",
            "pipette_src_fg",
            "pipette_dst_fg",
            "pipette_volume_fg",
        )
        for theme_name, palette in PALETTES.items():
            for token in semantic_tokens:
                with self.subTest(theme=theme_name, token=token):
                    self.assertGreaterEqual(
                        contrast_ratio(palette[token], palette["bg"]),
                        4.5,
                    )
            with self.subTest(theme=theme_name, token="muted"):
                self.assertGreaterEqual(
                    contrast_ratio(palette["muted"], palette["panel"]),
                    4.5,
                )
            with self.subTest(theme=theme_name, token="gutter_fg"):
                self.assertGreaterEqual(
                    contrast_ratio(palette["gutter_fg"], palette["gutter_bg"]),
                    4.5,
                )

    def test_selection_colors_remain_readable(self) -> None:
        for theme_name, palette in PALETTES.items():
            with self.subTest(theme=theme_name, surface="selection"):
                self.assertGreaterEqual(
                    contrast_ratio(palette["fg"], palette["selection"]),
                    4.5,
                )

    def test_highlight_surfaces_keep_text_readable(self) -> None:
        foreground_override_surfaces = (
            "search_hit_bg",
            "search_current_bg",
            "mark_bg",
        )
        semantic_tokens = (
            "category_critical",
            "category_user_trace",
            "category_pipetting",
            "category_gripper",
            "category_hsl",
            "category_system",
            "pipette_lab_fg",
            "pipette_src_fg",
            "pipette_dst_fg",
            "pipette_volume_fg",
        )
        for theme_name, palette in PALETTES.items():
            for surface in foreground_override_surfaces:
                with self.subTest(theme=theme_name, surface=surface):
                    self.assertGreaterEqual(
                        contrast_ratio(palette["fg"], palette[surface]),
                        4.5,
                    )
            for token in semantic_tokens:
                with self.subTest(theme=theme_name, token=token, surface="hover"):
                    self.assertGreaterEqual(
                        contrast_ratio(palette[token], palette["hover_bg"]),
                        4.5,
                    )
            with self.subTest(theme=theme_name, surface="tree_selection"):
                self.assertGreaterEqual(
                    contrast_ratio(palette["tree_sel_fg"], palette["tree_sel_bg"]),
                    4.5,
                )

    def test_builtin_category_uses_theme_color(self) -> None:
        self.assertEqual(
            category_color(LIGHT, "Critical", "#000000"),
            LIGHT["category_critical"],
        )
        self.assertEqual(
            category_color(LIGHT, "Plugin Event", "#123456"),
            "#123456",
        )

    def test_color_mapping_covers_every_palette_token(self) -> None:
        mapping = color_mapping(DARK, LIGHT)
        for key, old_color in DARK.items():
            self.assertEqual(mapping[old_color.lower()], LIGHT[key])

    def test_unknown_theme_uses_default(self) -> None:
        self.assertEqual(normalize_theme_name("sepia"), "dark")


class PreferenceTests(unittest.TestCase):
    def test_missing_preferences_use_dark_mode(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            self.assertEqual(load_theme(path), "dark")

    def test_theme_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "settings.json"
            save_theme("light", path)

            self.assertEqual(load_theme(path), "light")
            self.assertEqual(
                json.loads(path.read_text(encoding="utf-8")),
                {"theme": "light"},
            )

    def test_malformed_preferences_raise_clear_error(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text("{bad-json", encoding="utf-8")

            with self.assertRaisesRegex(PreferenceError, "Unable to read preferences"):
                load_theme(path)


if __name__ == "__main__":
    unittest.main()
