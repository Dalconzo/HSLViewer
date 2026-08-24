from hslviewer.pipetting import analyze_pipetting_selection


def test_parses_standard_channel_evidence() -> None:
    summary = analyze_pipetting_selection(
        [
            (1, "Aspirate - complete; channel 1: SourcePlate, A1, 25 uL; channel 2: SourcePlate, B1, 25 uL"),
            (2, "Dispense - complete; channel 1: DestinationPlate, A1, 25 uL; channel 2: DestinationPlate, B1, 25 uL"),
        ]
    )

    assert summary.aspirate is not None
    assert summary.dispense is not None
    assert summary.aspirate.labware == ("SourcePlate",)
    assert summary.dispense.labware == ("DestinationPlate",)
    assert summary.aspirate.first_positions == ("A1", "B1")


def test_reports_monotonic_channel_progression() -> None:
    summary = analyze_pipetting_selection(
        [
            (1, "Aspirate - complete; channel 1: SourcePlate, A1, 10 uL"),
            (2, "Aspirate - complete; channel 1: SourcePlate, A2, 10 uL"),
        ]
    )

    assert summary.aspirate is not None
    assert summary.aspirate.increments_by_channel == {1: True}
    assert summary.aspirate.all_incrementing is True


def test_ignores_incomplete_or_unparseable_lines() -> None:
    summary = analyze_pipetting_selection(
        [
            (1, "Aspirate started"),
            (2, "Dispense - complete; no channel payload"),
        ]
    )

    assert summary.aspirate is None
    assert summary.dispense is None


def test_parses_synthetic_96_head_channels() -> None:
    summary = analyze_pipetting_selection(
        [(1, "CO-RE 96 Head Aspirate - complete; CO-RE 96 Head: Plate96, 30; channel 1: A1; channel 2: A2")]
    )

    assert summary.aspirate is not None
    assert summary.aspirate.labware == ("Plate96",)
    assert summary.aspirate.first_positions == ("A1", "A2")
