# Release readiness checklist

Use this checklist for the first public release and every subsequent release.
It is intentionally stricter than “the app starts on one machine.” Keep evidence
links or command output with the release notes.

## 1. Ownership, license, and privacy hard gates

- [x] David has confirmed ownership and the right to publish every source and
  asset in the release.
- [x] David selected the MIT License and a complete `LICENSE` file is present.
- [x] The README and package metadata identify the MIT License.
- [ ] `git ls-files` contains only deliberately generated synthetic traces.
- [ ] Git history was reviewed for production logs, secrets, proprietary assets,
  and sensitive identifiers—not only the current working tree.
- [ ] `examples/synthetic_demo.trc` passed the fixture review in
  `docs/privacy/synthetic-fixtures.md`.
- [ ] Screenshots/GIFs, issue examples, state files, paths, and diagnostic logs
  contain only synthetic, sanitized information.

Stop the release if any box above is uncertain. Removing a file in the latest
commit does not remove it from Git history or existing clones.

## 2. Version and documentation

- [ ] Select a semantic version and expose one consistent version from package
  metadata, application diagnostics, artifact names, tag, and release title.
- [ ] Move relevant `CHANGELOG.md` entries from Unreleased into a dated version.
- [ ] README purpose, clean-clone quick start, supported formats, supported
  Python/OS scope, privacy, limitations, and troubleshooting are current.
- [ ] Every README command was copied into a fresh, isolated clean clone and ran
  successfully.
- [ ] The screenshot/GIF was captured from `examples/synthetic_demo.trc` and
  shows highlighting, search/navigation, timestamps, a critical event, and
  pipetting evidence without private data.
- [ ] Published architecture decisions contain maintainer-reviewed rationale.
- [ ] The README development-transparency statement is current and approved.
- [ ] Quantitative time-saving language is backed by a linked reproducible task
  benchmark or documented user study. Otherwise use only the safe README claim.

## 3. Clean-clone and automated verification

In a new temporary directory, clone the release candidate. On Windows, run:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\python.exe -m hslviewer --help
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

On macOS or Linux, run:

```bash
python3.13 -m venv .venv
./.venv/bin/python -m pip install .
./.venv/bin/python -m hslviewer --help
./.venv/bin/python -m unittest discover -s tests -v
```

Substitute another supported Python 3.10-3.13 executable when required. Then
verify:

- [ ] Tests pass on every supported Python version.
- [ ] CI passes on `windows-latest`, `macos-latest`, and `ubuntu-latest` if all
  three remain claimed.
- [ ] The integration test opens/processes the committed synthetic trace without
  requiring private data or network access.
- [ ] Invalid UTF-8, malformed lines, timestamps, errors/warnings, search,
  classification, blocks, and pipetting events have regression coverage.
- [ ] Automated jobs do not depend on untracked files or a developer's saved
  `*.state.json` data.

The commands intentionally invoke the isolated interpreter directly; virtual
environment activation is not required.

## 4. Manual desktop matrix

For each claimed operating system, record OS version, Python version, display
scale, tester, date, and result:

| OS | Python | Display/scale | Tester/date | Result/evidence |
| --- | --- | --- | --- | --- |
| Windows | Pending | Pending | Pending | Pending |
| macOS | Pending | Pending | Pending | Pending |
| Linux + desktop/Tk | Pending | Pending | Pending | Pending |

Manual checks:

- [ ] Start with no file, use Open, and load `examples/synthetic_demo.trc`.
- [ ] Start with the fixture path on the command line.
- [ ] Verify colors plus a non-color indication for every category.
- [ ] Toggle light/dark mode with the command bar and `Ctrl+Shift+T`; inspect
  log text, legend, gutter, search/marks, selections, dialogs, and pipetting
  tables in both modes.
- [ ] Exercise collapse/expand/hide/show/focus and keyboard navigation.
- [ ] Exercise literal, case-sensitive, whole-word, regex, and summary search.
- [ ] Exercise Go To line/time, jump palette, selection durations, and the
  pipetting selection panel.
