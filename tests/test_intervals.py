from pathlib import Path

import pandas as pd
import pytest

from bonfire.analysis import GAIT_TIME_COLUMNS, REST_TIME_COLUMN, analyze_session
from bonfire.data import load_session_csv
from bonfire.intervals import (
    GaitBout, HeartInterval, StrideInterval, _gait_bouts, _recovery_events,
    build_interval_data, selected_bounds, summarize_intervals,
)

FIXTURE = Path(__file__).parent / "fixtures" / "session.csv"


def test_mixed_gait_prefers_recorded_time_then_faster_gait():
    export = load_session_csv(FIXTURE).iloc[[0] * 5].reset_index(drop=True)
    export["Timestamp"] = pd.date_range("2025-01-01", periods=5, freq="4s").astype(str)
    export["Activity Duration"] = ["0:00:00", "0:00:04", "0:00:08", "0:00:12", "0:00:16"]
    export["Stride Count Walk"] = [0, 9, 18, 19, 20]
    export["Stride Count Trot/Jog"] = [0, 1, 2, 11, 12]
    for column in (*GAIT_TIME_COLUMNS.values(), REST_TIME_COLUMN):
        export[column] = "0:00:00"
    export[GAIT_TIME_COLUMNS["Walk"]] = ["0:00:00", "0:00:01", "0:00:03", "0:00:06", "0:00:05"]
    export[GAIT_TIME_COLUMNS["Trot/Jog"]] = ["0:00:00", "0:00:03", "0:00:05", "0:00:06", "0:00:11"]

    session = analyze_session(export)
    assert session.stride_samples["Gait"].tolist() == ["Unknown", "Trot/Jog", "Trot/Jog", "Walk", "Unknown"]
    assert session.stride_samples["Stride Increase"].iloc[1:].tolist() == [10, 10, 10, 2]
    assert analyze_session(export.drop(columns=REST_TIME_COLUMN)).stride_samples["Gait"].tolist() == (
        session.stride_samples["Gait"].tolist()
    )


def test_confirmed_bout_tolerates_brief_interruptions_and_ends_at_persistent_change():
    data = [
        StrideInterval(0, 6, "Trot/Jog", 6),
        StrideInterval(6, 9, "Walk", 3),
        StrideInterval(9, 15, "Trot/Jog", 6),
        StrideInterval(15, 24, "Walk", 9),
        StrideInterval(24, 28, "Trot/Jog", 4),
        StrideInterval(28, 38, "Walk", 10),
    ]
    assert _gait_bouts(data) == [
        GaitBout("Trot/Jog", 0, 28, 16),
        GaitBout("Walk", 28, 38, 10),
    ]


@pytest.mark.parametrize("unknown", [False, True])
def test_unobserved_or_unknown_gap_cannot_confirm_gait(unknown):
    data = [StrideInterval(0, 6, "Trot/Jog", 6), StrideInterval(8, 14, "Trot/Jog", 6)]
    if unknown:
        data.insert(1, StrideInterval(6, 8, "Unknown", 2))
    assert _gait_bouts(data) == []


def test_recovery_requires_contiguous_no_stride_and_contiguous_heart_rate():
    bouts = [GaitBout("Trot/Jog", 0, 12, 12)]
    moving = StrideInterval(0, 12, "Trot/Jog", 40)
    no_stride = StrideInterval(12, 44, "No Stride", 0)
    heart = [HeartInterval(t - 1, t, 160 - t, "Zone 2") for t in range(1, 45)]
    samples = [(t, 160 - t) for t in range(45)]
    events = _recovery_events(bouts, [moving, no_stride], heart, samples)
    assert events == [{"gait": "Trot/Jog", "start": 12, "end": 44, "drops": [10, 30, None]}]

    broken_heart = [i for i in heart if i.start != 25]
    assert _recovery_events(bouts, [moving, no_stride], broken_heart, samples)[0]["drops"] == [10, None, None]
    assert not _recovery_events(bouts, [moving, StrideInterval(12, 21, "No Stride", 0)], heart, samples)
    assert not _recovery_events(bouts, [moving, StrideInterval(13, 44, "No Stride", 0)], heart, samples)


def test_weighted_summary_clips_intervals_and_counts_only_complete_stride_pairs():
    export = load_session_csv(FIXTURE)
    data = build_interval_data(analyze_session(export), "sample")
    summary = summarize_intervals(data, 2, 10)
    assert summary["duration"] == 8
    assert summary["covered"] == 6
    assert summary["zones"]["Zone 2"] == 2
    assert summary["zones"]["Zone 5"] == 4
    assert summary["mean"] == (2 * 150 + 4 * 195) / 6
    assert summary["peak"] == 195
    assert summary["stride_count"] == 4
    assert summary["stride_seconds"] == 4
    assert summary["stride_rate"] == 60
    assert summary["gaits"] == {"Walk": (2, 150, 150), "Trot/Jog": (4, 195, 195)}


def test_missing_signal_and_large_sample_gap_remain_unknown():
    export = load_session_csv(FIXTURE)
    export["Activity Duration"] = ["0:00:00", "0:00:01", "0:00:02", "0:00:33", "0:00:34"]
    data = build_interval_data(analyze_session(export), "sample")
    summary = summarize_intervals(data, 0, 34)
    assert summary["covered"] == 2
    assert summary["stride_seconds"] == 3
    assert summary["duration"] - sum(summary["zones"].values()) == 32


def test_selection_rejects_stale_session_and_degenerate_range():
    session = {"key": "new", "end": 12}
    assert selected_bounds(session, {"key": "old", "range": [2, 6]}) == (0, 12)
    assert selected_bounds(session, {"key": "new", "range": [2, 2]}) == (0, 12)
    assert selected_bounds(session, {"key": "new", "range": [2, 6]}) == (2, 6)


def test_transition_means_and_recovery_only_use_covered_selection():
    data = {
        "heart": [(t, t + 1, 100 if t < 10 else 130, "No Zone") for t in range(20)],
        "heart_samples": [],
        "distance_samples": [],
        "stride": [],
        "bouts": [("Walk", 0, 10, 10), ("Trot/Jog", 10, 20, 10)],
        "recovery": [{"gait": "Trot/Jog", "start": 20, "end": 85, "drops": [5, 15, 20]}],
    }
    assert summarize_intervals(data, 0, 20)["transitions"] == [("Walk", "Trot/Jog", 10, 100, 130)]
    assert summarize_intervals(data, 2, 40)["transitions"] == [("Walk", "Trot/Jog", 10, None, 130)]
    assert summarize_intervals(data, 2, 40)["recovery"][0]["drops"] == [5, None, None]


def test_interval_distance_requires_exact_cumulative_boundaries():
    export = load_session_csv(FIXTURE)
    export["Distance (m)"] = [0, 3, 10, 25, 30]
    data = build_interval_data(analyze_session(export), "sample")
    assert summarize_intervals(data, 4, 12)["distance"] == 20
    assert summarize_intervals(data, 3, 12)["distance"] is None
    export["Distance (m)"] = [0, 3, 10, 6, 12]
    data = build_interval_data(analyze_session(export), "sample")
    assert summarize_intervals(data, 4, 12)["distance"] is None
