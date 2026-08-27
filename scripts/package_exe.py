from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENTRY_SCRIPT = PROJECT_ROOT / "packaging" / "desktop_entry.py"
PROJECT_METADATA = PROJECT_ROOT / "pyproject.toml"
DEFAULT_BUILD_DIR = PROJECT_ROOT / "build"
DEFAULT_DIST_DIR = PROJECT_ROOT / "dist"
PROJECT_VERSION_PATTERN = re.compile(r'^version\s*=\s*"(?P<version>[^"]+)"$', re.MULTILINE)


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
    extra = tuple(arg for arg in ns.pyinstaller_args if arg and arg != "--")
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
    (config.build_dir / "spec").mkdir(parents=True, exist_ok=True)


def read_project_version(metadata_path: Path = PROJECT_METADATA) -> str:
    """Read the PEP 621 project version without importing the package."""
    match = PROJECT_VERSION_PATTERN.search(metadata_path.read_text(encoding="utf-8"))
    if match is None:
        raise ValueError(f"project version not found in {metadata_path}")
    return match.group("version")


def numeric_version(version: str) -> tuple[int, int, int, int]:
    """Convert a semantic release version to Windows' four-integer format."""
    release = version.partition("+")[0].partition("-")[0]
    values = release.split(".")
    if not values or len(values) > 4 or any(not value.isdigit() for value in values):
        raise ValueError(f"unsupported project version for Windows metadata: {version}")
    numbers = tuple(int(value) for value in values)
    if any(number > 65535 for number in numbers):
        raise ValueError(f"Windows version component exceeds 65535: {version}")
    return (numbers + (0, 0, 0, 0))[:4]


def render_windows_version_info(version: str, executable_name: str) -> str:
    """Render the PyInstaller version resource for the desktop executable."""
    version_tuple = numeric_version(version)
    return f"""VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={version_tuple},
    prodvers={version_tuple},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        '040904B0',
        [StringStruct('CompanyName', 'David Dalconzo'),
         StringStruct('FileDescription', 'HSLViewer desktop log viewer'),
         StringStruct('FileVersion', '{version}'),
         StringStruct('InternalName', 'HSLViewer'),
         StringStruct('LegalCopyright', 'Copyright (c) 2026 David Dalconzo'),
         StringStruct('OriginalFilename', '{executable_name}.exe'),
         StringStruct('ProductName', 'HSLViewer'),
         StringStruct('ProductVersion', '{version}')])
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


def write_windows_version_info(config: BuildConfig) -> Path:
    """Write version metadata under the disposable build directory."""
    target = config.build_dir / "windows-version-info.txt"
    target.write_text(
        render_windows_version_info(read_project_version(), config.name),
        encoding="utf-8",
    )
    return target


def build_command(config: BuildConfig, version_file: Path | None = None) -> list[str]:
    """Return the PyInstaller command for the given configuration."""
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--windowed",
        "--noupx",
        "--name",
        config.name,
        "--distpath",
        str(config.dist_dir),
        "--workpath",
        str(config.build_dir),
        "--specpath",
        str(config.build_dir / "spec"),
        "--paths",
        str(PROJECT_ROOT),
    ]
    if config.mode == "onefile":
        cmd.append("--onefile")
    if version_file is not None:
        cmd.extend(("--version-file", str(version_file)))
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
    version_file = None
    if sys.platform.startswith("win"):
        version_file = write_windows_version_info(config)
    command = build_command(config, version_file)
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