- [ ] Reload and reopen; confirm view state behavior and user-facing errors.
- [ ] Test a read-only input directory and a malformed/invalid-encoding fixture.
- [ ] Verify focus states and a keyboard-only core workflow.

## 5. Performance evidence

- [x] A generated 100,000-line and 1,000,000-line pure-parser baseline records
  file sizes and hardware in `benchmarks/README.md` and its linked JSON record.
  It is explicitly not a render or user-task benchmark.
- [x] A real visible-window Tk pipeline baseline separately records read,
  incremental parse, first paint, ready, maximum work-slice, and heartbeat
  measurements at 100,000 and 1,000,000 generated lines.
- [x] Generate the public large-log corpus from the documented deterministic
  script (no random seed is used); do not enlarge a production trace.
- [ ] Record commit, operating system, CPU, RAM, storage, Python version, file
  size, line count, cold/warm status, and measurement method.
- [x] Publish parse, first-paint, and usable-render timings separately; keep the
  combined incremental classification/index stage labeled as parse.
- [ ] Publish median and spread across repeated runs rather than the best run.
- [x] Compare results with the thresholds in `AGENTS.md` and label missed targets.
- [x] Do not claim 100,000-line or 1,000,000-line support without measurements
  at those sizes. The README explicitly declines a million-line responsiveness
  claim because that run misses both guardrails.

## 6. Build and artifact verification

- [ ] Run the **Build release candidate artifacts** workflow manually against
  the intended release commit and provide the exact version from
  `pyproject.toml`. This builds, clean-installs, and checksums a wheel but does
  not publish a tag or GitHub Release.
- [ ] Build source/wheel and any desktop artifact from the release commit in a
  clean environment using the documented, exact command.
- [ ] Build the Windows setup and portable ZIP with
  `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build_windows_release.ps1 -Python .\.venv\Scripts\python.exe -Bootstrap`.
- [ ] Record build tool and versions; do not rely on a developer's stale
  `build/` or `dist/` directory.
- [ ] Install the wheel into a fresh environment and repeat CLI/tests.
- [ ] Launch each desktop artifact on the OS it targets and run the synthetic
  walkthrough.
- [ ] Inspect artifact contents for fixtures, paths, debug logs, caches, secrets,
  and unintended source data.
- [ ] Give artifacts unambiguous version/OS/architecture names.
- [ ] Generate SHA-256 checksums after final artifacts are built.
- [ ] On a clean Windows account, install without elevation, confirm HSLViewer
  in Default Apps, double-click the synthetic `.trc`, then uninstall and verify
  that the HSLViewer handler is removed.
- [ ] Code-sign public Windows artifacts. Until then, document the expected
  unknown-publisher/SmartScreen warning and require checksum verification.

PowerShell:

```powershell
Get-FileHash -Algorithm SHA256 .\dist\HSLViewer-* | Format-Table Hash, Path
```

macOS/Linux:

```console
shasum -a 256 dist/HSLViewer-* > SHA256SUMS
shasum -a 256 --check SHA256SUMS
```

On Linux, `sha256sum` and `sha256sum --check SHA256SUMS` are equivalent when
available. Produce a checked-in or attached `SHA256SUMS` file with relative
artifact names. Generate checksums separately on each platform if artifacts are
built independently.

## 7. Publish (manual owner action)

- [ ] Confirm the release commit and working tree are clean.
- [ ] Create an annotated, signed tag when signing is configured.
- [ ] Push the tag only after all gates pass.
- [ ] Create release notes from the changelog, including limitations and
  platform-specific verification.
- [ ] Upload only tested artifacts plus `SHA256SUMS` (and signatures when used).
- [ ] Download artifacts from the release page and verify checksums again.
- [ ] Install/run the downloaded artifact, then record the evidence link.

Tagging and publication are intentionally manual owner actions. Ownership and
the MIT licensing decision are confirmed; this document still does not
authorize creating a tag or publishing a release on David's behalf.

## Release evidence record

- Version/tag: **Pending**
- Commit: **Pending**
- CI run: **Pending**
- Test report: **Pending**
- Performance report: **Pending**
- Manual matrix: **Pending**
- Artifact/checksum links: **Pending**
- Owner approval/date: **Pending**
