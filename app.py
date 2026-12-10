"""Bonfire's local Dash entry point."""

from pathlib import Path

from dash import Dash

from bonfire.analysis import DEFAULT_ZONE_REFERENCE_BPM, analyze_session
from bonfire.data import load_session_csv
from bonfire.figures import build_figures
from bonfire.layout import build_layout

PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_CSV_PATH = PROJECT_DIR / "data" / "TimeSeriesData.csv"


def create_app(
    csv_path: str | Path = DEFAULT_CSV_PATH,
    *,
    zone_reference_bpm: float = DEFAULT_ZONE_REFERENCE_BPM,
) -> Dash:
    """Create a dashboard from one export."""
    session = analyze_session(
        load_session_csv(csv_path), zone_reference_bpm=zone_reference_bpm
    )
    app = Dash(__name__, assets_folder=str(PROJECT_DIR / "assets"))
    app.layout = build_layout(session, build_figures(session))
    return app


if __name__ == "__main__":
    create_app().run(debug=True)
