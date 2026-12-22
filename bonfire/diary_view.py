"""Dash views for the weekly diary, comparison and recovery trends."""

from collections import Counter
from datetime import datetime

from dash import dcc, html
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from bonfire.analysis import ZONES
from bonfire.diary_analysis import (
    MIN_BOUT_SECONDS, MIN_MONTH_BOUTS, MIN_MONTH_SESSIONS, MOVING_GAITS,
    SETTLING_SECONDS, UNKNOWN_ZONE,
)
from bonfire.figures import ZONE_COLORS
from bonfire.interval_view import analysis_table
from bonfire.intervals import RECOVERY_CHECKPOINTS

PLOT_COLORS = ("#087969", "#bf5a28", "#305eae", "#7d477f", "#9d313b", "#586c82", "#605724", "#00839b")


def diary_panel():
    return html.Div(
        [
            html.Section([
                html.H2("Training diary"),
                dcc.Upload(
                    id="diary-upload", multiple=False, className="upload_area",
                    className_active="upload_active",
                    children=html.Div(
                        [html.Strong("Choose a Garmin ZIP"), html.Span("or drop the export here")],
                        className="upload_prompt",
                    ),
                ),
                dcc.Loading(html.Div(id="diary-import-status", role="status")),
            ], className="card upload_card diary_upload"),
            html.Section([
                html.H2("Weekly training"),
                html.Div([
                    _field("Horse", dcc.Dropdown(id="diary-horse", clearable=False)),
                    _field("Zone reference (bpm)", dcc.Input(
                        id="diary-reference", type="number", min=1, step="any", className="reference_input",
                    )),
                    html.Button("Save reference", id="diary-save-reference", className="diary_button"),
                ], className="diary_controls diary_overview_controls"),
                html.P(id="diary-reference-status", role="status", className="section_note"),
                html.Div(id="diary-overview"),
                _graph("diary-week-chart", "diary_week_chart"),
            ], className="card"),
            html.Section([
                html.H2("Sessions"),
                html.Div([
                    _field("Week starting", dcc.Dropdown(id="diary-week", clearable=False)),
                    _field("Session to open", dcc.Dropdown(id="diary-session", clearable=False)),
                    html.Button("Open in Analysis", id="diary-open", className="diary_button", disabled=True),
                ], className="diary_controls"),
                html.Div(id="diary-session-table"),
            ], className="card"),
            html.Section([
                html.H2("Monthly heart rate by gait"),
                html.Div([
                    _field("Month", dcc.Dropdown(id="diary-month", clearable=False)),
                    _field("Activity type", dcc.Dropdown(id="diary-month-type", clearable=False)),
                ], className="diary_controls diary_compare_controls"),
                html.P(
                    "Each dot shows the median heart rate of one sustained bout. "
                    "The box covers the middle half of the month’s values. "
                    "Diamonds mark unusually high or low bouts. Click a point to open its session.",
                    className="section_note",
                ),
                html.Div(id="diary-month-summary", role="status"),
                _graph("diary-month-chart", "diary_month_chart"),
                html.Details([
                    html.Summary("How are unusual bouts identified?"),
                    html.P(
                        f"Continuous bouts need {MIN_BOUT_SECONDS} seconds and 90% heart rate coverage "
                        f"after the first {SETTLING_SECONDS} seconds. Each bout counts once. "
                        f"Flags require {MIN_MONTH_BOUTS} bouts across {MIN_MONTH_SESSIONS} sessions "
                        "and a box wider than zero. A diamond lies more than 1.5 box widths beyond "
                        "either edge. Effort, terrain and sensor errors can all affect heart rate.",
                        className="section_note",
                    ),
                ]),
            ], className="card"),
            html.Section([
                html.H2("Compare gait bouts"),
                html.P(
                    f"Choose bouts of the same gait and activity type. Profiles start at bout onset. "
                    f"The table compares bouts of at least {MIN_BOUT_SECONDS} seconds using readings "
                    f"after the first {SETTLING_SECONDS} seconds.",
                    className="section_note",
                ),
                html.Div([
                    _field("Activity type", dcc.Dropdown(id="diary-activity-type", clearable=False)),
                    _field("Gait", dcc.Dropdown(
                        id="diary-gait", options=list(MOVING_GAITS),
                        value="Trot/Jog", clearable=False,
                    )),
                ], className="diary_controls diary_compare_controls"),
                _field("Bouts", dcc.Dropdown(
                    id="diary-bouts", multi=True, placeholder="Select two to eight bouts",
                )),
                dcc.Loading(html.Div(id="diary-comparison")),
            ], className="card"),
            html.Section([
                html.H2("Final-stop recovery"),
                html.P(
                    "Compare final stops from the same activity type, preceding gait and 10-bpm "
                    "stop-heart-rate range. A positive drop indicates a lower heart rate.",
                    className="section_note",
                ),
                _field("Comparable stops", dcc.Dropdown(id="diary-recovery-group", clearable=False)),
                html.Div(id="diary-recovery"),
            ], className="card"),
        ],
        className="diary_panel session_panels",
    )


