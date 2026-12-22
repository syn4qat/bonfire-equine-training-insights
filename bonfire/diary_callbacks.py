"""Connect archive imports and multi-session analysis to the diary view."""

from collections import Counter
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from dash import Input, Output, State, ctx, html, no_update
from dash.exceptions import PreventUpdate

from bonfire.analysis import analyze_session
from bonfire.archive import MAX_ARCHIVE_BYTES, read_archive
from bonfire.data import SessionDataError, decode_upload, parse_session_csv
from bonfire.diary import Diary
from bonfire.diary_analysis import calendar_week, monthly_gaits, recovery_groups, weekly_totals
from bonfire.diary_view import (
    clock, comparison_view, monthly_view, recovery_view, session_label, session_table, weekly_figure, weekly_overview,
)
from bonfire.intervals import build_interval_data

MAX_COMPARED_BOUTS = 8


def register_diary_callbacks(app, diary: Diary) -> None:
    @app.callback(
        Output("diary-import-status", "children"),
        Output("diary-import-version", "data"),
        Output("diary-upload", "contents"),
        Input("diary-upload", "contents"),
        State("diary-upload", "filename"),
        prevent_initial_call=True,
    )
    def import_archive(contents, filename):
        if not contents:
            raise PreventUpdate
        if not filename or Path(filename).suffix.lower() != ".zip":
            return _notice("Choose a Garmin file with a .zip extension.", "error"), no_update, None
        try:
            payload = decode_upload(contents, MAX_ARCHIVE_BYTES, "The ZIP exceeds the 32 MiB upload limit.")
            report = read_archive(payload)
            outcomes = diary.add(report)
        except SessionDataError as error:
            return _notice(str(error), "error"), no_update, None
        except (OSError, sqlite3.Error):
            return _notice("The local diary database could not be written.", "error"), no_update, None
        counts = Counter(status for status, _ in outcomes)
        added, duplicates = counts["Imported"], counts["Already in diary"]
        needs_review = len(report.skipped) + counts["Different export already in diary"]
        message = f"{added} imported · {duplicates} already in diary · {needs_review} need review"
        details = [
            f'{status} · {session_label(session)} · {session["horse"]} · {session["activity_type"]}'
            for status, session in outcomes
        ] + report.skipped
        if report.ignored_files:
            details.append(f"Ignored {report.ignored_files} additional archive files.")
        return [
            _notice(message, "success" if added or duplicates else "error"),
            html.Details([html.Summary("Import details"), html.Ul([html.Li(item) for item in details])]),
        ], uuid4().hex, None

    @app.callback(
        Output("diary-horse", "options"),
        Output("diary-horse", "value"),
        Input("diary-import-version", "data"),
        State("diary-horse", "value"),
    )
    def list_horses(_, current):
        horses = diary.horses()
        return horses, current if current in horses else next(iter(horses), None)

    @app.callback(Output("diary-reference", "value"), Input("diary-horse", "value"))
    def load_reference(horse):
        return diary.reference(horse) if horse else None

    @app.callback(
        Output("diary-reference-status", "children"),
        Output("diary-reference-version", "data"),
        Input("diary-save-reference", "n_clicks"),
        Input("diary-horse", "value"),
        State("diary-reference", "value"),
        prevent_initial_call=True,
    )
    def save_reference(clicks, horse, bpm):
        if ctx.triggered_id != "diary-save-reference" or not clicks:
            return "", no_update
        if not horse:
            return "Import a session before saving a reference.", no_update
        try:
            diary.save_reference(horse, bpm)
        except ValueError as error:
            return str(error), no_update
        return f"Saved {bpm:g} bpm for {horse}.", uuid4().hex

    @app.callback(
        Output("diary-overview", "children"),
        Output("diary-week-chart", "figure"),
        Output("diary-week", "options"),
        Output("diary-activity-type", "options"),
        Output("diary-activity-type", "value"),
        Output("diary-recovery-group", "options"),
        Output("diary-recovery-group", "value"),
        Input("diary-horse", "value"),
        Input("diary-import-version", "data"),
        Input("diary-reference-version", "data"),
        State("diary-activity-type", "value"),
        State("diary-recovery-group", "value"),
    )
    def diary_overview(horse, _import_version, _reference_version, current_type, current_group):
        sessions = diary.sessions(horse) if horse else []
        reference = diary.reference(horse) if horse else diary.default_reference
        weeks = weekly_totals(sessions, reference)
        options = [row["week"] for row in weeks]
        types = sorted({row["activity_type"] for row in sessions})
        groups = recovery_groups(sessions)
        group_options = [
            {"label": f"{activity} · {gait} · {band}–{band + 10} bpm (upper bound excluded) · {len(rows)} sessions",
             "value": json.dumps((activity, gait, band))}
            for (activity, gait, band), rows in sorted(groups.items(), key=lambda item: (-len(item[1]), item[0]))
        ]
        group_ids = [option["value"] for option in group_options]
        return (
            weekly_overview(weeks), weekly_figure(weeks, reference), options,
            types, current_type if current_type in types else next(iter(types), None),
            group_options, current_group if current_group in group_ids else next(iter(group_ids), None),
        )

    @app.callback(
        Output("diary-week", "value"),
        Input("diary-week", "options"),
        Input("diary-week-chart", "clickData"),
        State("diary-week", "value"),
    )
    def select_week(options, click, current):
        if not options:
            return None
        if ctx.triggered_id == "diary-week-chart" and click and click.get("points"):
            clicked = str(click["points"][0].get("x", ""))[:10]
            if clicked in options:
                return clicked
        return current if current in options else options[-1]

    @app.callback(
        Output("diary-session-table", "children"),
        Output("diary-session", "options"),
        Output("diary-session", "value"),
        Output("diary-open", "disabled"),
        Input("diary-horse", "value"),
        Input("diary-week", "value"),
        Input("diary-import-version", "data"),
        State("diary-session", "value"),
    )
    def week_sessions(horse, week, _version, current):
        sessions = [row for row in diary.sessions(horse) if calendar_week(row["started"]) == week] if horse else []
        options = [{"label": f'{session_label(row)} · {row["activity_type"]}', "value": row["id"]} for row in sessions]
        ids = [option["value"] for option in options]
        return session_table(sessions), options, current if current in ids else next(iter(ids), None), not ids

    @app.callback(
        Output("diary-open-request", "data"),
        Output("workspace-view", "value"),
        Output("zone-reference", "value"),
        Output("session-upload", "contents"),
        Input("diary-open", "n_clicks"),
        Input("diary-month-chart", "clickData"),
        State("diary-session", "value"),
        prevent_initial_call=True,
    )
    def open_session(clicks, click, key):
        if ctx.triggered_id == "diary-month-chart":
            if not click or not click.get("points") or not click["points"][0].get("customdata"):
                raise PreventUpdate
            key = click["points"][0]["customdata"][0]
        elif not clicks:
            raise PreventUpdate
        activity = diary.activity(key) if key else None
        if activity is None:
            raise PreventUpdate
        details, _ = activity
        return {"id": key, "request": uuid4().hex}, "analysis", diary.reference(details["horse"]), None

    @app.callback(
        Output("diary-month", "options"),
        Output("diary-month", "value"),
        Input("diary-horse", "value"),
        Input("diary-import-version", "data"),
        State("diary-month", "value"),
    )
    def list_months(horse, _version, current):
        months = sorted({s["started"][:7] for s in diary.sessions(horse)}, reverse=True) if horse else []
        return months, current if current in months else next(iter(months), None)

    @app.callback(
        Output("diary-month-type", "options"),
        Output("diary-month-type", "value"),
        Input("diary-horse", "value"),
        Input("diary-month", "value"),
        Input("diary-import-version", "data"),
        State("diary-month-type", "value"),
    )
    def month_types(horse, month, _version, current):
        sessions = diary.sessions(horse) if horse else []
        counts = Counter(s["activity_type"] for s in sessions if s["started"][:7] == month)
        types = [name for name, _ in counts.most_common()]
        return types, current if current in types else next(iter(types), None)

    @app.callback(
        Output("diary-month-chart", "figure"),
        Output("diary-month-summary", "children"),
        Input("diary-horse", "value"),
        Input("diary-month", "value"),
        Input("diary-month-type", "value"),
        Input("diary-import-version", "data"),
    )
    def month_chart(horse, month, activity_type, _version):
        sessions = diary.sessions(horse) if horse else []
        return monthly_view(monthly_gaits(sessions, month, activity_type))

    @app.callback(
        Output("diary-bouts", "options"),
        Output("diary-bouts", "value"),
        Input("diary-horse", "value"),
        Input("diary-activity-type", "value"),
        Input("diary-gait", "value"),
        Input("diary-import-version", "data"),
        State("diary-bouts", "value"),
    )
    def list_bouts(horse, activity_type, gait, _version, selected):
        if not horse:
            return [], []
        options = [
            {"label": f'{label} · {clock(bout["end"] - bout["start"])} long', "value": key}
            for key, (label, _, bout) in _bouts(diary.sessions(horse), activity_type, gait).items()
        ]
        keys = {option["value"] for option in options}
        return options, [key for key in selected or [] if key in keys]

    @app.callback(
        Output("diary-comparison", "children"),
        Input("diary-bouts", "value"),
        Input("diary-horse", "value"),
        Input("diary-activity-type", "value"),
        Input("diary-gait", "value"),
    )
    def compare_bouts(selected, horse, activity_type, gait):
        if not horse:
            return None
        bouts = _bouts(diary.sessions(horse), activity_type, gait)
        keys = list(dict.fromkeys(key for key in selected or [] if key in bouts))
        if len(keys) < 2:
            message = "Select at least two eligible bouts." if bouts else "No eligible bouts for this gait and activity type."
            return html.P(message, className="section_note")
        if len(keys) > MAX_COMPARED_BOUTS:
            return html.P(f"Select up to {MAX_COMPARED_BOUTS} bouts.", className="section_note")
        session_data = {}
        comparison = []
        for key in keys:
            label, session_id, bout = bouts[key]
            if session_id not in session_data:
                activity = diary.activity(session_id)
                if activity is None:
                    return html.P("A selected session is unavailable.", className="section_note")
                _, csv_text = activity
                session = analyze_session(parse_session_csv(csv_text))
                session_data[session_id] = build_interval_data(session, session_id)
            comparison.append((label, bout, session_data[session_id]))
        return comparison_view(comparison)

    @app.callback(
        Output("diary-recovery", "children"),
        Input("diary-horse", "value"),
        Input("diary-recovery-group", "value"),
        Input("diary-import-version", "data"),
    )
    def show_recovery(horse, selection, _version):
        groups = recovery_groups(diary.sessions(horse)) if horse else {}
        return recovery_view(next((rows for key, rows in groups.items() if json.dumps(key) == selection), []))


def _bouts(sessions: list[dict], activity_type: str, gait: str) -> dict:
    return {
        f'{session["id"]}:{index}': (
            f'{session_label(session)} · {clock(bout["start"])}', session["id"], bout,
        )
        for session in sessions if session["activity_type"] == activity_type
        for index, bout in enumerate(session["bouts"]) if bout["gait"] == gait
    }


def _notice(message: str, kind: str):
    return html.P(message, className=f"feedback feedback_{kind}")
