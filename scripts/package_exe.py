from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENTRY_SCRIPT = PROJECT_ROOT / "hamilton_log_highlighter.py"
DEFAULT_BUILD_DIR = PROJECT_ROOT / "build"
DEFAULT_DIST_DIR = PROJECT_ROOT / "dist"


@dataclass
class BuildConfig:
    """Configuration for a PyInstaller build run."""

    name: str
    mode: str
    dist_dir: Path
    build_dir: Path
    clean: bool
    pyinstaller_args: tuple[str, ...]


def parse_args(argv: Sequence[str]) -> BuildConfig:
    """Parse CLI arguments into a build configuration."""
    parser = argparse.ArgumentParser(
        description="Build a distributable executable for HSLViewer using PyInstaller."
    )
    parser.add_argument("--name", default="HSLViewer", help="Base name for the executable.")
    parser.add_argument(
        "--mode",
        choices=("onefile", "onedir"),
        default="onefile",
        help="Packaging mode: single executable or folder.",
    )
    parser.add_argument(
        "--dist-dir",
        type=Path,
        default=DEFAULT_DIST_DIR,
        help="Directory where artifacts are written.",
    )
    parser.add_argument(
        "--build-dir",
        type=Path,
        default=DEFAULT_BUILD_DIR,
        help="Temporary build directory for PyInstaller work files.",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Remove existing dist/build artifacts before running.",
    )
    parser.add_argument(
        "pyinstaller_args",
        nargs=argparse.REMAINDER,
        help="Additional options passed through to PyInstaller after '--'.",
    )
    ns = parser.parse_args(argv)
    extra = tuple(arg for arg in ns.pyinstaller_args if arg)
    return BuildConfig(
        name=ns.name,
        mode=ns.mode,
        dist_dir=ns.dist_dir,
        build_dir=ns.build_dir,
        clean=ns.clean,
        pyinstaller_args=extra,
    )


def ensure_pyinstaller() -> bool:
    """Return True when PyInstaller is importable."""
    try:
        import PyInstaller  # type: ignore  # noqa: F401
    except ImportError:
        return False
    return True


def remove_previous_artifacts(config: BuildConfig) -> None:
    """Delete build and dist directories when requested."""
    if config.clean and config.dist_dir.exists():
        shutil.rmtree(config.dist_dir)
    if config.clean and config.build_dir.exists():
        shutil.rmtree(config.build_dir)
    config.dist_dir.mkdir(parents=True, exist_ok=True)
    config.build_dir.mkdir(parents=True, exist_ok=True)


def build_command(config: BuildConfig) -> list[str]:
    """Return the PyInstaller command for the given configuration."""
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--windowed",
        "--name",
        config.name,
        "--distpath",
        str(config.dist_dir),
        "--workpath",
        str(config.build_dir),
        "--specpath",
        str(config.build_dir / "spec"),
    ]
    if config.mode == "onefile":
        cmd.append("--onefile")
    cmd.extend(config.pyinstaller_args)
    cmd.append(str(ENTRY_SCRIPT))
    return cmd


def run_build(command: list[str]) -> None:
    """Execute PyInstaller with streaming output."""
    result = subprocess.run(command, cwd=PROJECT_ROOT)
    if result.returncode != 0:
        raise SystemExit(result.returncode)


def artifact_path(config: BuildConfig) -> Path:
    """Compute the primary artifact path for display."""
    if config.mode == "onefile":
        suffix = ".exe" if sys.platform.startswith("win") else ""
        return config.dist_dir / f"{config.name}{suffix}"
    return config.dist_dir / config.name


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for the packaging helper script."""
    argv = argv if argv is not None else sys.argv[1:]
    config = parse_args(argv)
    if not ENTRY_SCRIPT.exists():
        raise SystemExit(f"Entry script not found: {ENTRY_SCRIPT}")
    if not ensure_pyinstaller():
        print("PyInstaller is required. Install it with 'pip install pyinstaller'.", file=sys.stderr)
        return 1
    remove_previous_artifacts(config)
    command = build_command(config)
    print("Running:", " ".join(command))
    run_build(command)
    target = artifact_path(config)
    if target.exists():
        print(f"Build complete -> {target}")
    else:
        print("Build finished, but the expected artifact was not found.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
