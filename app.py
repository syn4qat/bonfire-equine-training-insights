"""Bonfire's local Dash entry point."""

from os import environ
from pathlib import Path

from dash import Dash

from bonfire.analysis import DEFAULT_ZONE_REFERENCE_BPM, analyze_session
from bonfire.callbacks import register_callbacks
from bonfire.data import load_session_csv
from bonfire.diary import Diary
from bonfire.diary_callbacks import register_diary_callbacks
from bonfire.figures import build_figures
from bonfire.layout import build_layout, build_session_view

PROJECT_DIR = Path(__file__).resolve().parent


def create_app(
    csv_path: str | Path | None = None,
    *,
    zone_reference_bpm: float = DEFAULT_ZONE_REFERENCE_BPM,
    diary_path: str | Path | None = None,
) -> Dash:
    """Create the upload dashboard with an optional local export already open."""
    export = load_session_csv(csv_path) if csv_path is not None else None
    initial_view = None
    if export is not None:
        session = analyze_session(export, zone_reference_bpm=zone_reference_bpm)
        initial_view = build_session_view(session, build_figures(session))

    app = Dash(
        __name__, assets_folder=str(PROJECT_DIR / "assets"),
        title="Bonfire | Training Insights", suppress_callback_exceptions=True,
    )
    app.layout = build_layout(zone_reference_bpm, initial_view)
    path = Path(diary_path or environ.get("BONFIRE_DIARY_PATH") or PROJECT_DIR / "data" / "diary.sqlite3")
    diary = Diary(path, zone_reference_bpm)
    register_callbacks(app, export, diary=diary)
    register_diary_callbacks(app, diary)
    return app


if __name__ == "__main__":
    create_app().run()
