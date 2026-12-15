"""Coordinate the current browser upload and heart rate setting."""

import base64
import binascii
from pathlib import Path
from uuid import uuid4

from dash import ClientsideFunction, Input, Output, State, ctx, html

from bonfire.analysis import analyze_session, zone_thresholds
from bonfire.data import SessionDataError, parse_session_csv
from bonfire.figures import build_figures
from bonfire.interval_view import build_summary
from bonfire.intervals import selected_bounds
from bonfire.layout import build_session_view, empty_session, zone_key

MAX_UPLOAD_BYTES = 10 * 1024 * 1024


def register_callbacks(app, initial_export=None) -> None:
    @app.callback(
        Output("session-view", "children"),
        Output("session-feedback", "children"),
        Output("zone-boundaries", "children"),
        Output("analysis-session-key", "data"),
        Input("session-upload", "contents"),
        Input("zone-reference", "value"),
        Input("session-upload", "filename"),
        State("analysis-session-key", "data"),
    )
    def refresh_session(contents, reference_bpm, filename, previous_key):
        try:
            zone_thresholds(reference_bpm)
        except ValueError as error:
            return empty_session(), _feedback(str(error), "error"), None, None

        boundaries = zone_key(reference_bpm)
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

    if not isinstance(contents, str):
        raise SessionDataError("The upload could not be decoded. Select one CSV file.")
    header, separator, encoded = contents.partition(",")
    if not separator or not header.startswith("data:") or not header.endswith(";base64"):
        raise SessionDataError("The upload could not be decoded. Select the CSV again.")
    if len(encoded) > 4 * ((MAX_UPLOAD_BYTES + 2) // 3):
        raise SessionDataError("This file exceeds the 10 MiB upload limit.")
    try:
        decoded = base64.b64decode(encoded, validate=True)
        if len(decoded) > MAX_UPLOAD_BYTES:
            raise SessionDataError("This file exceeds the 10 MiB upload limit.")
        content = decoded.decode("utf-8-sig")
    except (binascii.Error, UnicodeError) as error:
        raise SessionDataError("The file could not be read as UTF-8 CSV.") from error
    return parse_session_csv(content)


def _feedback(message: str, kind: str):
    return html.P(message, className=f"feedback feedback_{kind}")
