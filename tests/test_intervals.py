from pathlib import Path

import pandas as pd
import pytest

from bonfire.analysis import GAIT_TIME_COLUMNS, REST_TIME_COLUMN, analyze_session
from bonfire.data import load_session_csv
from bonfire.intervals import (
    HeartInterval, StrideInterval, _gait_windows, _terminal_recovery,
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


def test_click_windows_extend_both_ways_across_short_known_interruptions():
    data = [
        StrideInterval(0, 6, "Trot/Jog", 6),
        StrideInterval(6, 9, "Walk", 3),
        StrideInterval(9, 15, "Trot/Jog", 6),
        StrideInterval(15, 24, "Walk", 9),
        StrideInterval(24, 28, "Trot/Jog", 4),
        StrideInterval(28, 38, "Walk", 10),
        StrideInterval(38, 42, "Trot/Jog", 4),
    ]
    windows = {end: (start, stop, gait, assigned)
               for end, start, stop, gait, assigned in _gait_windows(data)}
    assert windows[6] == windows[15] == windows[28] == (0, 28, "Trot/Jog", 16)
    assert windows[42] == (38, 42, "Trot/Jog", 4)
    assert windows[9] == windows[24] == windows[38] == (6, 38, "Walk", 22)


@pytest.mark.parametrize("unknown", [False, True])
def test_unobserved_or_unknown_gap_splits_click_window(unknown):
    data = [StrideInterval(0, 6, "Trot/Jog", 6), StrideInterval(8, 14, "Trot/Jog", 6)]
    if unknown:
        data.insert(1, StrideInterval(6, 8, "Unknown", 2))
    assert _gait_windows(data) == [(6, 0, 6, "Trot/Jog", 6), (14, 8, 14, "Trot/Jog", 6)]


def test_recovery_uses_the_terminal_stop_and_contiguous_coverage():
    stride = [
        StrideInterval(0, 6, "Walk", 20),
        StrideInterval(6, 22, "No Stride", 0),
        StrideInterval(22, 24, "Trot/Jog", 4),
        StrideInterval(24, 64, "No Stride", 0),
    ]
    heart = [HeartInterval(t - 1, t, 160 - t, "Zone 2") for t in range(1, 65)]
    samples = [(t, 160 - t) for t in range(65)]
    assert _terminal_recovery(stride, heart, samples, 64) == {
        "gait": "Trot/Jog", "start": 24, "end": 64, "baseline": 136, "drops": [10, 30, None]
    }
    interrupted = [i for i in heart if i.start != 37]
    assert _terminal_recovery(stride, interrupted, samples, 64)["drops"] == [10, None, None]
    assert _terminal_recovery(stride[:3], heart, samples, 24) is None
    assert _terminal_recovery(stride, heart, samples, 65) is None
    assert _terminal_recovery(stride[:3] + [StrideInterval(24, 33, "No Stride", 0)], heart, samples, 33) is None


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
    assert summary["gaits"]["Walk"] == {
        "seconds": 4, "covered": 2, "mean": 150, "min": 150, "max": 150, "p10": 150, "p90": 150,
    }
    assert summary["gaits"]["Trot/Jog"]["mean"] == 195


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


def test_gait_percentiles_weight_time_and_keep_raw_extrema():
    data = {
        "heart": [(0, 1, 190, "Zone 4"), (1, 8, 105, "No Zone"),
                  (8, 9, 130, "Zone 2"), (9, 10, 101, "No Zone")],
        "heart_samples": [(1, 190), (8, 105), (9, 130), (10, 101)],
        "distance_samples": [],
        "stride": [(0, 10, "Walk", 12), (10, 14, "Trot/Jog", 8)],
    }
    summary = summarize_intervals(data, 0, 14)
    assert summary["gaits"]["Walk"] == {
        "seconds": 10, "covered": 10, "mean": 115.6, "min": 101, "max": 190,
        "p10": 101, "p90": 130,
    }
    assert summary["gaits"]["Trot/Jog"]["seconds"] == 4
    assert summary["gaits"]["Trot/Jog"]["p90"] is None


def test_interval_distance_requires_exact_cumulative_boundaries():
    export = load_session_csv(FIXTURE)
    export["Distance (m)"] = [0, 3, 10, 25, 30]
    data = build_interval_data(analyze_session(export), "sample")
    assert summarize_intervals(data, 4, 12)["distance"] == 20
    assert summarize_intervals(data, 3, 12)["distance"] is None
    export["Distance (m)"] = [0, 3, 10, 6, 12]
    data = build_interval_data(analyze_session(export), "sample")
    assert summarize_intervals(data, 4, 12)["distance"] is None
