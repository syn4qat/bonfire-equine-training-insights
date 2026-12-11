"""Build the Plotly views for a processed session."""

from dataclasses import dataclass

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from bonfire.analysis import GAITS, UNKNOWN_GAIT, SessionAnalysis, format_duration
from bonfire.intervals import gap_limit

ZONE_COLORS = {
    "No Zone": "#586c82",
    "Zone 1": "#2363b5",
    "Zone 2": "#087969",
    "Zone 3": "#936000",
    "Zone 4": "#ba4519",
    "Zone 5": "#ae2858",
    "No Data": "#747b83",
}
TIME_AXIS = "Activity Duration in Seconds"
ELAPSED = "Elapsed Time"


@dataclass(frozen=True)
class DashboardFigures:
    stride: go.Figure
    heart_rate: go.Figure
    gait_heart_rate: go.Figure
    gait_zones: dict[str, go.Figure]


def build_figures(session: SessionAnalysis) -> DashboardFigures:
    samples = session.samples.assign(
        **{ELAPSED: session.samples["Activity Duration timedelta"].map(format_duration)}
    )
    strides = session.stride_samples.assign(**{ELAPSED: samples.loc[session.stride_samples.index, ELAPSED]})
    strides["Heart Rate Display"] = strides["Heart Rate"].map(
        lambda value: f"{value:g} bpm" if pd.notna(value) else "Unavailable"
    )
    stride = px.scatter(strides, x=TIME_AXIS, y="Gait", custom_data=[ELAPSED])
    stride.update_traces(
        marker=dict(color="#087969", size=7, symbol="diamond"),
        hovertemplate="%{customdata[0]}<br>Inferred gait: %{y}<extra></extra>",
    )
    gait_heart_rate = px.scatter(
        strides, x=TIME_AXIS, y="Gait", color="Heart Rate Zone",
        color_discrete_map=ZONE_COLORS, category_orders={"Heart Rate Zone": list(ZONE_COLORS)},
        custom_data=[ELAPSED, "Heart Rate Display", "Heart Rate Zone"],
    )
    gait_heart_rate.update_traces(
        marker=dict(size=7),
        hovertemplate=(
            "%{customdata[0]}<br>Inferred gait: %{y}<br>"
            "%{customdata[1]} · %{customdata[2]}<extra></extra>"
        ),
    )
    gait_order = (*GAITS, UNKNOWN_GAIT)[::-1]
    observed_gaits = set(strides["Gait"])
    ticks = [gait for gait in gait_order if gait in observed_gaits]
    for figure in (stride, gait_heart_rate):
        figure.update_yaxes(
            categoryorder="array", categoryarray=gait_order, title="Inferred gait",
            tickvals=ticks, ticktext=[gait.replace("/Light", "/<br>Light") for gait in ticks],
        )
        _style_timeline(figure, samples[TIME_AXIS].iloc[-1])
        if strides.empty:
            figure.data = ()
            _empty(figure, "No stride snapshots in this export")

    return DashboardFigures(
        stride=stride,
        heart_rate=_heart_rate_figure(samples),
        gait_heart_rate=gait_heart_rate,
        gait_zones={
            gait: _gait_zone_figure(
                gait,
                session.zone_counts_by_gait.get(gait),
                int(session.missing_heart_rates_by_gait.get(gait, 0)),
            )
            for gait in GAITS
        },
    )


def _style_timeline(figure: go.Figure, end_seconds: float) -> None:
    figure.update_layout(
        template="plotly_white",
        margin=dict(l=12, r=18, t=34, b=76),
        font=dict(color="#263c3a", family="system-ui, sans-serif"),
        legend=dict(
            orientation="h", xref="container", x=0.02, xanchor="left",
            yref="container", y=0, yanchor="bottom", title_text="",
        ),
    )
    padding = max(end_seconds * 0.02, 0.5)
    figure.update_xaxes(title="Elapsed time (s)", range=[-padding, end_seconds + padding],
                        gridcolor="#e8eeed", automargin=True)
    figure.update_yaxes(gridcolor="#e8eeed", automargin=True)


