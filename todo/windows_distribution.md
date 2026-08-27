# Windows desktop distribution

## Goal

Provide a low-friction Windows x64 installation that needs no Python runtime on
the target machine and participates correctly in the Windows `.trc` Default
Apps flow.

## Beads

- Issue: `hsl-0qe.13`

## Acceptance

- [x] Build a standalone, windowed HSLViewer application with version metadata.
- [x] Produce a versioned per-user setup EXE and portable ZIP in one build.
- [x] Register a versioned `.trc` ProgID, Open With entry, and Default Apps
  capabilities without overwriting the protected Windows `UserChoice` value.
- [x] Quote the installed executable and `%1` trace path in the shell command.
- [x] Remove only HSLViewer-owned keys and values during uninstall.
- [x] Generate SHA-256 checksums for both distribution artifacts.
- [x] Add packaging regression tests and a CI install/uninstall smoke path.
- [x] Locally build both 0.1.0 artifacts, launch the installed executable with
  `--help`, open a copied synthetic trace whose path contains spaces, and verify
  registration plus uninstall cleanup without changing Windows `UserChoice`.
- [ ] Manually install the generated setup on a clean Windows computer, confirm
  the Default Apps handoff, and open the synthetic trace by double-clicking it.
- [ ] Code-sign public setup and executable artifacts.

## Notes

The installer can make HSLViewer an available `.trc` handler and take the user
directly to its Default Apps page. Windows 10/11 requires the user to confirm an
existing default; bypassing that choice is neither reliable nor appropriate.
