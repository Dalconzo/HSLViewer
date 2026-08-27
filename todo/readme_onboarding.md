# Self-service README onboarding

Beads: `hsl-by3`

## Goal

A new user with repository access should be able to choose the correct install
path, launch the synthetic demonstration, diagnose setup failures, update or
remove the app, and find deeper release documentation without contacting the
maintainer.

## Acceptance evidence

- [x] Separate paths exist for the Windows setup EXE, Windows source,
  macOS/Linux source, contributors, and Windows artifact builders.
- [x] Source commands use the virtual environment interpreter directly and do
  not depend on shell activation.
- [x] Supported Python/Tk expectations, OS evidence, GitHub access, first-run
  checks, settings locations, `.trc` behavior, updates, removal, and common
  failures are documented.
- [x] The pre-release and unsigned-artifact state is explicit.
- [x] Clone commands target the canonical public default branch.
- [x] Clone the staged GitHub branch itself at `9389c3b`, create a new Python
  3.13 environment, install normally, verify the launcher, and pass all 92
  tests using the README path.
- [x] Validate Windows source commands in an isolated Python 3.13 virtual
  environment and launch the installed package from outside the repository.
- [x] Validate all relative README links.
- [x] Repeat validation from committed clean clone `53f55a5` after fixing
  Windows byte-fixture checkout normalization: install, launcher, Tk import,
  all 92 tests, and all 19 README links passed.
- [ ] Have a second person follow one installation path without assistance.