def _heart_rate_figure(samples: pd.DataFrame) -> go.Figure:
    figure = go.Figure()
    points = list(samples[[TIME_AXIS, "Heart Rate", ELAPSED, "Heart Rate Zone"]].itertuples(
        index=False, name=None
    ))
    limit = gap_limit([point[0] for point in points])
    segments = {zone: [] for zone in ZONE_COLORS if zone != "No Data"}
    isolated = {zone: [] for zone in segments}
    for index, point in enumerate(points):
        if pd.isna(point[1]):
            continue
        previous = points[index - 1] if index else None
        following = points[index + 1] if index + 1 < len(points) else None
        zone = point[3]
        if previous is not None and pd.notna(previous[1]) and point[0] - previous[0] <= limit:
            path = segments[zone]
            if not path or path[-1] != previous:
                path.extend([None, previous] if path else [previous])
            path.append(point)
        elif (following is None or pd.isna(following[1]) or following[0] - point[0] > limit):
            isolated[zone].append(point)

    hover = "%{customdata[0]}<br>%{y:g} bpm · %{customdata[1]}<extra></extra>"
    for zone, path in segments.items():
        for mode, series in (("lines", path), ("markers", isolated[zone])):
            if not series:
                continue
            x, y, elapsed, measured_zones = zip(*(point or (None,) * 4 for point in series))
            figure.add_trace(go.Scatter(
                x=x, y=y, customdata=list(zip(elapsed, measured_zones)),
                mode=mode, name=zone, legendgroup=zone, showlegend=mode == "lines" or not path,
                line=dict(color=ZONE_COLORS[zone], width=2.5),
                marker=dict(color=ZONE_COLORS[zone], size=7),
                connectgaps=False, hovertemplate=hover,
            ))
    _style_timeline(figure, samples[TIME_AXIS].iloc[-1])
    figure.update_yaxes(title="Heart rate (bpm)")
    if not figure.data:
        _empty(figure, "No valid heart rate readings")
    return figure


def _gait_zone_figure(gait: str, counts: pd.Series | None, missing: int) -> go.Figure:
    observations = counts[counts.gt(0)] if counts is not None else pd.Series(dtype=int)
    figure = go.Figure()
    if observations.empty:
        _empty(figure, "No valid heart rate readings" if missing else "No stride observations")
        figure.update_xaxes(visible=False)
        figure.update_yaxes(visible=False)
    else:
        figure.add_trace(go.Pie(
            labels=observations.index, values=observations.values, hole=0.66, sort=False,
            textinfo="percent", marker=dict(colors=[ZONE_COLORS[zone] for zone in observations.index]),
            hovertemplate="%{label}<br>%{value} observations · %{percent}<extra></extra>",
            showlegend=False,
        ))
    figure.update_layout(
        template="plotly_white",
        margin=dict(l=8, r=8, t=42, b=28),
        title=dict(text=gait, x=0.5, xanchor="center", font_size=15),
        font=dict(color="#263c3a", family="system-ui, sans-serif"),
    )
    figure.add_annotation(
        text=f"{observations.sum()} valid · {missing} missing or invalid",
        x=0.5, y=0, xref="paper", yref="paper", yanchor="top", showarrow=False,
        font=dict(size=11),
    )
    return figure


def _empty(figure: go.Figure, message: str) -> None:
    figure.add_annotation(
        text=message, x=0.5, y=0.5, xref="paper", yref="paper", showarrow=False,
        font=dict(color="#435b59", size=13),
    )


def build_stride_frequency(stride_intervals, end: float, key: str) -> go.Figure:
    """Plot rates as horizontal segments over the windows they describe."""
    time, rates = [], []
    for left, right, _, count in stride_intervals:
        rate = 60 * count / (right - left)
        time.extend((left, right, None))
        rates.extend((rate, rate, None))
    figure = go.Figure()
    if time:
        figure.add_trace(go.Scatter(
            x=time, y=rates, mode="lines", line=dict(color="#087969", width=2),
            connectgaps=False, hovertemplate="%{y:.1f} strides/min<extra></extra>",
        ))
    else:
        _empty(figure, "No usable stride intervals in this export")
    _style_timeline(figure, end)
    figure.update_layout(uirevision=key)
    figure.update_yaxes(title="Strides per minute", rangemode="tozero")
    return figure
