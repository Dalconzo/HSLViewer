from hslviewer.blocks import block_ranges, classify_line, classify_lines, summarize_block


def test_classifies_critical_before_other_patterns() -> None:
    assert classify_line("2026-01-01 10:00:00 ERROR Aspirate stopped") == "Critical"


def test_classifies_supported_event_families() -> None:
    assert classify_line("USER : Trace synthetic checkpoint") == "USER Trace"
    assert classify_line("Aspirate - complete; channel 1: Source, A1, 25 uL") == "Pipetting"
    assert classify_line("CO-RE Grip : Get Plate; - complete;") == "CO-RE Gripper"
    assert classify_line("HSLHamHeaterShakerLib StartShaker") == "Heater/Shaker (HSL)"


def test_builds_one_based_contiguous_block_ranges() -> None:
    lines = [
        "SYSTEM : Method start",
        "SYSTEM : Initialize",
        "USER : Trace checkpoint",
        "WARNING synthetic warning",
    ]
    categories = classify_lines(lines)

    assert block_ranges(categories) == [
        (1, 2, "System/Other"),
        (3, 3, "USER Trace"),
        (4, 4, "Critical"),
    ]


def test_summarizes_synthetic_gripper_evidence() -> None:
    summary = summarize_block(
        ["CO-RE Grip : Get Plate; Barcode: SYNTHETIC-001 - complete;"],
        "CO-RE Gripper",
    )

    assert "Get Plate" in summary
    assert "SYNTHETIC-001" in summary


def test_critical_summary_is_explicit() -> None:
    assert summarize_block(["WARNING synthetic"], "Critical") == "Critical event(s)"