def weekly_figure(weeks: list[dict], reference: float) -> go.Figure:
    if not weeks:
        return empty_figure("Import a Garmin archive to see weekly training.")
    figure = go.Figure()
    for zone in (*ZONES, UNKNOWN_ZONE):
        figure.add_bar(
            name=zone, x=[row["week"] for row in weeks], y=[row["zones"][zone] / 60 for row in weeks],
            marker_color=ZONE_COLORS.get(zone, ZONE_COLORS["No Data"]), width=5 * 86_400_000,
            customdata=[
                [row["sessions"], row["covered"] / row["elapsed"] if row["elapsed"] else 0,
                 row["recorded_days"]]
                for row in weeks
            ],
            hovertemplate=(
                f"{zone} · %{{y:.1f}} min<br>Week of %{{x|%d %b %Y}}<br>"
                "%{customdata[0]} sessions on %{customdata[2]} of 7 days<br>"
                "%{customdata[1]:.0%} HR coverage<extra></extra>"
            ),
        )
    figure.update_layout(
        barmode="stack", clickmode="event", yaxis_title="Recorded minutes",
        xaxis=dict(type="date", tickformat="%d %b", title_text="Week starting"),
        title=dict(text=f"Zone time · {reference:g} bpm reference", x=0, font_size=16),
    )
    return _style(figure)


def weekly_overview(weeks: list[dict]):
    if not weeks:
        return None
    sessions = sum(row["sessions"] for row in weeks)
    elapsed = sum(row["elapsed"] for row in weeks)
    covered = sum(row["covered"] for row in weeks)
    return [
        html.Div([
            _metric("Imported sessions", sessions),
            _metric("Recorded duration", clock(elapsed)),
            _metric("Heart rate coverage", f"{covered / elapsed:.1%}" if elapsed else "—"),
        ], className="diary_metrics"),
        html.P(
            "Select a bar to see its sessions. Weeks are grouped by the local activity start date. "
            "Weeks at either end of the recorded date range may be partial.",
            className="section_note",
        ),
    ]


def session_table(sessions: list[dict]):
    if not sessions:
        return html.P("No imported sessions in this week.", className="section_note")
    total_distance = sum(session["distance"] or 0 for session in sessions)
    known_distance = sum(session["distance"] is not None for session in sessions)
    coverage = f"{known_distance} of {len(sessions)} sessions"
    distance = f"{total_distance / 1000:g} km" if known_distance else "—"
    days = len({datetime.fromisoformat(row["started"]).date() for row in sessions})
    return [
        html.P(f"Imported activity on {days} of 7 days · Verified distance {distance} ({coverage})",
               className="section_note"),
        analysis_table(
            ("Session", "Activity", "Recorded duration", "HR coverage", "Mean HR (bpm)", "Verified distance"),
            [
                (session_label(row), row["activity_type"], clock(row["elapsed"]),
                 f'{row["covered"] / row["elapsed"]:.1%}' if row["elapsed"] else "—",
                 _number(row["mean_hr"]),
                 f'{row["distance"] / 1000:g} km' if row["distance"] is not None else "—")
                for row in sessions
            ],
        ),
    ]


