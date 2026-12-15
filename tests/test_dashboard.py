import base64
import json
from pathlib import Path

import pandas as pd
import pytest

from app import create_app
from bonfire.analysis import analyze_session
from bonfire.data import load_session_csv
from bonfire.figures import build_figures
from bonfire.layout import build_session_view

FIXTURE = Path(__file__).parent / "fixtures" / "session.csv"


@pytest.fixture
def session():
    return analyze_session(load_session_csv(FIXTURE))


def test_session_overview_and_grid(session):
    view = build_session_view(session, build_figures(session))
    cards = view.children[1].children
    assert [card.children[1].children for card in cards] == [
        "00:00:12", "195 bpm", "Unavailable", "5"
    ]
    grid = view.children[-1].children[-1].children[1]
    assert [row["Gait"] for row in grid.rowData] == ["Unknown", "Walk", "Trot/Jog", "Walk"]
    assert [row["Heart Rate Zone"] for row in grid.rowData] == [
        "No Zone", "Zone 2", "Zone 5", "No Data"
    ]
    assert [row["dStride Count Walk"] for row in grid.rowData] == [None, 3, 0, 3]
    assert "Recovery Note" not in grid.rowData[0]
    assert grid.defaultColDef["sortable"] and grid.defaultColDef["filter"]


def test_distribution_uses_valid_observations_and_reports_missing(session):
    figures = build_figures(session)
    assert not figures.gait_zones["Gallop"].data
    walk = figures.gait_zones["Walk"]
    assert list(walk.data[0].labels) == ["Zone 2"]
    assert list(walk.data[0].values) == [1]
    assert "1 valid · 1 missing or invalid" in [a.text for a in walk.layout.annotations]


def test_timelines_show_elapsed_seconds_and_do_not_bridge_missing_hr():
    export = load_session_csv(FIXTURE)
    export["Heart Rate"] = [100, 195, None, 100, 195]
    figures = build_figures(analyze_session(export))
    trace = figures.heart_rate.data[0]
    assert trace.name == "Zone 5"
    assert list(trace.x) == [0, 1, None, 8, 12]
    assert list(trace.y) == [100, 195, None, 100, 195]
    assert not trace.connectgaps
    assert figures.heart_rate.layout.xaxis.range == figures.gait_heart_rate.layout.xaxis.range


def test_optional_measurements_can_all_be_blank():
    export = load_session_csv(FIXTURE)
    export.loc[:, export.columns.str.startswith("Stride Count")] = float("nan")
    export["Heart Rate"] = None
    session = analyze_session(export)
    figures = build_figures(session)
    assert session.stride_samples.empty and pd.isna(session.peak_heart_rate)
    assert not figures.heart_rate.data and not figures.gait_heart_rate.data
    assert "No stride snapshots" in figures.gait_heart_rate.layout.annotations[0].text


def test_dashboard_starts_empty_and_can_preload_csv_from_another_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for path, should_show_horse in [(None, False), (FIXTURE, True)]:
        client = create_app(path).server.test_client()
        assert client.get("/").status_code == 200
        assert client.get("/assets/style.css").status_code == 200
        layout = client.get("/_dash-layout")
        assert layout.status_code == 200
        assert ("Synthetic Horse" in layout.get_data(as_text=True)) == should_show_horse


def upload(text):
    return "data:text/csv;base64," + base64.b64encode(text.encode()).decode()


@pytest.fixture
def update():
    dashboard = create_app()
    client = dashboard.server.test_client()
    outputs = [
        {"id": name, "property": "children"}
        for name in ("session-view", "session-feedback", "zone-boundaries")
    ] + [{"id": "analysis-session-key", "property": "data"}]

    def refresh(contents, reference=216, filename="session.csv", *, key=None, changed=None):
        response = client.post(
            "/_dash-update-component",
            json={
                "output": next(iter(dashboard.callback_map)),
                "outputs": outputs,
                "changedPropIds": changed or ["session-upload.contents"],
                "inputs": [
                    {"id": "session-upload", "property": "contents", "value": contents},
                    {"id": "zone-reference", "property": "value", "value": reference},
                    {"id": "session-upload", "property": "filename", "value": filename},
                    {"id": "diary-open-request", "property": "data", "value": None},
                ],
                "state": [{"id": "analysis-session-key", "property": "data", "value": key}],
            },
        )
        assert response.status_code == 200
        return response.get_json()["response"]

    return refresh


