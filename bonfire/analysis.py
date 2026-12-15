"""Calculate session metrics and derive gait and heart rate observations."""

import math
from dataclasses import dataclass

import pandas as pd

from bonfire.data import STRIDE_GAITS, prepare_session

DEFAULT_ZONE_REFERENCE_BPM = 216
GAITS = (*STRIDE_GAITS.values(), "No Stride")
UNKNOWN_GAIT = "Unknown"
GAIT_TIME_COLUMNS = {
    gait: f"Time in Gait {gait}" for gait in STRIDE_GAITS.values()
}
REST_TIME_COLUMN = "Time in Gait Rest"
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
    active_counts = deltas.gt(0).sum(axis=1)
    strides["Gait"] = UNKNOWN_GAIT
    strides.loc[valid & active_counts.eq(0), "Gait"] = "No Stride"
    single = deltas.loc[valid & active_counts.eq(1)]
    strides.loc[single.index, "Gait"] = single.idxmax(axis=1).map(delta_gaits)

    timed_gaits = _gaits_by_duration(strides, valid)
    moving = timed_gaits.index[active_counts.loc[timed_gaits.index].gt(0)]
    strides.loc[moving, "Gait"] = timed_gaits.loc[moving]
    # Recorded movement conflicts with a zero-count interval. Do not treat it as rest.
    strides.loc[timed_gaits.index.difference(moving), "Gait"] = UNKNOWN_GAIT
    strides["Stride Increase"] = deltas.sum(axis=1).where(valid)
    return strides.drop(columns=strides.filter(like="Recovery").columns)


def _gaits_by_duration(strides: pd.DataFrame, valid_counts: pd.Series) -> pd.Series:
    # Fastest first. idxmax preserves this order when durations are equal.
    columns = list(GAIT_TIME_COLUMNS.values())
    if not set(columns).issubset(strides.columns):
        return pd.Series(dtype=str)
    has_rest = REST_TIME_COLUMN in strides.columns
    if has_rest:
        columns.append(REST_TIME_COLUMN)

    def parse_clock(values: pd.Series) -> pd.Series:
        clock = values.astype("string")
        valid = clock.str.fullmatch(r"[0-9]{1,6}:[0-5][0-9]:[0-5][0-9](\.[0-9]{1,9})?")
        return pd.to_timedelta(clock.where(valid), errors="coerce")

    changes = strides[columns].apply(parse_clock).diff().apply(lambda delta: delta.dt.total_seconds())
    elapsed = strides["Activity Duration timedelta"].diff().dt.total_seconds()
    complete = changes.notna().all(axis=1) & changes.ge(0).all(axis=1)
    difference = changes.sum(axis=1) - elapsed
    reconciles = difference.abs().le(1e-6) if has_rest else difference.le(1e-6)
    movement = changes[list(GAIT_TIME_COLUMNS.values())]
    usable = valid_counts & complete & reconciles & movement.max(axis=1).gt(0)
    return movement.loc[usable].idxmax(axis=1).map(
        {column: gait for gait, column in GAIT_TIME_COLUMNS.items()}
    )