def comparison_view(bouts: list[tuple[str, dict, dict]]):
    """Render onset-aligned profiles and the cadence/heart-rate comparison."""
    figure = make_subplots(
        rows=2, cols=1, shared_xaxes=True, vertical_spacing=.09,
        row_heights=[.56, .44],
    )
    scatter = go.Figure()
    rows = []
    for index, (label, bout, data) in enumerate(bouts):
        color = PLOT_COLORS[index]
        for row, streams in enumerate((data["heart"], data["stride"]), 1):
            times, values = _profile(streams, bout, rate=row == 2)
            figure.add_trace(go.Scatter(
                x=times, y=values, mode="lines", name=label, legendgroup=label, showlegend=row == 1,
                line=dict(color=color, width=2), hovertemplate="%{x:.1f} s · %{y:.1f}<extra>%{fullData.name}</extra>",
            ), row=row, col=1)
        median = bout["median"]
        scatter.add_trace(go.Scatter(
            x=[bout["cadence"]], y=[median], mode="markers", name=label,
            marker=dict(color=color, size=11),
            error_y=dict(type="data", symmetric=False, array=[bout["p90"] - median],
                         arrayminus=[median - bout["p10"]], color=color, thickness=1.5),
            hovertemplate="%{x:.1f} strides/min · %{y:.1f} bpm<extra>%{fullData.name}</extra>",
        ))
        rows.append((
            label, clock(bout["end"] - bout["start"]), f'{bout["coverage"]:.0%}',
            _number(bout["cadence"]), _number(median),
            f'{_number(bout["p10"])}–{_number(bout["p90"])}',
        ))

    figure.add_vrect(x0=0, x1=SETTLING_SECONDS, fillcolor="#ddece4", opacity=.55, line_width=0)
    figure.update_yaxes(title_text="Heart rate (bpm)", row=1, col=1)
    figure.update_yaxes(title_text="Strides/min", row=2, col=1)
    figure.update_xaxes(title_text="Seconds since bout onset", row=2, col=1)
    scatter.update_layout(xaxis_title="Strides per minute", yaxis_title="Median heart rate (bpm)",
                          showlegend=False)
    return [
        analysis_table(("Bout", "Duration", "HR coverage", "Strides/min",
                        "Median (bpm)", "P10–P90 (bpm)"), rows),
        html.H3("Aligned at bout onset"),
        _graph(None, "diary_comparison_chart", _style(figure)),
        html.H3("Heart rate at similar stride frequencies"),
        html.P("Each marker is one bout. Whiskers show the time-weighted P10–P90 heart-rate range.",
               className="section_note"),
        _graph(None, "diary_week_chart", _style(scatter)),
    ]


def _profile(intervals, bout, *, rate):
    start, end = bout["start"], bout["end"]
    times, values = [], []
    previous_end = None
    for interval in intervals:
        left, right = interval[:2]
        if right <= start:
            continue
        if left >= end:
            break
        value = 60 * interval[3] / (right - left) if rate else interval[2]
        left, right = max(left, start) - start, min(right, end) - start
        if times and left != previous_end:
            times.append(None)
            values.append(None)
        times.extend((left, right))
        values.extend((value, value))
        previous_end = right
    return times, values


def recovery_view(sessions: list[dict]):
    if not sessions:
        return html.P("No comparable final stops with recorded heart rate.", className="section_note")
    figure = go.Figure()
    counts = []
    for index, seconds in enumerate(RECOVERY_CHECKPOINTS):
        drops = [(session, session["recovery"]["drops"][index]) for session in sessions
                 if session["recovery"]["drops"][index] is not None]
        counts.append(f"{seconds} s · {len(drops)} sessions")
        if drops:
            figure.add_scatter(
                name=f"{seconds} s", x=[row["started"] for row, _ in drops],
                y=[drop for _, drop in drops], mode="markers",
                marker=dict(color=PLOT_COLORS[index], size=9),
                customdata=[row["recovery"]["baseline"] for row, _ in drops],
                hovertemplate="%{x|%d %b %H:%M}<br>%{y:.1f} bpm drop<br>"
                              "Stop heart rate: %{customdata:.1f} bpm<extra>%{fullData.name}</extra>",
            )
    figure.update_layout(yaxis_title="Drop from stop (bpm)", xaxis_title="Session date")
    figure.add_hline(y=0, line_color="#aabdb2", line_width=1)
    return [
        html.P(" · ".join(counts), className="section_note"),
        _graph(None, "diary_week_chart", _style(figure)),
    ]


def session_label(session: dict) -> str:
    return datetime.fromisoformat(session["started"]).strftime("%d %b %Y · %H:%M")


def clock(seconds: float) -> str:
    minutes, s = divmod(int(seconds), 60)
    hours, m = divmod(minutes, 60)
    return f"{hours:02}:{m:02}:{s:02}"


def empty_figure(message: str) -> go.Figure:
    figure = go.Figure()
    figure.update_xaxes(visible=False)
    figure.update_yaxes(visible=False)
    figure.add_annotation(text=message, x=.5, y=.55, xref="paper", yref="paper", showarrow=False)
    return _style(figure)


