# Progress Log

- 2026-08-26 - Canonical public repository.
  - Replaced the unrelated default-branch history with a clean root snapshot of
    the verified application while preserving both prior histories as local-only
    archive branches.
  - Removed evaluator-oriented drafts and temporary branch instructions from the
    public tree; retained tests, benchmarks, privacy policy, Beads planning,
    security guidance, and a synthetic-data interface preview.
  - Verified an anonymous clean clone of public `main`: normal package install,
    launcher help, and all 92 tests passed before removing the staging branch.
  - Preserved the existing source-only `v0.1.0` prerelease as historical and
    advanced current package metadata to `0.2.0-dev.0` rather than moving a
    published tag.
  - Resolved GitHub's moderate setuptools alert by updating the pinned build
    backend to 83.0.0, then fixed POSIX hygiene-step escaping and upgraded the
    Node 24-based checkout/setup actions; all eight CI matrix jobs passed.

- 2026-08-23 — MIT license and responsive loading slice.
  - Recorded David's ownership confirmation and MIT selection; added the full
    license plus package, README, changelog, and release-checklist metadata.
  - Replaced the synchronous load/classify/tag/enrich path with worker-based
    read/decode followed by cancellable 8 ms Tk work slices for insertion,
    deterministic parsing, tagging, and pipetting presentation.
  - Added incremental parser equivalence coverage, toolkit-independent scheduler
    tests, controller integration coverage, and pure pipetting presentation
    tests; the complete suite passes on the local interpreter.
  - Published real visible-window Tk measurements: 100,000 lines first painted
    in 58.5 ms with a 10.7 ms maximum work slice; the 1,000,000-line run missed
    both guardrails at 334.7 ms and 61.3 ms and remains a documented stretch
    issue rather than a support claim.

- 2026-08-23 — Public release foundation.
  - Initialized project-local Beads epic `hsl-0qe` with dependency-ordered
    packaging, privacy, testing, architecture, CI, documentation, benchmark,
    human-review, and release work.
  - Removed the ignored production-looking trace and replaced it with a
    deterministic generator plus synthetic demo and encoding-edge fixtures.
  - Added installable package metadata, `python -m hslviewer`, a console entry
    point, and a backward-compatible root launcher.
  - Added pure parser, timestamp, and search modules and integrated them with
    the Tk controllers; fixed first-save state persistence, hidden-category
    search behavior, and fractional timestamp formatting.
  - Added the initial 50 standard-library tests, cross-platform CI,
    privacy-safe issue templates, proposed ADRs, release/checksum workflow, and
    100k/1M parser benchmark evidence.
  - Remaining human gates: David-reviewed rationale and AI-assistance statement,
    manual GUI/platform verification, screenshot, and release publication
    approval.

- 2026-08-26 - Windows desktop distribution pipeline.
  - Added a per-user Windows installer that bundles Python/Tk, registers a
    versioned `.trc` ProgID plus Default Apps capabilities, and opens the exact
    Windows settings page for user confirmation without replacing `UserChoice`.
  - Added a single release-build command for a versioned setup EXE, portable
    ZIP, and SHA-256 manifest; added executable version metadata and a dedicated
    packaging entry point.
  - Added packaging regression coverage, CI install/registry/open/uninstall
    verification, and end-user documentation for checksums, unsigned-candidate
    warnings, silent installation, and Windows default-app behavior.
  - Built the 0.1.0 setup and portable ZIP locally with Python 3.13.14,
    PyInstaller 6.16.0, and Inno Setup 6.7.3; all 82 tests passed. A per-user
    install opened a synthetic trace from a quoted path containing spaces,
    registered Default Apps, Open With, and SupportedTypes metadata, preserved
    `UserChoice`, and removed its owned keys and files during uninstall.

- 2026-08-26 - Light/dark appearance system.
  - Added complete centralized palettes for application surfaces, built-in log
    categories, search/current matches, marks, selection, hover, gutter,
    pipetting annotations, and tables.
  - Added a command-bar Light toggle and `Ctrl+Shift+T`; open windows retheme in
    place and native Windows titlebars receive the matching DWM preference.
  - Persisted the theme as a per-user setting rather than coupling it to a log
    sidecar, with safe fallback for missing or malformed settings.
  - Added automated palette parity, contrast, mapping, and preference tests.

- 2026-08-26 - Self-service repository onboarding.
  - Reorganized the README around distinct Windows installer, Windows source,
    macOS/Linux source, contributor, and release-builder paths.
  - Added prerequisite checks, first-run verification with the synthetic trace,
    exact update/removal steps, settings locations, private-repository guidance,
    and setup-focused troubleshooting.
  - Removed activation as a setup dependency by invoking each virtual
    environment's Python directly; aligned the release checklist commands.
  - Verified all 19 README links and completed a disposable Python 3.13 install,
    installed-package isolation check, launcher check, and 92-test run using
    the documented Windows interpreter pattern.
  - A first committed clean-clone run exposed Windows line-ending conversion in
    the raw encoding-edge fixture; added an exact `.gitattributes` rule before
    repeating the cross-checkout validation.
  - Repeated from clean clone `53f55a5`: normal package installation, launcher,
    Tk 8.6 import, all 92 tests, all 19 README links, and tracked-tree integrity
    passed on Windows.
  - Temporarily pinned source-install clone commands to a staged branch because
    remote `main` had unrelated replacement history and was not yet replaced.
  - Repeated the setup from the GitHub staging branch at
    `9389c3b`; package installation, launcher verification, and all 92 tests
    passed before the disposable clone was removed.

- 2025-09-29 — Phase 3 completed (Panels polish).
  - Completed:
    - Find panel: live match count with position (n of N), throttled updates; containers migrated to ttk; padding normalized.
    - Go To panel: ttk containers/labels, consistent spacing; subtle hint color.
    - Jump palette: ttk container/label; consistent spacing.
    - Jump/Outline lists: dark selection foreground and dark focus border.

- 2025-09-29 â€” Phase 2 completed (Custom CommandBar).
  - Completed:
    - Replaced native tk.Menu with custom CommandBar and dark popovers.
    - Ensured native menubar is fully removed and not constructed.
    - Verified command-surface controls use ttk with dark styles.
  - Notes:
    - Popover actions mirror prior menu options; keyboard bindings remain.

- 2025-09-16 â€” Baseline assessment and next actions captured.
  - Completed:
    - Dark theme foundation with centralized tokens and ttk styling; Windows dark titlebar via DWM.
    - Gutter throttling and collapsed stripes without count badges.
    - Jump Palette shows cleaned USER Trace text.
    - Search uses an epoch to remain consistent and reveals hits inside collapsed blocks; skips inline summaries via prefix map.
    - Hover highlight: menu and toolbar toggles apply the `hoverline` tag on mouseover.
    - Inline summaries inserted/removed on collapse/expand with proper indentation and searchâ€‘skip offsets.
  - In progress / Next up:
    - Color summaries via `summary_text` and `summary_cat_<slug>`.
    - Time index: build once during parse and reuse in Go To.
    - Lazy/tagging pipeline: background classification and viewportâ€‘first tagging; cache summaries on collapse.
  - Known gaps / quick wins:
    - Gutter expand glyph uses mojibake; swap to standard '-'.
    - Go To time references indexes not built; implement index build.
    - Some controls still use `tk.*`; migrate interactive controls to ttk.
