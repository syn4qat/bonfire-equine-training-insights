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
                "Enter elapsed seconds or zoom a timeline and use its visible range. "
                "The full-session cards and snapshot charts stay available.",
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
                    _table(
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
                        "Mixed snapshots use the longest recorded moving gait time. "
                        "A tie goes to the faster gait. Unresolved intervals are excluded.",
                        className="section_note",
                    ),
                    _table(("Gait", "Covered (s)", "Mean (bpm)", "Peak (bpm)"), [
                        (gait, f"{seconds:,.1f}", _value(mean), _value(peak))
                        for gait in GAITS if gait in metrics["gaits"]
                        for seconds, mean, peak in [metrics["gaits"][gait]]
                    ], "No assigned gait intervals with heart-rate coverage."),
                ]),
            ],
            className="interval_tables",
        ),
        html.Details([
            html.Summary("Confirmed gait bouts and transitions"),
            html.P(
                "A bout needs 10 seconds of the same gait. Short interruptions can occur inside a bout. "
                "Its observed time excludes those interruptions. Bout times describe the whole bout. "
                "Transition times are estimated at snapshot boundaries. Means use 10 fully covered seconds on either side.",
                className="section_note",
            ),
            _table(("Gait", "Start (s)", "End (s)", "Assigned (s)"), [
                (gait, f"{left:g}", f"{right:g}", f"{observed:g}")
                for gait, left, right, observed in metrics["bouts"]
            ], "No confirmed bouts in this window."),
            _table(("From", "To", "Estimated change (s)", "Before (bpm)", "After (bpm)"), [
                (previous, current, f"{time:g}", _value(before), _value(after))
                for previous, current, time, before, after in metrics["transitions"]
            ], "No adjacent confirmed movement-to-movement transitions in this window."),
        ], className="interval_details"),
        html.Details([
            html.Summary("Heart rate after movement stops"),
            html.P(
                "Observed BPM drop following a confirmed gait and at least 10 consecutive seconds "
                "without counted strides. A positive value indicates a lower heart rate. "
                "Missing checkpoints appear as a dash.",
                className="section_note",
            ),
            _table(
                ("Previous gait", "Stop (s)", "Observed stop (s)",
                 *(f"Drop at {seconds} s (bpm)" for seconds in RECOVERY_CHECKPOINTS)),
                [
                    (event["gait"], f'{event["start"]:g}', f'{event["end"] - event["start"]:g}',
                     *(_value(drop) for drop in event["drops"]))
                    for event in metrics["recovery"]
                ],
                "No confirmed movement-to-stop events in this window.",
            ),
        ], className="interval_details"),
    ]


def _metric(label, value):
    return html.Div([html.Div(label, className="kpi_label"), html.Strong(value)], className="kpi_card")


def _value(value, unit=""):
    return f"{value:,.1f}".removesuffix(".0") + (f" {unit}" if unit else "") if value is not None else "—"


def _table(headers, rows, empty="No observations in this window."):
    if not rows:
        return html.P(empty, className="section_note")
    return html.Div(
        html.Table([
            html.Thead(html.Tr([html.Th(header, scope="col") for header in headers])),
            html.Tbody([html.Tr([html.Td(cell) for cell in row]) for row in rows]),
        ]),
        className="interval_table",
    )
