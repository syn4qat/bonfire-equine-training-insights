from pathlib import Path

import pytest

from bonfire.analysis import analyze_session
from bonfire.data import SessionDataError, load_session_csv, parse_session_csv

FIXTURE = Path(__file__).parent / "fixtures" / "session.csv"


def test_valid_csv_accepts_bom_and_optional_blank_measurements():
    data = parse_session_csv("\ufeff" + FIXTURE.read_text())
    assert len(data) == 5
    assert data["Distance (m)"].isna().all()


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("", "empty"),
        ("Horse Name,Timestamp\nHorse,2025-01-01", "Missing required columns"),
        ("Timestamp,Timestamp\n1,2", "duplicate column names"),
        (FIXTURE.read_text().splitlines()[0] + "\n", "no observations"),
        (FIXTURE.read_text() + '"unclosed\n', "invalid quoting"),
        (FIXTURE.read_text() + "1," * 12 + "\n", "more fields than the header"),
        ("\x00binary", "binary data"),
    ],
)
def test_invalid_csv_explains_the_problem(content, message):
    with pytest.raises(SessionDataError, match=message):
        parse_session_csv(content)


@pytest.mark.parametrize(
    ("column", "value", "message"),
    [
        ("Timestamp", "not a date", "valid, unique"),
        ("Timestamp", "2025-01-01 10:00:00", "valid, unique"),
        ("Timestamp", "2025-01-01 09:00:00", "disagree"),
        ("Activity Duration", "12", "HH:MM:SS"),
        ("Activity Duration", "00:00:00", "unique elapsed"),
        ("Activity Duration", "999999999999999:00:00", "HH:MM:SS"),
        ("Horse Name", "Different Horse", "exactly one Horse Name"),
    ],
)
def test_invalid_session_values_explain_the_problem(column, value, message):
    export = load_session_csv(FIXTURE)
    export.loc[1, column] = value
    with pytest.raises(SessionDataError, match=message):
        analyze_session(export)


def test_missing_metadata_can_be_reported_from_other_rows():
    export = load_session_csv(FIXTURE)
    export.loc[0, "Activity Type"] = None
    assert analyze_session(export).activity_type == "Practice"
    export["Activity Type"] = None
    with pytest.raises(SessionDataError, match="exactly one Activity Type"):
        analyze_session(export)
