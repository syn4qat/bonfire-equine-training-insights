"""Calculate session metrics and derive gait and heart rate observations."""

import math
from dataclasses import dataclass

import pandas as pd

from bonfire.data import STRIDE_GAITS, prepare_session

DEFAULT_ZONE_REFERENCE_BPM = 216
GAITS = (*STRIDE_GAITS.values(), "No Stride")
UNKNOWN_GAIT = "Unknown"
ZONES = ("No Zone", "Zone 1", "Zone 2", "Zone 3", "Zone 4", "Zone 5")
ZONE_FRACTIONS = (0.5, 0.6, 0.7, 0.8, 0.9)


@dataclass(frozen=True)
class SessionAnalysis:
    horse_name: str
    activity_type: str
    duration: str
    peak_heart_rate: float
    distance: float
    samples: pd.DataFrame
    stride_samples: pd.DataFrame
    zone_counts_by_gait: dict[str, pd.Series]
    missing_heart_rates_by_gait: pd.Series


def zone_thresholds(reference_bpm: float) -> tuple[float, ...]:
    if not isinstance(reference_bpm, (int, float)) or isinstance(reference_bpm, bool):
        raise ValueError("Enter a positive heart rate reference in bpm.")
    try:
        valid = math.isfinite(reference_bpm) and reference_bpm > 0
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError("Enter a positive, finite heart rate reference in bpm.")
    return tuple(fraction * reference_bpm for fraction in ZONE_FRACTIONS)


def analyze_session(
    export: pd.DataFrame,
    *,
    zone_reference_bpm: float = DEFAULT_ZONE_REFERENCE_BPM,
) -> SessionAnalysis:
    """Analyze one export without mutating the caller's data."""
    thresholds = zone_thresholds(zone_reference_bpm)
    samples = prepare_session(export)
    heart_rates = _finite_measurements(samples["Heart Rate"])
    samples["Heart Rate"] = heart_rates.where(heart_rates.gt(0))
    samples["Heart Rate Zone"] = _classify_heart_rates(samples["Heart Rate"], thresholds)
    samples["Distance (m)"] = _finite_measurements(samples["Distance (m)"])
    samples["Distance (m)"] = samples["Distance (m)"].where(samples["Distance (m)"].ge(0))

    stride_samples = _analyze_strides(samples)
    known_gaits = stride_samples[stride_samples["Gait"].isin(GAITS)]
    zone_counts_by_gait = {
        gait: group["Heart Rate Zone"].value_counts().reindex(ZONES, fill_value=0)
        for gait, group in known_gaits.groupby("Gait", sort=False)
    }
    missing_heart_rates = known_gaits["Heart Rate"].isna().groupby(known_gaits["Gait"]).sum()
    return SessionAnalysis(
        horse_name=samples["Horse Name"].dropna().iloc[0],
        activity_type=samples["Activity Type"].dropna().iloc[0],
        duration=format_duration(samples["Activity Duration timedelta"].max()),
        peak_heart_rate=samples["Heart Rate"].max(),
        distance=samples["Distance (m)"].max(),
        samples=samples,
        stride_samples=stride_samples,
        zone_counts_by_gait=zone_counts_by_gait,
        missing_heart_rates_by_gait=missing_heart_rates,
    )


def format_duration(duration: pd.Timedelta) -> str:
    parts = duration.components
    hours = parts.days * 24 + parts.hours
    fraction = f"{parts.milliseconds:03d}{parts.microseconds:03d}{parts.nanoseconds:03d}".rstrip("0")
    clock = f"{hours:02d}:{parts.minutes:02d}:{parts.seconds:02d}"
    return f"{clock}.{fraction}" if fraction else clock


def _finite_measurements(values: pd.Series) -> pd.Series:
    return pd.to_numeric(values, errors="coerce").astype(float).replace(
        [float("inf"), -float("inf")], float("nan")
    )


def _classify_heart_rates(heart_rates: pd.Series, thresholds: tuple[float, ...]) -> pd.Series:
    zones = pd.Series("No Data", index=heart_rates.index)
    boundaries = (0, *thresholds, float("inf"))
    for zone, lower, upper in zip(ZONES, boundaries, boundaries[1:]):
        zones.loc[heart_rates.gt(lower) & heart_rates.le(upper)] = zone
    return zones


def _analyze_strides(samples: pd.DataFrame) -> pd.DataFrame:
    strides = samples.dropna(subset=list(STRIDE_GAITS), how="all").copy()
    delta_gaits = {}
    for column, gait in STRIDE_GAITS.items():
        values = _finite_measurements(strides[column])
        strides[column] = values.where(values.ge(0) & values.mod(1).eq(0))
        delta = "d" + column
        strides[delta] = strides[column].diff()
        delta_gaits[delta] = gait

    deltas = strides[list(delta_gaits)]
    valid = deltas.notna().all(axis=1) & deltas.ge(0).all(axis=1)
    largest = deltas.max(axis=1)
    unique_winner = deltas.eq(largest, axis=0).sum(axis=1).eq(1)
    inferred = deltas.loc[valid & largest.gt(0) & unique_winner]
    strides["Gait"] = UNKNOWN_GAIT
    strides.loc[valid & largest.eq(0), "Gait"] = "No Stride"
    strides.loc[inferred.index, "Gait"] = inferred.idxmax(axis=1).map(delta_gaits)
    return strides.drop(columns=strides.filter(like="Recovery").columns)
