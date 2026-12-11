"""Time-based statistics over a single normalized session."""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from math import isclose, isfinite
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
    stride = _stride_intervals(strides)
    bouts = _gait_bouts(stride)
    return {
        "key": key,
        "end": float(samples[ELAPSED_SECONDS].iloc[-1]),
        "heart": [(i.start, i.end, i.bpm, i.zone) for i in heart],
        "heart_samples": hr_samples,
        "distance_samples": list(samples.loc[samples["Distance (m)"].notna(), [
            ELAPSED_SECONDS, "Distance (m)"
        ]].itertuples(index=False, name=None)),
        "stride": [(i.start, i.end, i.gait, i.count) for i in stride],
        "bouts": [(b.gait, b.start, b.end, b.observed) for b in bouts],
        "recovery": _recovery_events(bouts, stride, heart, hr_samples),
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


def _stride_intervals(samples: pd.DataFrame) -> list[StrideInterval]:
    rows = list(samples[[ELAPSED_SECONDS, "Gait", "Stride Increase"]].itertuples(
        index=False, name=None
    ))
    limit = gap_limit([row[0] for row in rows])
    return [
        StrideInterval(start, end, gait, int(count))
        for (start, _, _), (end, gait, count) in zip(rows, rows[1:])
        if end - start <= limit and pd.notna(count)
    ]


def _gait_bouts(intervals: list[StrideInterval]) -> list[GaitBout]:
    """Confirm 10 seconds of gait and bridge interruptions shorter than 10 seconds."""
    bouts = []
    candidates: dict[str, GaitBout] = {}
    active = None
    previous_end = None
    for interval in intervals:
        gait, start, end = interval.gait, interval.start, interval.end
        if start != previous_end or gait == UNKNOWN_GAIT:
            if active is not None:
                bouts.append(active)
            active = None
            candidates.clear()
        previous_end = end
        if gait == UNKNOWN_GAIT:
            continue

        candidates = {
            label: bout for label, bout in candidates.items()
            if start - bout.end < BOUT_SECONDS
        }
        if active is not None:
            if gait == active.gait:
                active.end = end
                active.observed += end - start
                candidates.clear()
                continue
            if end - active.end >= BOUT_SECONDS:
                bouts.append(active)
                active = None

        candidate = candidates.setdefault(gait, GaitBout(gait, start, start, 0))
        candidate.end = end
        candidate.observed += end - start
        if active is None and candidate.observed >= BOUT_SECONDS:
            active = candidate
            candidates.clear()

    if active is not None:
        bouts.append(active)
    return bouts


def _recovery_events(bouts, stride, heart, hr_samples) -> list[dict]:
    # A recovery follows the last observed movement of a confirmed gait bout.
    # Require continuous zero stride counts, even when a bout bridges short interruptions.
    rest_ends = {}
    for interval in reversed(stride):
        if interval.gait == NO_STRIDE:
            rest_ends[interval.start] = rest_ends.get(interval.end, interval.end)

    # Each valid interval start maps to the end of uninterrupted heart-rate coverage.
    spans = {}
    for interval in reversed(heart):
        spans[interval.start] = spans.get(interval.end, interval.end)
    sample_times = [sample[0] for sample in hr_samples]
    limit = gap_limit(sample_times) / GAP_MULTIPLIER

    def observed_bpm(time):
        index = bisect_right(sample_times, time) - 1
        if index < 0 or time - sample_times[index] > limit:
            return None
        return hr_samples[index][1]

    events = []
    for bout in bouts:
        rest_end = rest_ends.get(bout.end)
        if bout.gait == NO_STRIDE or rest_end is None or rest_end - bout.end < BOUT_SECONDS:
            continue
        baseline = observed_bpm(bout.end)
        covered_until = spans.get(bout.end, bout.end)
        readings = []
        for seconds in RECOVERY_CHECKPOINTS:
            target = bout.end + seconds
            bpm = observed_bpm(target) if target <= min(rest_end, covered_until) else None
            readings.append(baseline - bpm if baseline is not None and bpm is not None else None)
        events.append({"gait": bout.gait, "start": bout.end, "end": rest_end, "drops": readings})
    return events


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
    gait_totals = {}
    hr_index = 0
    sample_index = 0
    gait_peaks = {}
    for left, right, gait, count in data["stride"]:
        if start <= left and right <= end:
            stride_seconds += right - left
            stride_count += count
        stride_start = left
        left, right = max(left, start), min(right, end)
        if right <= left or gait not in GAITS:
            continue
        while hr_index < len(clipped_heart) and clipped_heart[hr_index][1] <= left:
            hr_index += 1
        index = hr_index
        while index < len(clipped_heart) and clipped_heart[index][0] < right:
            hr_start, hr_end, bpm = clipped_heart[index]
            seconds = min(right, hr_end) - max(left, hr_start)
            duration, weighted = gait_totals.get(gait, (0.0, 0.0))
            gait_totals[gait] = (duration + seconds, weighted + bpm * seconds)
            index += 1
        while sample_index < len(data["heart_samples"]):
            time, bpm = data["heart_samples"][sample_index]
            if time > right:
                break
            if time >= left and time > stride_start and bpm is not None:
                gait_peaks[gait] = max(bpm, gait_peaks.get(gait, bpm))
            sample_index += 1

    bouts = [bout for bout in data["bouts"] if bout[1] < end and start < bout[2]]
    transitions = _transitions(bouts, clipped_heart, start, end)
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
            gait: (seconds, weighted / seconds, gait_peaks.get(gait))
            for gait, (seconds, weighted) in gait_totals.items()
        },
        "bouts": bouts,
        "transitions": transitions,
        "recovery": [
            {
                **event, "end": min(end, event["end"]),
                "drops": [
                    drop if event["start"] + seconds <= end else None
                    for seconds, drop in zip(RECOVERY_CHECKPOINTS, event["drops"])
                ],
            }
            for event in data["recovery"] if start <= event["start"] < end
        ],
    }


def _transitions(bouts, heart, start: float, end: float) -> list:
    starts = [interval[0] for interval in heart]
    ends = [interval[1] for interval in heart]

    def nearby_mean(left, right):
        overlaps = [
            (min(right, hr_end) - max(left, hr_start), bpm)
            for hr_start, hr_end, bpm in heart[bisect_right(ends, left):bisect_left(starts, right)]
        ]
        covered = sum(seconds for seconds, _ in overlaps)
        if not isclose(covered, BOUT_SECONDS, rel_tol=0, abs_tol=1e-8):
            return None
        return sum(seconds * bpm for seconds, bpm in overlaps) / covered

    transitions = []
    for before, after in zip(bouts, bouts[1:]):
        first, second, time = before[0], after[0], after[1]
        if (first != second and NO_STRIDE not in (first, second)
                and start < time < end and isclose(before[2], time, rel_tol=0, abs_tol=1e-8)):
            transitions.append((
                first, second, time,
                nearby_mean(time - BOUT_SECONDS, time),
                nearby_mean(time, time + BOUT_SECONDS),
            ))
    return transitions


def _distance_in_window(samples, start: float, end: float) -> float | None:
    readings = [(time, value) for time, value in samples if start <= time <= end]
    if (start >= end or len(readings) < 2 or readings[0][0] != start or readings[-1][0] != end
            or any(right[1] < left[1] for left, right in zip(readings, readings[1:]))):
        return None
    return readings[-1][1] - readings[0][1]
