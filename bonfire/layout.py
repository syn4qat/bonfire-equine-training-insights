"""Compose the Dash controls and session views."""

import dash_ag_grid as dag
import pandas as pd
from dash import dcc, html

from bonfire.analysis import SessionAnalysis, ZONES, zone_thresholds
from bonfire.diary_view import diary_panel
from bonfire.figures import DashboardFigures, ZONE_COLORS
from bonfire.interval_view import analysis_table, interval_section, recovery_section
from bonfire.intervals import build_interval_data


def build_layout(reference_bpm: float, initial_view=None) -> html.Main:
    return html.Main(
        [
            html.Header(
                html.Div(
                    [
                        html.Span("B", className="brand_mark", **{"aria-hidden": "true"}),
                        html.Div(
                            [
                                html.H1("Bonfire"),
                                html.P("Equine training insights", className="brand_subtitle"),
                            ],
                        ),
                    ],
                    className="brand",
                ),
                className="header",
            ),
            html.Div(
                [
                    dcc.Tabs(
                        id="workspace-view", value="analysis", className="workspace_tabs",
                        children=[
                            dcc.Tab(label=label, value=value, className="workspace_tab",
                                    selected_className="workspace_tab_selected")
                            for label, value in (
                                ("Analysis", "analysis"), ("Session data", "data"),
                                ("Training diary", "diary"), ("Settings", "settings"),
                            )
                        ],
                    ),
                    html.Section(
                        [
                            html.H2("Training session"),
                            dcc.Upload(
                                id="session-upload",
                                children=html.Div(
                                    [html.Strong("Choose a CSV file"),
                                     html.Span("or drop a Garmin Blaze export here")],
                                    className="upload_prompt",
                                ),
                                className="upload_area",
                                className_active="upload_active",
                                multiple=True,
                            ),
                            html.P("One session · UTF-8 CSV · up to 10 MiB",
                                   className="control_hint"),
                        ],
                        className="card upload_card",
                    ),
                    html.Section(
                        [
                            html.H2("Heart rate settings"),
                            html.Label("Maximum heart rate reference (bpm)", htmlFor="zone-reference"),
                            dcc.Input(
                                id="zone-reference", type="number", min=0, step="any",
                                value=reference_bpm, debounce=True, className="reference_input",
                            ),
                            html.P(
                                "Sets zone boundaries. The session peak is shown separately. "
                                "Zones are exploratory.",
                                className="control_hint",
                            ),
                            html.Div(zone_key(reference_bpm), id="zone-boundaries"),
                        ],
                        className="card settings_card settings_panel",
                    ),
                    diary_panel(),
                    dcc.Store(id="diary-import-version"),
                    dcc.Store(id="diary-reference-version"),
                    dcc.Store(id="diary-open-request"),
                    dcc.Store(id="analysis-session-key"),
                    dcc.Store(id="interval-window"),
                    dcc.Store(id="timeline-viewport"),
                    html.Div(id="session-feedback", role="status", **{"aria-live": "polite"}),
                    dcc.Loading(
                        html.Div(
                            initial_view if initial_view is not None else empty_session(),
                            id="session-view", className="session_view",
                        ),
                        custom_spinner=html.Div("Analyzing session…", className="loading_status",
                                                role="status"),
                        overlay_style={"visibility": "hidden"},
                    ),
                ],
                id="workspace",
                className="dashboard view-analysis",
            ),
        ]
    )



def zone_key(reference_bpm: float):
    def bpm(value):
        return f"{value:.8g}"

    cutoffs = zone_thresholds(reference_bpm)
    ranges = [f"≤ {bpm(cutoffs[0])}"]
    ranges += [
        f"> {bpm(lower)} to {bpm(upper)}"
        for lower, upper in zip(cutoffs, cutoffs[1:])
    ]
    ranges.append(f"> {bpm(cutoffs[-1])}")
    return html.Ul(
        [
            html.Li(
                [
                    html.Span(className="swatch", style={"backgroundColor": ZONE_COLORS[zone]}),
                    html.Strong(zone),
                    html.Span(f"{interval} bpm"),
                ],
            )
            for zone, interval in zip(ZONES, ranges)
        ],
        className="zone_key",
        **{"aria-label": "Heart rate zone boundaries in bpm"},
    )


def empty_session():
    return html.Section(
        [
            html.H2("Your session overview"),
            html.P("Select a CSV in Analysis to see session metrics, heart rate and gait timelines, "
                   "and the stride observation table."),
        ],
        className="card empty_session",
    )


