"""Regression tests for desktop build and Windows association metadata."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts.package_exe import (
    BuildConfig,
    ENTRY_SCRIPT,
    build_command,
    numeric_version,
    parse_args,
    read_project_version,
    render_windows_version_info,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
INSTALLER_SCRIPT = REPOSITORY_ROOT / "packaging" / "windows" / "HSLViewer.iss"
WINDOWS_BUILD_SCRIPT = REPOSITORY_ROOT / "scripts" / "build_windows_release.ps1"


class ExecutableBuildTests(unittest.TestCase):
    def test_project_version_is_available_to_artifact_builds(self) -> None:
        self.assertEqual(read_project_version(), "0.2.0-dev.0")
        self.assertEqual(numeric_version("0.1.0"), (0, 1, 0, 0))
        self.assertEqual(numeric_version("0.2.0-dev.0"), (0, 2, 0, 0))
        self.assertEqual(numeric_version("2.4.1-rc1"), (2, 4, 1, 0))

    def test_invalid_windows_version_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "unsupported project version"):
            numeric_version("release-next")
        with self.assertRaisesRegex(ValueError, "exceeds 65535"):
            numeric_version("1.70000.0")

    def test_build_command_uses_packaging_entry_and_version_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = BuildConfig(
                name="HSLViewer",
                mode="onedir",
                dist_dir=root / "dist",
                build_dir=root / "build",
                clean=False,
                pyinstaller_args=("--log-level", "WARN"),
            )
            version_file = root / "version.txt"

            command = build_command(config, version_file)

        self.assertIn("--windowed", command)
        self.assertIn("--noupx", command)
        self.assertNotIn("--onefile", command)
        self.assertEqual(command[-1], str(ENTRY_SCRIPT))
        self.assertEqual(command[command.index("--version-file") + 1], str(version_file))
        self.assertEqual(command[-3:-1], ["--log-level", "WARN"])

    def test_passthrough_separator_is_not_sent_to_pyinstaller(self) -> None:
        config = parse_args(["--mode", "onedir", "--", "--log-level", "INFO"])
        self.assertEqual(config.pyinstaller_args, ("--log-level", "INFO"))

    def test_version_resource_contains_product_identity(self) -> None:
        rendered = render_windows_version_info("0.2.0-dev.0", "HSLViewer")
        self.assertIn("filevers=(0, 2, 0, 0)", rendered)
        self.assertIn("HSLViewer desktop log viewer", rendered)
        self.assertIn("HSLViewer.exe", rendered)


class WindowsInstallerMetadataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.installer = INSTALLER_SCRIPT.read_text(encoding="utf-8")
        cls.builder = WINDOWS_BUILD_SCRIPT.read_text(encoding="utf-8")

    def test_installer_is_per_user_and_refreshes_associations(self) -> None:
        self.assertIn("PrivilegesRequired=lowest", self.installer)
        self.assertIn("ChangesAssociations=yes", self.installer)
        self.assertIn(r'DefaultDirName={localappdata}\Programs\{#MyAppName}', self.installer)

    def test_trace_open_command_quotes_executable_and_path(self) -> None:
        self.assertIn(
            'ValueData: """{app}\\{#MyAppExeName}"" ""%1"""',
            self.installer,
        )

    def test_installer_registers_default_apps_without_replacing_userchoice(self) -> None:
        self.assertIn(r'Software\Classes\.trc\OpenWithProgids', self.installer)
        self.assertIn('ValueType: string; ValueName: "{#MyAppProgID}"', self.installer)
        self.assertIn(r'Applications\{#MyAppExeName}\SupportedTypes', self.installer)
        self.assertIn(r'Software\RegisteredApplications', self.installer)
        self.assertIn("registeredAppUser=HSLViewer", self.installer)
        self.assertNotIn(
            'Subkey: "Software\\Classes\\.trc"; ValueType: string; ValueName: ""',
            self.installer,
        )

    def test_builder_emits_installer_portable_zip_and_checksums(self) -> None:
        self.assertIn("windows-x64-portable.zip", self.builder)
        self.assertIn("windows-x64-setup", self.installer)
        self.assertIn("SHA256SUMS.windows.txt", self.builder)


if __name__ == "__main__":
    unittest.main()
