"""Generate privacy-safe trace fixtures for HSLViewer tests and demos.

The examples intentionally resemble the small subset of trace syntax parsed by
HSLViewer, but all names, identifiers, timestamps, and events are invented.
Running this script repeatedly produces byte-for-byte identical files.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence


DEFAULT_OUTPUT_DIRECTORY = Path(__file__).resolve().parents[1] / "examples"
TRACE_FILENAME = "synthetic_demo.trc"
ENCODING_FILENAME = "synthetic_encoding_edge_cases.trc"


def _standard_channels(labware: str, column: int, volume_ul: float) -> str:
    """Return four deterministic standard-channel records."""
    records = [
        f"channel {channel}: {labware}, {row}{column}, {volume_ul:.1f} uL"
        for channel, row in enumerate("ABCD", start=1)
    ]
    return " > " + ", > ".join(records)


def _head_channels() -> str:
    """Return all 96 channel-to-well records in row-major order."""
    records: list[str] = []
    channel = 1
    for row in "ABCDEFGH":
        for column in range(1, 13):
            records.append(f"channel {channel}: {row}{column}")
            channel += 1
    return " > " + ", > ".join(records)


def build_trace_lines() -> tuple[str, ...]:
    """Build the canonical synthetic demo trace as Unicode lines."""
    standard_source_1 = _standard_channels("SYNTH_SOURCE_PLATE", 1, 25.0)
    standard_target_1 = _standard_channels("SYNTH_TARGET_PLATE", 1, 25.0)
    standard_source_2 = _standard_channels("SYNTH_SOURCE_PLATE", 2, 30.5)
    standard_target_2 = _standard_channels("SYNTH_TARGET_PLATE", 2, 30.5)
    head_channels = _head_channels()
    return (
        "# GENERATED SYNTHETIC TRACE - no instrument or production data",
        "2026-01-15 09:30:00> SYSTEM : Method start; Run ID: SYNTH-RUN-0001; SEARCH_TOKEN_ALPHA_7C2D",
        "2026-01-15 09:30:00.0012> SYSTEM : Initialize - complete; fractional timestamp probe",
        "2026-01-15 09:30:01> USER : Trace - complete; Synthetic workflow started; SEARCH_TOKEN_ALPHA_7C2D",
        "2026-01-15 09:30:02> SYSTEM : CO-RE Grip : Get synthetic plate - complete; Barcode: SYNTH-PLATE-001",
        "2026-01-15 09:30:03> SYSTEM : Transport - complete; synthetic carrier movement",
        "2026-01-15 09:30:04> SYSTEM : Tip Pick Up - complete; 8 Channel",
        f"2026-01-15 09:30:05.125> Microlab STAR : Aspirate - complete;{standard_source_1}",
        f"2026-01-15 09:30:06.250000> Microlab STAR : Dispense - complete;{standard_target_1}",
        f"2026-01-15 09:30:07> Microlab STAR : Aspirate - complete;{standard_source_2}",
        f"2026-01-15 09:30:08> Microlab STAR : Dispense - complete;{standard_target_2}",
        f"2026-01-15 09:30:09> SYSTEM : CO-RE 96 Head Aspirate - complete; CO-RE 96 Head: SYNTH_96_SOURCE, 10.0,{head_channels}",
        f"2026-01-15 09:30:10> SYSTEM : CO-RE 96 Head Dispense - complete; CO-RE 96 Head: SYNTH_96_TARGET, 10.0,{head_channels}",
        "2026-01-15 09:30:11> SYSTEM : HSLHamHeaterShakerLib - SetPlateLock - complete; USB node (7)",
        "2026-01-15 09:30:12> SYSTEM : HSLHamHeaterShakerLib - StartShaker - complete; USB node (7)",
        "2026-01-15 09:30:13> WARNING : Synthetic temperature threshold approached; SEARCH_TOKEN_ALPHA_7C2D",
        "2026-01-15 09:30:14.000009> ERROR : Synthetic aspiration pressure fault; code SYNTH-E-042",
        "2026-01-15 09:30:15> USER : Trace - complete; Encoding probe: café, 10 µL, Δ=2 °C, naïve, 🧪",
        "MALFORMED SYNTHETIC LINE with no timestamp or delimiter",
        "2026-99-99 88:77:66> SYSTEM : deliberately invalid timestamp",
        "2026-01-15 09:30:16> Microlab STAR : Aspirate - complete; channel X: truncated synthetic record",
        "2026-01-15 09:30:17> SYSTEM : Method end; Result: SYNTHETIC_FAILURE_FOR_DEMO_ONLY",
    )


def build_encoding_edge_case_bytes() -> bytes:
    """Build bytes containing a BOM, valid UTF-8, and invalid UTF-8 octets."""
    prefix = (
        "\ufeff# GENERATED SYNTHETIC ENCODING FIXTURE\n"
        "2026-01-15 09:31:00> USER : Trace - complete; café; 5 µL; Δ=1 °C; 🧪\n"
        "2026-01-15 09:31:01> SYSTEM : invalid UTF-8 follows: "
    ).encode("utf-8")
    return prefix + b"\x80\xff\xfe" + b"\n"


def write_fixtures(output_directory: Path) -> tuple[Path, Path]:
    """Write both fixtures and return their paths."""
    output_directory.mkdir(parents=True, exist_ok=True)
    trace_path = output_directory / TRACE_FILENAME
    trace_text = "\n".join(build_trace_lines()) + "\n"
    trace_path.write_text(trace_text, encoding="utf-8", newline="\n")
    encoding_path = output_directory / ENCODING_FILENAME
    encoding_path.write_bytes(build_encoding_edge_case_bytes())
    return trace_path, encoding_path


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-directory",
        type=Path,
        default=DEFAULT_OUTPUT_DIRECTORY,
        help="Destination directory (default: repository examples directory).",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Generate fixture files from the command line."""
    args = parse_args(argv)
    trace_path, encoding_path = write_fixtures(args.output_directory)
    print(f"Wrote {trace_path}")
    print(f"Wrote {encoding_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
