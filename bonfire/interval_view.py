"""Dash controls and summaries for the current analytical time window."""

from dash import dcc, html

from bonfire.analysis import GAITS
from bonfire.figures import ZONE_COLORS
from bonfire.intervals import RECOVERY_CHECKPOINTS, summarize_intervals


def interval_section(data: dict):
    end = data["end"]
    return html.Section(
        [
            html.H2("Training interval"),
            html.P(
                "Select a gait point, enter elapsed seconds, or use the visible chart range.",
                className="section_note",
            ),
            dcc.Store(id="interval-data", data=data),
            html.Div(
                [
                    html.Div([
                        html.Label(label, htmlFor=control),
                        dcc.Input(
                            id=control, type="number", min=0, max=end, step="any",
                            className="reference_input", value=value, disabled=end <= 0,
                        ),
                    ])
                    for label, control, value in (
                        ("From (s)", "interval-start", 0), ("To (s)", "interval-end", end)
                    )
                ] + [
                    html.Button(label, id=control, n_clicks=0, disabled=end <= 0)
                    for label, control in (
                        ("Analyze interval", "interval-apply"),
                        ("Use chart view", "interval-use-view"),
                        ("Full session", "interval-reset"),
                    )
                ],
                className="interval_controls",
            ),
            html.P(id="interval-feedback", role="status", className="section_note"),
            html.Div(build_summary(data, 0, end), id="interval-summary", **{"aria-live": "polite"}),
        ],
        className="card interval_section",
    )


def build_summary(data: dict, start: float, end: float):
    metrics = summarize_intervals(data, start, end)
    duration, covered = metrics["duration"], metrics["covered"]
    unknown = max(0, duration - covered)
    return [
        html.H3(f"Analysis window · {start:g}–{end:g} s"),
        html.Div(
            [
                _metric("Heart rate coverage", f"{covered:,.1f} of {duration:,.1f} s"),
                _metric("Mean heart rate", _value(metrics["mean"], "bpm")),
                _metric("Observed peak", _value(metrics["peak"], "bpm")),
                _metric("Mean stride frequency", _value(metrics["stride_rate"], "strides/min")),
                _metric("Counted strides", _value(metrics["stride_count"])),
                _metric("Distance between readings", _value(metrics["distance"], "m")),
                _metric("Complete stride intervals", f'{metrics["stride_seconds"]:,.1f} of {duration:,.1f} s'),
            ],
            className="interval_metrics",
        ),
        html.Div(
            [
                html.Div([
                    html.H3("Estimated time in heart rate zones"),
                    analysis_table(
                        ("Zone", "Time (s)", "Share of covered time"),
                        [
                            (html.Span(zone, style={"borderColor": ZONE_COLORS[zone]},
                                       className="interval_zone"), f"{seconds:,.1f}",
                             f"{seconds / covered:.1%}" if covered else "—")
                            for zone, seconds in metrics["zones"].items()
                        ] + [("Unknown", f"{unknown:,.1f}", "—")],
                    ),
                ]),
                html.Div([
                    html.H3("Heart rate by assigned gait"),
                    html.P(
                        "P10–P90 shows the 10th and 90th percentiles weighted by covered time. "
                        "Heart rate can lag changes in gait.",
                        className="section_note",
                    ),
                    analysis_table(("Gait", "Assigned (s)", "HR covered (s)", "Mean (bpm)",
                            "Lowest (bpm)", "Highest (bpm)", "P10–P90 (bpm)"), [
                        (gait, f'{stats["seconds"]:,.1f}', f'{stats["covered"]:,.1f}',
                         _value(stats["mean"]), _value(stats["min"]), _value(stats["max"]),
                         f'{_value(stats["p10"])}–{_value(stats["p90"])}' if stats["p10"] is not None else "—")
                        for gait in GAITS if (stats := metrics["gaits"].get(gait)) is not None
                    ], "No assigned gait intervals in this window."),
                ]),
            ],
            className="interval_tables",
        ),
    ]


def recovery_section(event: dict | None):
    title = html.H2("Heart rate after the final stop")
    if event is None:
        return html.Section([
            title,
            html.P("No final stop after movement with at least 10 continuous seconds of recorded no-stride time.",
                   className="section_note"),
        ], className="card")
    return html.Section([
        title,
        html.P(
            f'{event["gait"]} → No Stride at {event["start"]:g} s · '
            f'{event["end"] - event["start"]:g} s of recorded no-stride time. '
            "A positive drop indicates a lower heart rate. A dash indicates missing coverage.",
            className="section_note",
        ),
        html.Div([
            _metric("Heart rate at stop", _value(event["baseline"], "bpm")),
            *[
                _metric(f"Drop at {seconds} s", _value(drop, "bpm"))
                for seconds, drop in zip(RECOVERY_CHECKPOINTS, event["drops"])
            ],
        ], className="interval_metrics recovery_metrics"),
    ], className="card")



def _metric(label, value):
    return html.Div([html.Div(label, className="kpi_label"), html.Strong(value)], className="kpi_card")


def _value(value, unit=""):
    return f"{value:,.1f}".removesuffix(".0") + (f" {unit}" if unit else "") if value is not None else "—"


def analysis_table(headers, rows, empty="No observations in this window."):
    if not rows:
        return html.P(empty, className="section_note")
    return html.Div(
        html.Table([
            html.Thead(html.Tr([html.Th(header, scope="col") for header in headers])),
            html.Tbody([html.Tr([html.Td(cell) for cell in row]) for row in rows]),
        ]),
        className="interval_table",
    )
