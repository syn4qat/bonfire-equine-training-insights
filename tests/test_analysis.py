from pathlib import Path

import pandas as pd

from bonfire.analysis import analyze_session
from bonfire.data import load_session_csv

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "session.csv"


def test_configurable_zone_reference_and_boundary_inclusivity():
    export = load_session_csv(FIXTURE)
    export["Heart Rate"] = [50, 60, 70, 80, 90]
    lower_boundaries = analyze_session(export, zone_reference_bpm=100)

    assert lower_boundaries.samples["Heart Rate Zone"].tolist() == [
        "No Zone", "Zone 1", "Zone 2", "Zone 3", "Zone 4"
    ]
    export["Heart Rate"] = [51, 61, 71, 81, 91]
    above_boundaries = analyze_session(export, zone_reference_bpm=100)

    assert above_boundaries.samples["Heart Rate Zone"].tolist() == [
        "Zone 1", "Zone 2", "Zone 3", "Zone 4", "Zone 5"
    ]
    assert above_boundaries.peak_heart_rate == 91


def test_analysis_preserves_input_and_reports_sample_counts():
    export = load_session_csv(FIXTURE)
    original = export.copy(deep=True)

    result = analyze_session(export)

    pd.testing.assert_frame_equal(export, original)
    assert result.samples["Activity Duration in Seconds"].tolist() == [0, 1, 4, 8, 12]
    assert result.stride_samples["Activity Duration in Seconds"].tolist() == [0, 4, 8, 12]
    assert result.zone_counts_by_gait["Walk"].sum() == 1
    assert "Gallop" not in result.zone_counts_by_gait