def build_session_view(
    session: SessionAnalysis, figures: DashboardFigures, key: str = "preloaded-session",
    *, garmin_summary: dict | None = None,
) -> html.Div:
    kpis = (
        ("Session duration", session.duration),
        ("Recorded peak heart rate", _measurement(session.peak_heart_rate, "bpm")),
        ("Maximum recorded distance", _measurement(session.distance, "m")),
        ("Recorded observations", f"{len(session.samples):,}"),
    )
    for figure in (figures.heart_rate, figures.gait_heart_rate):
        figure.update_layout(uirevision=key)
    interval_data = build_interval_data(session, key)
    return html.Div(
        [
            html.Div(
                [
                    html.H2(session.horse_name),
                    html.P(session.activity_type, className="subtitle"),
                ],
                className="session_heading",
            ),
            html.Div(
                [
                    html.Div(
                        [html.Div(label, className="kpi_label"),
                         html.Div(value, className="kpi_value")],
                        className="kpi_card",
                    )
                    for label, value in kpis
                ],
                className="kpi_container",
            ),
            html.Div(
                [
                    html.Section(
                        [
                            html.H2("Heart rate over time"),
                            html.P("Segments use the ending observation’s zone. Missing readings and long gaps break the line.",
                                   className="section_note"),
                            _graph(figures.heart_rate, "primary_timeline", id="heart-timeline"),
                        ],
                        className="card",
                    ),
                    html.Section(
                        [
                            html.H2("Gait and heart rate"),
                            html.P("Click a gait point to select its bout. Hover to see heart rate and stride frequency.",
                                   className="section_note"),
                            html.P(id="gait-selection-status", role="status", className="section_note"),
                            html.A("Jump to interval summary", href="#interval-summary"),
                            _graph(figures.gait_heart_rate, "primary_timeline", id="gait-heart-timeline"),
                        ],
                        className="card",
                    ),
                    interval_section(interval_data),
                    recovery_section(interval_data["recovery"]),
                ],
                className="session_panels analysis_panel",
            ),
            html.Div(
                [
                    *([html.Details([
                        html.Summary("Garmin activity summary"),
                        analysis_table(("Field", "Exported value"), [
                            (field, value) for field, value in garmin_summary.items() if value
                        ]),
                    ], className="card garmin_summary")] if garmin_summary else []),
                    html.Section(
                        [
                            html.H2("Heart rate zone distribution by gait"),
                            html.P(
                                "Shares count snapshots with an assigned gait and valid heart rate. "
                                "They are based on observations.",
                                className="section_note",
                            ),
                            html.Div(
                                [_graph(figure, "distribution_graph") for figure in figures.gait_zones.values()],
                                className="donut_container",
                            ),
                        ],
                        className="card",
                    ),
                    html.Section(
                        [html.H2("Stride observations"), _stride_grid(session.stride_samples)],
                        className="card",
                    ),
                ],
                className="session_panels data_panel",
            ),
        ],
        className="session_results",
    )


def _measurement(value: float, unit: str) -> str:
    return f"{value:,.6g} {unit}" if pd.notna(value) else "Unavailable"


def _graph(figure, class_name, **props):
    return html.Div(
        dcc.Graph(figure=figure, responsive=True, config={"displaylogo": False}, **props),
        className=class_name,
    )


def _stride_grid(snapshots: pd.DataFrame):
    if snapshots.empty:
        return html.P("No stride snapshots in this export.", className="section_note")
    names = {
        "Activity Duration": "Elapsed time",
        "Gait": "Inferred gait",
        "Heart Rate": "Heart rate (bpm)",
        "Heart Rate Zone": "Heart rate zone",
        "Timestamp": "Timestamp",
    }
    remaining = snapshots.columns.difference(
        [*names, "Activity Duration timedelta", "Activity Duration in Seconds"], sort=False
    )
    rows = snapshots[[*names, *remaining]].copy()
    rows["Timestamp"] = rows["Timestamp"].astype(str)
    rows = rows.astype(object).where(rows.notna(), None)
    return dag.AgGrid(
        rowData=rows.to_dict("records"),
        columnDefs=[{"field": column, "headerName": names.get(column, column)}
                    for column in rows],
        defaultColDef={"sortable": True, "filter": True, "resizable": True, "minWidth": 145},
        dashGridOptions={
            "pagination": True,
            "paginationPageSize": 25,
            "paginationPageSizeSelector": [10, 25, 50],
            "suppressFieldDotNotation": True,
        },
        className="ag-theme-alpine",
    )
