# HSLViewer

[![CI](https://github.com/Dalconzo/HSLViewer/actions/workflows/ci.yml/badge.svg)](https://github.com/Dalconzo/HSLViewer/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB)
![Status: pre-release](https://img.shields.io/badge/status-pre--release-orange)

**A local desktop explorer for turning dense Hamilton trace logs into navigable
blocks, timing evidence, and pipetting summaries.**

![Illustrative HSLViewer interface](docs/hslviewer-demo.svg)

HSLViewer helps automation engineers inspect STAR and STARlet `.trc`, `.log`,
and `.txt` files without uploading operational data. It classifies events,
collapses noisy regions, highlights errors and liquid-handling actions, and
derives selection-level pipetting and timing summaries.

## Why it is useful

- **Faster failure navigation:** critical, user trace, pipetting, gripper,
  heater/shaker, and system events are color-coded and grouped into blocks.
- **Evidence-preserving summaries:** collapsed blocks keep the underlying log
  intact while surfacing labware, well, volume, barcode, and timing context.
- **Pipetting inspection:** selected aspirate/dispense events become aligned
  channel tables with source/destination and sequence checks.
- **Local operation:** logs stay on the operator's machine; the project has no
  telemetry, hosted service, or upload path.

## Quick start

Python 3.10 or newer with Tk support is required.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'

pytest -q
python -m hslviewer fixtures/synthetic_run.trc
```

On Windows, activate with `.venv\Scripts\activate` and run the same module
command. The bundled trace is synthetic and exists only to demonstrate the UI.

## Inspectable evidence

| Claim | Evidence |
| --- | --- |
| Event classification and block formation are deterministic | [`tests/test_blocks.py`](tests/test_blocks.py) |
| Pipetting summaries preserve channel, labware, well, and volume structure | [`tests/test_pipetting.py`](tests/test_pipetting.py) |
| The public fixture contains no employer or customer log data | [`fixtures/synthetic_run.trc`](fixtures/synthetic_run.trc) |
| The release candidate passes its parser suite and privacy scan | [Verification record](docs/verification.md) |

## Main interactions

- Open or reload a log without preprocessing it.
- Focus, hide, collapse, or expand event categories.
- Search by text or regular expression and jump to lines, times, or blocks.
- Select a time range to compare total duration with critical intervals removed.
- Open the pipetting panel for channel-aligned aspirate and dispense details.
- Save per-log viewing preferences in a small adjacent `.state.json` file.

## Architecture

The UI is deliberately separated from parser logic:

- [`hslviewer/rules.py`](hslviewer/rules.py) defines event categories.
- [`hslviewer/blocks.py`](hslviewer/blocks.py) groups and summarizes event blocks.
- [`hslviewer/pipetting.py`](hslviewer/pipetting.py) parses channel-level liquid
  handling evidence.
- [`hslviewer/app.py`](hslviewer/app.py) owns Tk rendering and interaction.
- [`hslviewer/state.py`](hslviewer/state.py) persists local display preferences.

## Privacy and safety

Real laboratory traces can contain barcodes, method names, instrument addresses,
operator annotations, or other sensitive operational data. Do not commit them.
Use synthetic or explicitly approved fixtures for issues, tests, screenshots, and
demos. See [SECURITY.md](SECURITY.md) for private reporting guidance.

## Status and limitations

- Pre-release; parser and summary behavior has automated coverage, while the full
  Tk interaction surface still needs repeatable cross-platform UI automation.
- Classification is rule-based and may require local extensions for custom trace
  formats.
- Timing metrics depend on parseable timestamps and should support investigation,
  not replace validated production records.
- Packaged executables are not currently published; run from source.
