from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from .theme import DEFAULT_THEME, ThemeName, normalize_theme_name


class PreferenceError(RuntimeError):
    """Raised when application preferences cannot be read or written."""


def settings_path() -> Path:
    """Return the platform-appropriate per-user settings file path."""

    override = os.environ.get("HSLVIEWER_CONFIG_DIR")
    if override:
        return Path(override) / "settings.json"
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA")
        if base:
            return Path(base) / "HSLViewer" / "settings.json"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "HSLViewer" / "settings.json"
    base = os.environ.get("XDG_CONFIG_HOME")
    return (Path(base) if base else Path.home() / ".config") / "hslviewer" / "settings.json"


def load_theme(path: Path | None = None) -> ThemeName:
    """Load the user's appearance choice, defaulting when no file exists."""

    preference_path = path or settings_path()
    if not preference_path.exists():
        return DEFAULT_THEME
    try:
        payload = json.loads(preference_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PreferenceError(
            f"Unable to read preferences from '{preference_path}': {exc}"
        ) from exc
    if not isinstance(payload, dict):
        raise PreferenceError(f"Preferences in '{preference_path}' must be a JSON object")
    return normalize_theme_name(payload.get("theme"))


def save_theme(theme_name: object, path: Path | None = None) -> None:
    """Persist the user's normalized appearance choice."""

    preference_path = path or settings_path()
    try:
        preference_path.parent.mkdir(parents=True, exist_ok=True)
        preference_path.write_text(
            json.dumps({"theme": normalize_theme_name(theme_name)}, indent=2),
            encoding="utf-8",
        )
    except OSError as exc:
        raise PreferenceError(
            f"Unable to save preferences to '{preference_path}': {exc}"
        ) from exc
