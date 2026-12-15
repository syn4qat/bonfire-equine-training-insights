"""Time-based statistics over a single normalized session."""

from bisect import bisect_right
from dataclasses import dataclass
from math import isfinite
from statistics import median

import pandas as pd

from bonfire.analysis import GAITS, UNKNOWN_GAIT, ZONES, SessionAnalysis

ELAPSED_SECONDS = "Activity Duration in Seconds"
BOUT_SECONDS = 10
GAP_MULTIPLIER = 3
RECOVERY_CHECKPOINTS = (10, 30, 60)
# Movement uses the same label as the stride view. Zero counts indicate No Stride.
NO_STRIDE = "No Stride"


@dataclass(frozen=True)
class HeartInterval:
    start: float
    end: float
    bpm: float
    zone: str


@dataclass(frozen=True)
class StrideInterval:
    start: float
    end: float
    gait: str
    count: int


@dataclass
class GaitBout:
    gait: str
    start: float
    end: float
    observed: float


def build_interval_data(session: SessionAnalysis, key: str) -> dict:
    samples = session.samples
    strides = session.stride_samples
    hr_samples = [
        (time, float(bpm) if pd.notna(bpm) else None)
        for time, bpm in samples[[ELAPSED_SECONDS, "Heart Rate"]].itertuples(index=False, name=None)
    ]
    heart = _heart_intervals(samples)
    stride = stride_intervals(strides)
    stride_times = strides[ELAPSED_SECONDS].tolist()
    end = float(samples[ELAPSED_SECONDS].iloc[-1])
    recovery = None
    if stride_times and end - stride_times[-1] <= gap_limit(stride_times):
        recovery = _terminal_recovery(stride, heart, hr_samples, stride_times[-1])
    return {
        "key": key,
        "end": end,
        "heart": [(i.start, i.end, i.bpm, i.zone) for i in heart],
        "heart_samples": hr_samples,
        "distance_samples": list(samples.loc[samples["Distance (m)"].notna(), [
            ELAPSED_SECONDS, "Distance (m)"
        ]].itertuples(index=False, name=None)),
        "stride": [(i.start, i.end, i.gait, i.count) for i in stride],
        "bout_windows": _gait_windows(stride),
        "minimum_bout_seconds": BOUT_SECONDS,
        "recovery": recovery,
    }


def gap_limit(times: list[float]) -> float:
    return GAP_MULTIPLIER * median(b - a for a, b in zip(times, times[1:])) if len(times) > 1 else 0


def _heart_intervals(samples: pd.DataFrame) -> list[HeartInterval]:
    rows = list(samples[[ELAPSED_SECONDS, "Heart Rate", "Heart Rate Zone"]].itertuples(
        index=False, name=None
    ))
    limit = gap_limit([row[0] for row in rows])
    return [
        HeartInterval(start, end, bpm, zone)
        for (start, previous, _), (end, bpm, zone) in zip(rows, rows[1:])
        if end - start <= limit and pd.notna(previous) and pd.notna(bpm)
    ]


def stride_intervals(samples: pd.DataFrame) -> list[StrideInterval]:
    rows = list(samples[[ELAPSED_SECONDS, "Gait", "Stride Increase"]].itertuples(
        index=False, name=None
    ))
    limit = gap_limit([row[0] for row in rows])
    return [
        StrideInterval(start, end, gait, int(count))
        for (start, _, _), (end, gait, count) in zip(rows, rows[1:])
        if end - start <= limit and pd.notna(count)
    ]


def _gait_windows(intervals: list[StrideInterval]) -> list[tuple]:
    """Associate each assigned point with its own gait window in both directions."""
    current: dict[str, GaitBout] = {}
    points = []
    previous_end = None
    for interval in intervals:
        gait, start, end = interval.gait, interval.start, interval.end
        if start != previous_end or gait == UNKNOWN_GAIT:
            current.clear()
        previous_end = end
        if gait == UNKNOWN_GAIT:
            continue

        bout = current.get(gait)
        if bout is None or start - bout.end >= BOUT_SECONDS:
            bout = current[gait] = GaitBout(gait, start, start, 0)
        bout.end = end
        bout.observed += end - start
        points.append((end, bout))

    return [(point, bout.start, bout.end, bout.gait, bout.observed) for point, bout in points]


