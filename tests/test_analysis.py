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


def test_duration_uses_elapsed_values_and_sorts_unordered_observations():
    export = load_session_csv(FIXTURE)
    export.loc[4, "Activity Duration"] = "27:05:12.125"
    result = analyze_session(export.iloc[::-1])

    assert result.duration == "27:05:12.125"
    assert result.samples["Activity Duration in Seconds"].tolist() == [0, 1, 4, 8, 97512.125]
    assert result.samples["Timestamp"].is_monotonic_increasing


def test_invalid_measurements_and_zero_distance():
    export = load_session_csv(FIXTURE)
    export["Heart Rate"] = ["bad", 0, float("inf"), -7, None]
    export["Distance (m)"] = [-1, "bad", float("inf"), None, None]

    result = analyze_session(export)
    assert result.samples["Heart Rate Zone"].eq("No Data").all()
    assert pd.isna(result.peak_heart_rate)
    assert pd.isna(result.distance)
    assert result.missing_heart_rates_by_gait["Walk"] == 2

    export.loc[2, "Distance (m)"] = 0
    assert analyze_session(export).distance == 0


def test_incomplete_counters_resets_ties_and_true_zero_deltas():
    export = load_session_csv(FIXTURE).iloc[[0] * 9].reset_index(drop=True)
    export["Timestamp"] = pd.date_range("2025-01-01", periods=len(export), freq="s").astype(str)
    export["Activity Duration"] = [f"00:00:0{i}" for i in range(len(export))]
    export["Stride Count Walk"] = [0, 3, 5, 0, None, 2, 2, 3, None]
    export["Stride Count Trot/Jog"] = [0, 0, 2, 11, 11, 11, 11, 15, None]
    export.loc[8, ["Stride Count Gallop", "Stride Count Canter/Light Gallop"]] = None

    result = analyze_session(export)
    assert result.stride_samples["Gait"].tolist() == [
        "Unknown", "Walk", "Unknown", "Unknown", "Unknown", "Unknown", "No Stride", "Trot/Jog"
    ]
    assert pd.isna(result.stride_samples.loc[0, "dStride Count Walk"])
    assert result.stride_samples.loc[3, "dStride Count Walk"] == -5
    assert "Unknown" not in result.zone_counts_by_gait


def test_fractional_or_negative_stride_counters_are_unusable():
    export = load_session_csv(FIXTURE)
    export["Stride Count Walk"] = [0, None, 2.5, -1, 6]
    result = analyze_session(export)
    assert result.stride_samples["Gait"].eq("Unknown").all()