def _style(figure: go.Figure) -> go.Figure:
    figure.update_layout(
        template="plotly_white", margin=dict(l=12, r=16, t=40, b=55),
        font=dict(color="#263c3a", family="system-ui, sans-serif"),
        legend=dict(orientation="h", y=-.2),
    )
    figure.update_xaxes(automargin=True, gridcolor="#e8eeed")
    figure.update_yaxes(automargin=True, gridcolor="#e8eeed")
    return figure


def _field(label, control):
    return html.Div([html.Label(label, htmlFor=control.id), control], className="diary_field")


def _metric(label, value):
    return html.Div([html.Div(label, className="kpi_label"),
                     html.Div(value, className="kpi_value")], className="kpi_card")


def _graph(graph_id, class_name, figure=None):
    return html.Div(
        dcc.Graph(figure=figure, responsive=True, config={"displaylogo": False},
                  **({"id": graph_id} if graph_id is not None else {})),
        className=class_name,
    )


def _number(value):
    return f"{value:.1f}" if value is not None else "—"


def monthly_view(groups: list[dict]):
    if not groups:
        return empty_figure("No eligible bouts for this selection."), None
    figure = go.Figure()
    labels, summaries, flagged = [], [], []
    for index, group in enumerate(groups):
        gait, points = group["gait"], group["points"]
        labels.append(gait.replace("Canter/Light", "Canter/<br>Light"))
        figure.add_box(
            x=[index - .16], q1=[group["q1"]], median=[group["median"]], q3=[group["q3"]],
            lowerfence=[group["lower"]], upperfence=[group["upper"]],
            width=.26, orientation="v", boxpoints=False, name=gait,
            line_color=PLOT_COLORS[0], fillcolor="#cce9df", hoverinfo="skip",
        )
        flags = Counter(point["flag"] for point in points)
        status = group["reason"] or ", ".join(
            f"{flags[key]} {key.lower()}" for key in ("High", "Low") if flags[key]
        ) or "No unusual bouts"
        summaries.append(html.Div([
            html.Strong(gait), html.Div(status),
            html.Small(f'{len(points)} bouts · {group["sessions"]} sessions · {group["median"]:g} bpm median'),
        ]))
        # Spread ties sideways so repeated integer readings remain selectable.
        totals = Counter(point["bout"]["median"] for point in points)
        seen = Counter()
        xs, ys, details, colors, symbols, sizes = [], [], [], [], [], []
        for point in points:
            bout, flag = point["bout"], point["flag"]
            bpm = bout["median"]
            offset = (seen[bpm] - (totals[bpm] - 1) / 2) * min(.07, .32 / totals[bpm])
            seen[bpm] += 1
            xs.append(index + .16 + offset)
            ys.append(bpm)
            details.append([
                point["id"], session_label(point), clock(bout["start"]), clock(bout["end"]),
                flag or "Bout", bout["coverage"],
            ])
            if flag:
                flagged.append((
                    gait, flag, f"{bpm:g}", session_label(point), clock(bout["start"]), clock(bout["end"]),
                ))
            colors.append("#bf5a28" if flag else "#305eae")
            symbols.append("diamond" if flag else "circle")
            sizes.append(13 if flag else 8)
        figure.add_scatter(
            x=xs, y=ys, mode="markers", name=gait, customdata=details,
            marker=dict(color=colors, symbol=symbols, size=sizes, line=dict(width=.6, color="white")),
            hovertemplate=(
                "<b>%{fullData.name} · %{customdata[4]} · %{y:g} bpm</b><br>"
                "%{customdata[1]}<br>%{customdata[2]} – %{customdata[3]} elapsed<br>"
                "%{customdata[5]:.0%} HR coverage<extra></extra>"
            ),
        )
    figure.update_layout(
        showlegend=False, clickmode="event", yaxis_title="Median heart rate (bpm)",
        xaxis=dict(tickvals=list(range(len(groups))), ticktext=labels,
                   range=[-.5, len(groups) - .5], zeroline=False, showgrid=False),
    )
    summary = [html.Div(summaries, className="monthly_summary")]
    if flagged:
        summary.append(html.Details([
            html.Summary(f"Review flagged bouts ({len(flagged)})"),
            analysis_table(("Gait", "Flag", "Median (bpm)", "Session", "From", "To"), flagged),
        ]))
    return _style(figure), summary
