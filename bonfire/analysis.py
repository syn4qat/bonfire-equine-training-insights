"""Calculate session metrics and derive gait and heart rate observations."""

from dataclasses import dataclass

import pandas as pd

DEFAULT_ZONE_REFERENCE_BPM = 216
STRIDE_GAITS = {
    "Stride Count Gallop": "Gallop",
    "Stride Count Canter/Light Gallop": "Canter/Light Gallop",
    "Stride Count Trot/Jog": "Trot/Jog",
    "Stride Count Walk": "Walk",
}
GAITS = (*STRIDE_GAITS.values(), "No Stride")
ZONES = ("No Zone", "Zone 1", "Zone 2", "Zone 3", "Zone 4", "Zone 5")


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


def analyze_session(
    export: pd.DataFrame,
    *,
    zone_reference_bpm: float = DEFAULT_ZONE_REFERENCE_BPM,
) -> SessionAnalysis:
    """Analyze one export without mutating the caller's data."""
    samples = export.copy()
    samples["Heart Rate Zone"] = _classify_heart_rates(
        samples["Heart Rate"], zone_reference_bpm
    )
    samples["Timestamp"] = pd.to_datetime(samples["Timestamp"])
    duration = pd.to_timedelta(samples["Activity Duration"])
    samples["Activity Duration timedelta"] = duration
    samples["Activity Duration in Seconds"] = duration.dt.total_seconds()
    # Preserve the date-based Plotly axis used by the original dashboard.
    samples["Activity Duration Axis"] = pd.Timestamp("1970-01-01") + duration
    samples["Distance (m)"] = samples["Distance (m)"].fillna(0)

    stride_samples = _analyze_strides(samples)
    zone_counts_by_gait = {
        gait: group["Heart Rate Zone"].value_counts().reindex(ZONES, fill_value=0)
        for gait, group in stride_samples.groupby("Gait", sort=False)
    }
    return SessionAnalysis(
        horse_name=samples["Horse Name"].iloc[0],
        activity_type=samples["Activity Type"].iloc[0],
        duration=str(samples["Activity Duration"].max()),
        peak_heart_rate=samples["Heart Rate"].max(),
        distance=samples["Distance (m)"].max(),
        samples=samples,
        stride_samples=stride_samples,
        zone_counts_by_gait=zone_counts_by_gait,
    )


def _classify_heart_rates(heart_rates: pd.Series, reference_bpm: float) -> pd.Series:
    fractions = (0.5, 0.6, 0.7, 0.8, 0.9)
    thresholds = [0, *(fraction * reference_bpm for fraction in fractions), float("inf")]
    zones = list(zip(ZONES, thresholds, thresholds[1:]))

    def classify(heart_rate):
        for zone, lower, upper in zones:
            if lower < heart_rate <= upper:
                return zone
        return "No Data"

    return heart_rates.apply(classify)


def _analyze_strides(samples: pd.DataFrame) -> pd.DataFrame:
    strides = samples.dropna(subset=list(STRIDE_GAITS), how="all").copy()
    delta_gaits = {}
    for column, gait in STRIDE_GAITS.items():
        strides[column] = pd.to_numeric(strides[column], errors="coerce")
        delta = "d" + column
        strides[delta] = strides[column].diff().fillna(0)
        delta_gaits[delta] = gait

    deltas = strides[list(delta_gaits)]
    strides["Gait"] = deltas.idxmax(axis=1).map(delta_gaits)
    strides.loc[deltas.sum(axis=1) == 0, "Gait"] = "No Stride"
    return strides.drop(columns=strides.filter(like="Recovery").columns)
