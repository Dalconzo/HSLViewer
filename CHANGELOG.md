# Changelog

All notable changes to HSLViewer will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Version numbers follow [Semantic Versioning](https://semver.org/) with PEP 440
development suffixes used between published releases.

## [Unreleased]

### Added

- Clean-clone documentation centered on the `python -m hslviewer` entry point
  and a deliberately synthetic demonstration trace.
- The MIT License and corresponding package metadata.
- A typed, ordered custom-rule extension seam and integration guide, without
  representing it as a dynamic plugin loader.
- Privacy guidance for synthetic fixtures and issue reports.
- Cross-platform standard-library CI for Windows, macOS, and Linux, including
  wheel-build and tracked-source hygiene checks.
- A manual, non-publishing wheel build workflow with clean-install verification
  and SHA-256 checksum generation.
- Release and checksum review checklists plus a concise development-transparency
  statement.
- Installable package metadata, the `python -m hslviewer` launcher, and a
  backwards-compatible legacy launcher shim.
- Pure parser, timestamp-index, search, packaging, and appearance modules with
  92 standard-library tests covering classification, blocks, pipetting,
  malformed data, encodings, search behavior, persisted state, and the
  synthetic integration path.
- Reproducible 100,000-line and 1,000,000-line parser benchmarks with recorded
  environment, input size, and methodology.
- A cancellable, time-sliced Tk loading pipeline plus visible-window 100,000-line
  and 1,000,000-line first-paint/render benchmark records.
- Incremental parser, scheduler, lazy block-tagging, and pipetting-presentation
  regression coverage.
- A one-command Windows release builder producing a standalone application,
  per-user setup executable, portable ZIP, and SHA-256 checksums.
- Safe `.trc` Open With and Default Apps registration, including a guided
  Windows confirmation step and uninstall cleanup.
- A persistent runtime light/dark toggle with complete surface, semantic text,
  search, selection, gutter, legend, and pipetting-table palettes.
- Public security guidance and an illustrative interface preview containing only
  synthetic data.

### Changed

- Updated checkout and Python setup workflows to their Node 24 action majors,
  and made the tracked-source hygiene check shell-neutral across CI platforms.
- Unified the desktop window and dialog branding under the HSLViewer name.
- Centralized appearance tokens and made open windows retheme without reparsing
  or rebuilding the active log.
- Restructured the README into self-service Windows installer, source,
  verification, update, removal, troubleshooting, contributor, and release
  build paths with copy/paste commands that do not require environment
  activation.
- Reframed platform support and performance statements around available
  evidence rather than unverified claims.
- Moved file read/decode off the Tk thread and split insertion, parsing, tagging,
  and presentation enrichment into bounded event-loop work units.
- Deferred automatic pipetting presentation for files above 250,000 lines and
  block summaries until collapse.
- Corrected persisted-state validation, live search counts, hidden-range search
  behavior, empty-log navigation, and fractional timestamp formatting.
- Preserved the encoding-edge synthetic fixture as exact bytes across Windows
  and POSIX Git checkouts so clean-clone regression tests are deterministic.

### Security

- Removed documentation that directed users to a production-looking sample;
  public examples must now be independently generated synthetic data.
- Updated the pinned setuptools build backend to 83.0.0 for its Unicode
  normalization exclusion fix (GHSA-h35f-9h28-mq5c).

## Release links

Current development targets `0.2.0`. The source-only `v0.1.0` prerelease is
retained as an immutable historical snapshot; it has no packaged artifacts.

- [v0.1.0 prerelease](https://github.com/Dalconzo/HSLViewer/releases/tag/v0.1.0)