def test_upload_replace_and_recalculate_in_callback(update):
    def first_zone(response):
        def find_grid(node):
            if isinstance(node, dict):
                if node.get("type") == "AgGrid":
                    return node["props"]["rowData"]
                return find_grid(node.get("props", {}).get("children"))
            if isinstance(node, list):
                for child in node:
                    rows = find_grid(child)
                    if rows is not None:
                        return rows

        return find_grid(response["session-view"]["children"])[0]["Heart Rate Zone"]

    initial = update(None)
    assert "Your session overview" in json.dumps(initial)
    original = upload(FIXTURE.read_text())
    first = update([original], filename=["session.csv"])
    assert "Synthetic Horse" in json.dumps(first)
    assert first_zone(first) == "No Zone"

    recalculated = update([original], reference=140, filename=["session.csv"])
    assert first_zone(recalculated) == "Zone 3"
    assert "70 bpm" in json.dumps(recalculated["zone-boundaries"])

    renamed = upload(FIXTURE.read_text().replace("Synthetic Horse", "Another Horse"))
    replacement = update(renamed, filename="new.csv")
    assert "Another Horse" in json.dumps(replacement)
    assert "Synthetic Horse" not in json.dumps(replacement)


@pytest.mark.parametrize(
    ("contents", "reference", "name", "message"),
    [
        ([upload("x"), upload("y")], 216, ["first.csv", "second.csv"], "exactly one"),
        (upload("a,b\n1,2"), 216, "bad.csv", "Missing required columns"),
        (upload(""), 216, "empty.csv", "empty"),
        ("data:text/csv;base64,!?", 216, "bad.csv", "base64"),
        (upload(FIXTURE.read_text()), 216, "bad.txt", ".csv extension"),
        (upload(FIXTURE.read_text()), 0, "good.csv", "positive"),
        (upload(FIXTURE.read_text()), None, "good.csv", "positive"),
    ],
)
def test_errors_clear_previous_session(update, contents, reference, name, message):
    assert "Synthetic Horse" in json.dumps(update(upload(FIXTURE.read_text())))
    failure = update(contents, reference, name)
    assert message in json.dumps(failure["session-feedback"])
    assert "Your session overview" in json.dumps(failure["session-view"])
    assert "Synthetic Horse" not in json.dumps(failure)


def test_upload_limit_reports_error_and_clears_session(update, monkeypatch):
    assert "Synthetic Horse" in json.dumps(update(upload(FIXTURE.read_text())))
    monkeypatch.setattr("bonfire.callbacks.MAX_UPLOAD_BYTES", 4)
    for payload in ("12345", "1234567"):
        failure = update([upload(payload)], filename=["large.csv"])
        assert "upload limit" in json.dumps(failure["session-feedback"])
        assert "Synthetic Horse" not in json.dumps(failure["session-view"])


def test_analysis_key_tracks_uploads_and_stays_on_reference_change(update):
    contents = [upload(FIXTURE.read_text())]
    filename = ["same.csv"]
    first = update(contents, filename=filename)["analysis-session-key"]["data"]
    changed = update(contents, reference=140, filename=filename, key=first,
                     changed=["zone-reference.value"])
    assert changed["analysis-session-key"]["data"] == first
    replacement = update(contents, filename=filename, key=first)
    assert replacement["analysis-session-key"]["data"] != first
    failure = update([upload("a,b")], filename=filename, key=first)
    assert failure["analysis-session-key"]["data"] is None


def test_stride_frequency_is_in_gait_hover(session):
    chart = build_figures(session).gait_heart_rate
    by_time = {x: details[3] for trace in chart.data for x, details in zip(trace.x, trace.customdata)}
    assert by_time[0] == "—"
    assert by_time[4] == "45.0 strides/min"
    assert by_time[8] == "60.0 strides/min"
