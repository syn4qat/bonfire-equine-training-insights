"""Compose the Dash dashboard from session results and figures."""

from dash import dcc, html
import dash_ag_grid as dag

from bonfire.analysis import SessionAnalysis
from bonfire.figures import DashboardFigures


def build_layout(session: SessionAnalysis, figures: DashboardFigures) -> html.Div:
    kpis = (
        ("Horse", session.horse_name),
        ("Session Duration", session.duration),
        ("Max Heart Rate", f"{session.peak_heart_rate:.0f} bpm"),
        ("Distance", f"{session.distance:.0f} m"),
    )
    timelines = (
        ("Stride Analysis Over Time", figures.stride),
        ("Heart Rate Over Time", figures.heart_rate),
        ("Gait + Heart Rate Analysis", figures.gait_heart_rate),
    )

    return html.Div(
        className="dashboard",
        children=[
            html.Div(
                className="header",
                children=[
                    html.Div(
                        [
                            html.H1("Training Dashboard"),
                            html.P(
                                f"{session.horse_name} - {session.activity_type} Session",
                                className="subtitle",
                            ),
                        ]
                    )
                ],
            ),
            html.Div(
                className="kpi_container",
                children=[
                    html.Div(
                        [
                            html.Div(label, className="kpi_label"),
                            html.Div(value, className="kpi_value"),
                        ],
                        className="kpi_card",
                    )
                    for label, value in kpis
                ],
            ),
            *[
                html.Div([html.H2(title), dcc.Graph(figure=figure)], className="card")
                for title, figure in timelines
            ],
            html.Div(
                [
                    html.H2("Heart Rate Zone Distribution by Gait"),
                    html.Div(
                        [
                            html.Div([dcc.Graph(figure=figure)], className="donut_card")
                            for figure in figures.gait_zones.values()
                        ],
                        className="donut_container",
                    ),
                ],
                className="card",
            ),
            html.Div(
                [
                    html.H2("Session Data"),
                    dag.AgGrid(
                        rowData=session.stride_samples.to_dict("records"),
                        columnDefs=[{"field": column} for column in session.stride_samples],
                        defaultColDef={
                            "sortable": True,
                            "filter": True,
                            "resizable": True,
                        },
                    ),
                ],
                className="card",
            ),
        ],
    )