def _terminal_recovery(stride, heart, hr_samples, last_snapshot: float) -> dict | None:
    """Describe the final uninterrupted zero-stride period after movement."""
    start = last_snapshot
    for interval in reversed(stride):
        if interval.end != start:
            return None
        if interval.gait != NO_STRIDE:
            previous = interval
            break
        start = interval.start
    else:
        return None

    if previous.count == 0 or last_snapshot - start < BOUT_SECONDS:
        return None

    # Checkpoints need uninterrupted heart-rate coverage from the stop.
    covered_until = start
    for interval in heart:
        if interval.end <= start:
            continue
        if interval.start != covered_until:
            break
        covered_until = interval.end

    sample_times = [time for time, _ in hr_samples]
    spacing = gap_limit(sample_times) / GAP_MULTIPLIER

    def observed_bpm(time):
        index = bisect_right(sample_times, time) - 1
        if index < 0 or time - sample_times[index] > spacing:
            return None
        return hr_samples[index][1]

    baseline = observed_bpm(start)
    drops = []
    for seconds in RECOVERY_CHECKPOINTS:
        target = start + seconds
        bpm = observed_bpm(target) if target <= min(last_snapshot, covered_until) else None
        drops.append(baseline - bpm if baseline is not None and bpm is not None else None)
    return {
        "gait": previous.gait, "start": start, "end": last_snapshot,
        "baseline": baseline, "drops": drops,
    }


def selected_bounds(data: dict, selection: dict | None) -> tuple[float, float]:
    end = data["end"]
    if selection and selection.get("key") == data["key"] and selection.get("range") is not None:
        start, stop = selection["range"]
        if isfinite(start) and isfinite(stop) and 0 <= start < stop <= end:
            return start, stop
    return 0, end


def summarize_intervals(data: dict, start: float, end: float) -> dict:
    zone_seconds = dict.fromkeys(ZONES, 0.0)
    weighted_bpm = 0.0
    clipped_heart = []
    for left, right, bpm, zone in data["heart"]:
        left, right = max(left, start), min(right, end)
        if right > left:
            zone_seconds[zone] += right - left
            weighted_bpm += bpm * (right - left)
            clipped_heart.append((left, right, bpm))

    covered = sum(zone_seconds.values())
    observed = [bpm for time, bpm in data["heart_samples"] if start <= time <= end and bpm is not None]
    stride_seconds = 0.0
    stride_count = 0
    gait_seconds = {}
    gait_heart = {}
    gait_extrema = {}
    hr_index = 0
    sample_index = 0
    for left, right, gait, count in data["stride"]:
        if start <= left and right <= end:
            stride_seconds += right - left
            stride_count += count
        stride_start = left
        left, right = max(left, start), min(right, end)
        if right <= left or gait not in GAITS:
            continue
        gait_seconds[gait] = gait_seconds.get(gait, 0.0) + right - left
        heart_by_bpm = gait_heart.setdefault(gait, {})
        while hr_index < len(clipped_heart) and clipped_heart[hr_index][1] <= left:
            hr_index += 1
        index = hr_index
        while index < len(clipped_heart) and clipped_heart[index][0] < right:
            hr_start, hr_end, bpm = clipped_heart[index]
            seconds = min(right, hr_end) - max(left, hr_start)
            heart_by_bpm[bpm] = heart_by_bpm.get(bpm, 0.0) + seconds
            index += 1
        while sample_index < len(data["heart_samples"]):
            time, bpm = data["heart_samples"][sample_index]
            if time > right:
                break
            if time >= left and time > stride_start and bpm is not None:
                low, high = gait_extrema.get(gait, (bpm, bpm))
                gait_extrema[gait] = min(low, bpm), max(high, bpm)
            sample_index += 1

    return {
        "duration": end - start,
        "zones": zone_seconds,
        "covered": covered,
        "mean": weighted_bpm / covered if covered else None,
        "peak": max(observed, default=None),
        "distance": _distance_in_window(data["distance_samples"], start, end),
        "stride_count": stride_count if stride_seconds else None,
        "stride_seconds": stride_seconds,
        "stride_rate": 60 * stride_count / stride_seconds if stride_seconds else None,
        "gaits": {
            gait: _gait_statistics(seconds, gait_heart[gait], gait_extrema.get(gait, (None, None)))
            for gait, seconds in gait_seconds.items()
        },
    }


def _gait_statistics(seconds: float, heart_by_bpm: dict, extrema: tuple) -> dict:
    covered = sum(heart_by_bpm.values())
    low, high = extrema
    return {
        "seconds": seconds,
        "covered": covered,
        "mean": sum(bpm * duration for bpm, duration in heart_by_bpm.items()) / covered if covered else None,
        "min": low,
        "max": high,
        "p10": _weighted_percentile(heart_by_bpm, covered * 0.10),
        "p90": _weighted_percentile(heart_by_bpm, covered * 0.90),
    }


def _weighted_percentile(heart_by_bpm: dict, threshold: float) -> float | None:
    cumulative = 0.0
    for bpm, seconds in sorted(heart_by_bpm.items()):
        cumulative += seconds
        if cumulative >= threshold:
            return bpm
    return None


def _distance_in_window(samples, start: float, end: float) -> float | None:
    readings = [(time, value) for time, value in samples if start <= time <= end]
    if (start >= end or len(readings) < 2 or readings[0][0] != start or readings[-1][0] != end
            or any(right[1] < left[1] for left, right in zip(readings, readings[1:]))):
        return None
    return readings[-1][1] - readings[0][1]
