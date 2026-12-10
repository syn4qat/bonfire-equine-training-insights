from pathlib import Path

import pytest

import app
from bonfire.data import load_session_csv

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "session.csv"


@pytest.fixture
def dashboard():
    return app.create_app(FIXTURE)


def test_session_overview(dashboard):
    cards = dashboard.layout.children[1].children
    assert [card.children[1].children for card in cards] == [
        "Synthetic Horse", "00:00:12", "195 bpm", "0 m"
    ]


def test_stride_grid_and_zones(dashboard):
    grid = dashboard.layout.children[-1].children[1]
    assert [row["Gait"] for row in grid.rowData] == [
        "No Stride", "Walk", "Trot/Jog", "Walk"
    ]
    assert [row["Heart Rate Zone"] for row in grid.rowData] == [
        "No Zone", "Zone 2", "Zone 5", "No Data"
    ]
    assert [row["dStride Count Walk"] for row in grid.rowData] == [0, 3, 0, 3]
    assert "Recovery Note" not in grid.rowData[0]
    assert grid.defaultColDef == {"sortable": True, "filter": True, "resizable": True}


def test_figures_and_distribution(dashboard):
    sections = dashboard.layout.children[2:-1]
    assert [section.children[0].children for section in sections] == [
        "Stride Analysis Over Time",
        "Heart Rate Over Time",
        "Gait + Heart Rate Analysis",
        "Heart Rate Zone Distribution by Gait",
    ]
    heart_rate = sections[1].children[1].figure
    assert [trace.name for trace in heart_rate.data] == [
        "No Zone", "Zone 1", "Zone 2", "Zone 3", "Zone 4", "Zone 5"
    ]
    assert all(len(trace.x) == 5 for trace in heart_rate.data)
    donuts = sections[3].children[1].children
    assert len(donuts) == 5
    gallop = donuts[0].children[0].figure.data[0]
    assert list(gallop.labels) == ["No Data"]
    walk = donuts[3].children[0].figure.data[0]
    assert dict(zip(walk.labels, walk.values))["Zone 2"] == 1
    assert sum(walk.values) == 1


def test_dashboard_routes(dashboard):
    client = dashboard.server.test_client()
    assert client.get("/").status_code == 200
    assert client.get("/_dash-layout").status_code == 200


def test_default_csv_and_assets_resolve_from_another_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    def load_synthetic_export(path):
        assert path == app.PROJECT_DIR / "data" / "TimeSeriesData.csv"
        return load_session_csv(FIXTURE)

    monkeypatch.setattr(app, "load_session_csv", load_synthetic_export)
    dashboard = app.create_app()
    assert dashboard.server.test_client().get("/assets/style.css").status_code == 200
