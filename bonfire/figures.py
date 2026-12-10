"""Build the Plotly views for a processed session."""

from dataclasses import dataclass

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from bonfire.analysis import GAITS, SessionAnalysis

ZONE_COLORS = {
    "No Zone": "lightgray",
    "Zone 1": "lightblue",
    "Zone 2": "lightgreen",
    "Zone 3": "yellow",
    "Zone 4": "orange",
    "Zone 5": "red",
}
TIME_AXIS = "Activity Duration Axis"


@dataclass(frozen=True)
class DashboardFigures:
    stride: go.Figure
    heart_rate: go.Figure
    gait_heart_rate: go.Figure
    gait_zones: dict[str, go.Figure]


def build_figures(session: SessionAnalysis) -> DashboardFigures:
    stride = px.scatter(session.stride_samples, x=TIME_AXIS, y="Gait", color="Gait")
    gait_heart_rate = px.scatter(
        session.stride_samples,
        x=TIME_AXIS,
        y="Gait",
        color="Heart Rate Zone",
        color_discrete_map=ZONE_COLORS,
        custom_data=["Heart Rate", "Heart Rate Zone"],
    )
    for figure in (stride, gait_heart_rate):
        figure.update_yaxes(categoryorder="array", categoryarray=GAITS[::-1], title="Gait")
        figure.update_xaxes(tickformat="%M:%S", title="Activity Duration")

    gait_heart_rate.update_traces(
        hovertemplate=(
            "Time: %{x|%M:%S}<br>"
            "Gait: %{y}<br>"
            "Heart Rate Zone: %{customdata[1]}<br>"
            "Heart Rate: %{customdata[0]} bpm"
            "<extra></extra>"
        )
    )
    return DashboardFigures(
        stride=stride,
        heart_rate=_heart_rate_figure(session.samples),
        gait_heart_rate=gait_heart_rate,
        gait_zones={
            gait: _gait_zone_figure(gait, session.zone_counts_by_gait.get(gait))
            for gait in GAITS
        },
    )


def _heart_rate_figure(samples: pd.DataFrame) -> go.Figure:
    figure = go.Figure()
    zones = samples["Heart Rate Zone"]
    next_zones = zones.shift(-1)
    for zone, color in ZONE_COLORS.items():
        visible = zones.eq(zone) | next_zones.eq(zone)
        figure.add_trace(
            go.Scatter(
                x=samples[TIME_AXIS],
                y=samples["Heart Rate"].where(visible),
                mode="lines",
                name=zone,
                connectgaps=False,
                line=dict(color=color),
            )
        )
    figure.update_xaxes(tickformat="%M:%S", title="Activity Duration")
    figure.update_yaxes(title="Heart Rate (bpm)")
    return figure


def _gait_zone_figure(gait: str, counts: pd.Series | None) -> go.Figure:
    if counts is None:
        labels, values, colors = ["No Data"], [1], ["lightgray"]
    else:
        labels = counts.index
        values = counts.values
        colors = [ZONE_COLORS[zone] for zone in labels]
    figure = go.Figure(
        go.Pie(labels=labels, values=values, hole=0.5, marker=dict(colors=colors))
    )
    figure.update_layout(title=f"Heart Rate Zone Distribution for {gait}")
    return figure
