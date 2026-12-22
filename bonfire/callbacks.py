"""Coordinate the current browser upload and heart rate setting."""

from pathlib import Path
from uuid import uuid4

from dash import ClientsideFunction, Input, Output, State, ctx, html

from bonfire.analysis import analyze_session, zone_thresholds
from bonfire.data import SessionDataError, decode_upload, parse_session_csv
from bonfire.diary import Diary
from bonfire.figures import build_figures
from bonfire.interval_view import build_summary
from bonfire.intervals import selected_bounds
from bonfire.layout import build_session_view, empty_session, zone_key

MAX_UPLOAD_BYTES = 10 * 1024 * 1024


def register_callbacks(app, initial_export=None, *, diary: Diary) -> None:
    @app.callback(
        Output("session-view", "children"),
        Output("session-feedback", "children"),
        Output("zone-boundaries", "children"),
        Output("analysis-session-key", "data"),
        Input("session-upload", "contents"),
        Input("zone-reference", "value"),
        Input("session-upload", "filename"),
        Input("diary-open-request", "data"),
        State("analysis-session-key", "data"),
    )
    def refresh_session(contents, reference_bpm, filename, diary_request, previous_key):
        triggered = set(ctx.triggered_prop_ids)
        diary_key = None
        if "diary-open-request.data" in triggered and diary_request:
            diary_key = f'diary:{diary_request["id"]}:{diary_request["request"]}'
        elif triggered == {"zone-reference.value"} and (previous_key or "").startswith("diary:"):
            diary_key = previous_key
        try:
            zone_thresholds(reference_bpm)
        except ValueError as error:
            return empty_session(), _feedback(str(error), "error"), None, diary_key

        boundaries = zone_key(reference_bpm)
        if diary_key:
            activity = diary.activity(diary_key.split(":")[1])
            if activity is None:
                return empty_session(), _feedback("The diary session is unavailable.", "error"), boundaries, None
            details, csv_text = activity
            session = analyze_session(parse_session_csv(csv_text), zone_reference_bpm=reference_bpm)
            view = build_session_view(
                session, build_figures(session), diary_key, garmin_summary=details["garmin_summary"],
            )
            return view, _feedback("Opened a session from the training diary.", "success"), boundaries, diary_key

        try:
            if isinstance(contents, list):
                if len(contents) != 1 or not isinstance(filename, list) or len(filename) != 1:
                    raise SessionDataError("Select exactly one Garmin Blaze CSV at a time.")
                contents, filename = contents[0], filename[0]
            export = initial_export if contents is None else _read_upload(contents, filename)
            if export is None:
                return empty_session(), None, boundaries, None
            session = analyze_session(export, zone_reference_bpm=reference_bpm)
        except SessionDataError as error:
            return empty_session(), _feedback(str(error), "error"), boundaries, None

        if contents is None:
            key = "preloaded-session"
        elif previous_key and set(ctx.triggered_prop_ids) == {"zone-reference.value"}:
            key = previous_key
        else:
            key = uuid4().hex
        view = build_session_view(session, build_figures(session), key)
        if contents is None:
            return view, None, boundaries, key
        message = f"Loaded {filename} · {len(session.samples):,} observations"
        return view, _feedback(message, "success"), boundaries, key

    @app.callback(
        Output("interval-summary", "children"),
        Input("interval-data", "data"),
        Input("interval-window", "data"),
    )
    def refresh_summary(data, selection):
        return build_summary(data, *selected_bounds(data, selection))

    graphs = ("heart-timeline", "gait-heart-timeline")
    app.clientside_callback(
        ClientsideFunction("bonfire", "syncTimelines"),
        *(Output(graph, "figure") for graph in graphs),
        Output("timeline-viewport", "data"),
        *(Input(graph, "relayoutData") for graph in graphs),
        Input("interval-data", "data"),
        Input("interval-window", "data"),
        *(State(graph, "figure") for graph in graphs),
        State("timeline-viewport", "data"),
    )
    app.clientside_callback(
        ClientsideFunction("bonfire", "switchView"),
        Output("workspace", "className"),
        Input("workspace-view", "value"),
    )
    app.clientside_callback(
        ClientsideFunction("bonfire", "selectInterval"),
        Output("interval-window", "data"),
        Output("interval-start", "value"),
        Output("interval-end", "value"),
        Output("interval-feedback", "children"),
        Output("gait-selection-status", "children"),
        Input("interval-apply", "n_clicks"),
        Input("interval-use-view", "n_clicks"),
        Input("interval-reset", "n_clicks"),
        Input("gait-heart-timeline", "clickData"),
        Input("interval-data", "data"),
        State("interval-start", "value"),
        State("interval-end", "value"),
        State("timeline-viewport", "data"),
        State("interval-window", "data"),
    )


def _read_upload(contents: str, filename: str | None):
    if not isinstance(filename, str) or Path(filename).suffix.lower() != ".csv":
        raise SessionDataError("Choose a Garmin Blaze file with a .csv extension.")

    data = decode_upload(contents, MAX_UPLOAD_BYTES, "This file exceeds the 10 MiB upload limit.")
    try:
        content = data.decode("utf-8-sig")
    except UnicodeError as error:
        raise SessionDataError("The file could not be read as UTF-8 CSV.") from error
    return parse_session_csv(content)


def _feedback(message: str, kind: str):
    return html.P(message, className=f"feedback feedback_{kind}")
