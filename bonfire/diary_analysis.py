"""Aggregate recorded sessions and identify comparable gait bouts."""

from bisect import bisect_left, bisect_right
from collections import Counter
from datetime import datetime, timedelta
from math import isfinite

import pandas as pd

from bonfire.analysis import GAITS, ZONES, SessionAnalysis, zone_thresholds
from bonfire.intervals import weighted_percentile

MOVING_GAITS = GAITS[:-1]
SETTLING_SECONDS = 10
MIN_BOUT_SECONDS = 30
MIN_HR_COVERAGE = 0.90
UNKNOWN_ZONE = "Unknown"


def activity_metrics(session: SessionAnalysis, data: dict, summary: dict) -> dict:
    heart_seconds: Counter = Counter()
    for start, end, bpm, _ in data["heart"]:
        heart_seconds[bpm] += end - start

    covered = sum(heart_seconds.values())
    distance = session.samples["Distance (m)"].dropna()
    garmin_distance = pd.to_numeric(summary.get("Distance (m)"), errors="coerce")
    verified_distance = None
    if (len(distance) >= 2 and distance.is_monotonic_increasing and pd.notna(garmin_distance)
            and abs(float(distance.iloc[-1]) - garmin_distance) <= 1):
        verified_distance = float(distance.iloc[-1])
    return {
        "elapsed": data["end"],
        "covered": covered,
        "heart_seconds": list(heart_seconds.items()),
        "mean_hr": sum(bpm * duration for bpm, duration in heart_seconds.items()) / covered if covered else None,
        "peak_hr": float(session.peak_heart_rate) if pd.notna(session.peak_heart_rate) else None,
        "distance": verified_distance,
        "recovery": data["recovery"],
        "bouts": comparable_bouts(data),
    }


def calendar_week(started: str) -> str:
    day = datetime.fromisoformat(started).date()
    return (day - timedelta(days=day.weekday())).isoformat()


def weekly_totals(sessions: list[dict], reference: float) -> list[dict]:
    cutoffs = zone_thresholds(reference)
    weeks = {}
    for session in sessions:
        week = calendar_week(session["started"])
        row = weeks.setdefault(week, {
            "week": week, "sessions": 0, "elapsed": 0.0, "covered": 0.0,
            "distance": 0.0, "distance_count": 0, "dates": set(),
            "zones": dict.fromkeys((*ZONES, UNKNOWN_ZONE), 0.0),
        })
        row["sessions"] += 1
        row["dates"].add(datetime.fromisoformat(session["started"]).date())
        row["elapsed"] += session["elapsed"]
        row["covered"] += session["covered"]
        if session["distance"] is not None:
            row["distance"] += session["distance"]
            row["distance_count"] += 1
        for bpm, duration in session["heart_seconds"]:
            row["zones"][ZONES[bisect_left(cutoffs, bpm)]] += duration
        row["zones"][UNKNOWN_ZONE] += max(0, session["elapsed"] - session["covered"])
    for row in weeks.values():
        row["recorded_days"] = len(row.pop("dates"))
    return [weeks[week] for week in sorted(weeks)]


def comparable_bouts(data: dict) -> list[dict]:
    """Find continuous moving-gait bouts with HR coverage after settling."""
    runs = []
    for left, right, gait, _ in data["stride"]:
        if gait not in MOVING_GAITS:
            continue
        if runs and runs[-1][0] == gait and runs[-1][2] == left:
            runs[-1] = (gait, runs[-1][1], right)
        else:
            runs.append((gait, left, right))

    heart = data["heart"]
    heart_ends = [item[1] for item in heart]
    stride = data["stride"]
    stride_starts = [item[0] for item in stride]
    bouts = []
    for gait, start, end in runs:
        if end - start < MIN_BOUT_SECONDS:
            continue
        settled = start + SETTLING_SECONDS
        hr_index = bisect_right(heart_ends, settled)
        heart_seconds: Counter = Counter()
        for index in range(hr_index, len(heart)):
            left, right, bpm, _ = heart[index]
            if left >= end:
                break
            heart_seconds[bpm] += min(right, end) - max(left, settled)
        covered = sum(heart_seconds.values())
        if covered < MIN_HR_COVERAGE * (end - settled):
            continue

        stride_start = bisect_left(stride_starts, settled)
        stride_end = bisect_left(stride_starts, end)
        counts, cadence_seconds = 0, 0.0
        for index in range(stride_start, stride_end):
            left, right, _, count = stride[index]
            counts += count
            cadence_seconds += right - left
        if not cadence_seconds:
            continue
        bouts.append({
            "gait": gait, "start": start, "end": end,
            "coverage": covered / (end - settled),
            "cadence": 60 * counts / cadence_seconds,
            "p10": weighted_percentile(heart_seconds, covered * 0.10),
            "median": weighted_percentile(heart_seconds, covered * 0.50),
            "p90": weighted_percentile(heart_seconds, covered * 0.90),
        })
    return bouts


def recovery_groups(sessions: list[dict]) -> dict[tuple[str, str, int], list[dict]]:
    """Group final stops by activity, preceding gait and 10-BPM stop range."""
    groups = {}
    for session in sessions:
        recovery = session["recovery"]
        if not recovery or recovery["gait"] not in MOVING_GAITS:
            continue
        baseline = recovery["baseline"]
        if baseline is None or not isfinite(baseline) or not any(
            drop is not None for drop in recovery["drops"]
        ):
            continue
        key = (session["activity_type"], recovery["gait"], int(baseline // 10) * 10)
        groups.setdefault(key, []).append(session)
    return groups


MIN_MONTH_BOUTS = 8
MIN_MONTH_SESSIONS = 3


def monthly_gaits(sessions: list[dict], month: str, activity_type: str) -> list[dict]:
    """Summarize one horse's eligible bout medians by local month and gait."""
    groups = {gait: [] for gait in reversed(MOVING_GAITS)}
    for session in sessions:
        if session["started"][:7] != month or session["activity_type"] != activity_type:
            continue
        for bout in session["bouts"]:
            groups[bout["gait"]].append({
                "id": session["id"], "started": session["started"], "bout": bout,
            })

    results = []
    for gait, points in groups.items():
        if not points:
            continue
        values = [point["bout"]["median"] for point in points]
        count = len({point["id"] for point in points})
        q1, median, q3 = pd.Series(values).quantile([.25, .5, .75])
        spread = q3 - q1
        if len(points) < MIN_MONTH_BOUTS or count < MIN_MONTH_SESSIONS:
            reason = "Too few bouts or sessions"
        elif spread == 0:
            reason = "Middle 50% has no spread"
        else:
            reason = None
        low, high = q1 - 1.5 * spread, q3 + 1.5 * spread
        inside = []
        for point, value in zip(points, values):
            if reason is None and (value < low or value > high):
                point["flag"] = "High" if value > high else "Low"
            else:
                point["flag"] = None
                inside.append(value)
        results.append({
            "gait": gait, "points": points, "sessions": count, "reason": reason,
            "q1": q1, "median": median, "q3": q3,
            "lower": min(inside), "upper": max(inside),
        })
    return results
