from datetime import datetime, timedelta, timezone
from io import BytesIO, StringIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile
import csv

import pytest

from bonfire.archive import read_archive
from bonfire.data import SessionDataError
from bonfire.diary import Diary
from bonfire.diary_analysis import calendar_week, comparable_bouts, monthly_gaits, recovery_groups, weekly_totals
from bonfire.diary_view import monthly_view

FIXTURE = Path(__file__).parent / "fixtures" / "session.csv"


def _zip(members):
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        for name, value in members:
            archive.writestr(name, value)
    return buffer.getvalue()


def _pair(started, folder="activity", summary_horse="Synthetic Horse", distance=True):
    rows = list(csv.DictReader(StringIO(FIXTURE.read_text())))
    for index, row in enumerate(rows):
        elapsed = timedelta(seconds=(0, 1, 4, 8, 12)[index])
        row["Timestamp"] = (started.astimezone(timezone.utc) + elapsed).isoformat()
        row["Distance (m)"] = str(index * 10) if distance else ""
    output = StringIO()
    writer = csv.DictWriter(output, fieldnames=rows[0])
    writer.writeheader()
    writer.writerows(rows)
    summary = f"Date,Horse Name,Activity Type,Activity Time,Distance (m),Avg HR\n{started.isoformat()},{summary_horse},Practice,00:00:12,40,152\n"
    return [
        (f"{folder}/ActivitySummary.csv", summary),
        (f"{folder}/TimeSeriesData.csv", output.getvalue()),
    ]


START = datetime.fromisoformat("2025-01-06T00:15:00+02:00")


def test_nested_export_keeps_original_summary_and_checks_pair():
    bad = _pair(START, "bad", summary_horse="Wrong Horse")
    good = _pair(START)
    report = read_archive(_zip([("garmin.zip", _zip(good + bad + [("other/readme.txt", "metadata")]))]))
    session, = report.sessions
    assert len(report.skipped) == 1
    assert "disagrees" in report.skipped[0]
    assert report.ignored_files == 1
    assert session.details["garmin_summary"]["Avg HR"] == "152"
    assert session.details["elapsed"] == 12
    assert session.details["covered"] == 8
    assert session.details["distance"] == 40
    assert calendar_week(session.details["started"]) == "2025-01-06"


def test_repeated_import_is_idempotent_and_changed_payload_is_preserved_as_conflict(tmp_path):
    path = tmp_path / "diary.sqlite3"
    diary = Diary(path)
    report = read_archive(_zip(_pair(START)))
    activity, = report.sessions
    assert diary.add(report) == [("Imported", activity.details)]
    [(status, _)] = Diary(path).add(read_archive(_zip(_pair(START, "renamed"))))
    assert status == "Already in diary"
    changed = read_archive(_zip(_pair(START, distance=False)))
    [(status, _)] = diary.add(changed)
    assert status == "Different export already in diary"
    assert Diary(path).activity(activity.key)[0]["distance"] == 40
    diary.save_reference("Synthetic Horse", 173)
    assert Diary(path).reference("Synthetic Horse") == 173
    assert Diary(path).reference("Other Horse") == 216
    assert path.stat().st_mode & 0o777 == 0o600


def test_bad_structure_limits_and_incomplete_pairs(monkeypatch):
    with pytest.raises(SessionDataError, match="could not be opened"):
        read_archive(b"not a zip")
    with pytest.raises(SessionDataError, match="invalid entry path"):
        read_archive(_zip([("../ActivitySummary.csv", "")]))
    with pytest.raises(SessionDataError, match="one level"):
        read_archive(_zip([("wrapper.zip", _zip([("inner.zip", _zip(_pair(START)))]))]))
    report = read_archive(_zip(_pair(START)[:1]))
    assert len(report.skipped) == 1 and not report.sessions
    monkeypatch.setattr("bonfire.archive.MAX_EXPANDED_BYTES", 25)
    with pytest.raises(SessionDataError, match="unpacked size"):
        read_archive(_zip(_pair(START)))


def test_weekly_stats_reclassify_from_covered_seconds_and_track_distance():
    report = read_archive(_zip(_pair(START) + _pair(START + timedelta(days=1), "second", distance=False)))
    sessions = [record.details for record in report.sessions]
    weekly, = weekly_totals(sessions, 216)
    assert weekly["week"] == "2025-01-06"  # UTC is still Sunday when the first session starts.
    assert weekly["sessions"] == 2
    assert weekly["recorded_days"] == 2
    assert weekly["elapsed"] == 24
    assert weekly["covered"] == 16
    assert weekly["zones"]["Unknown"] == 8
    assert weekly["distance_count"] == 1
    assert weekly["distance"] == 40
    assert sum(weekly["zones"].values()) == weekly["elapsed"]
    assert weekly_totals(sessions, 140)[0]["zones"] != weekly["zones"]
    assert weekly_totals(sessions, 140)[0]["covered"] == 16


def test_bouts_require_continuous_gait_and_covered_post_onset_heart_rate():
    data = {
        "stride": [(t, t + 4, "Trot/Jog", 6) for t in range(0, 40, 4)]
                + [(44, 48, "Trot/Jog", 6)],
        "heart": [(t, t + 1, 99 if t < 16 else 111, "No Zone") for t in range(40)],
    }
    bout, = comparable_bouts(data)
    assert (bout["start"], bout["end"], bout["cadence"], bout["coverage"]) == (0, 40, 90, 1)
    assert (bout["p10"], bout["median"], bout["p90"]) == (99, 111, 111)
    data["heart"] = data["heart"][:-10]
    assert not comparable_bouts(data)


def test_recovery_compares_only_measurable_stops_of_similar_context():
    sessions = [
        {"activity_type": "Practice", "recovery": {"baseline": 108, "gait": "Trot/Jog", "drops": [None, 5, None]}},
        {"activity_type": "Practice", "recovery": {"baseline": 100, "gait": "Trot/Jog", "drops": [0, None, None]}},
        {"activity_type": "Practice", "recovery": {"baseline": 110, "gait": "Trot/Jog", "drops": [None] * 3}},
        {"activity_type": "Trail", "recovery": {"baseline": 109, "gait": "Trot/Jog", "drops": [1, None, None]}},
        {"activity_type": "Practice", "recovery": {"baseline": 110, "gait": "Trot/Jog", "drops": [1, None, None]}},
    ]
    groups = recovery_groups(sessions)
    assert groups[("Practice", "Trot/Jog", 100)] == sessions[:2]
    assert groups[("Trail", "Trot/Jog", 100)] == [sessions[3]]
    assert groups[("Practice", "Trot/Jog", 110)] == [sessions[4]]


def _monthly_sessions(values, count=3):
    return [
        {"id": str(i), "started": f"2025-02-0{i+1}T00:15:00+02:00", "activity_type": "Practice",
         "bouts": [{"gait": "Walk", "median": bpm, "start": j * 60, "end": j * 60 + 40,
                    "coverage": 1} for j, bpm in enumerate(values[i::count])]}
        for i in range(count)
    ]


def test_monthly_gaits_isolate_local_month_activity_and_gait():
    sessions = _monthly_sessions([40, 60, 60, 60, 65, 70, 70, 70, 100])
    sessions[0]["bouts"].append(dict(sessions[0]["bouts"][0], gait="Trot/Jog"))
    sessions.extend([dict(sessions[1], activity_type="Trail"),
                     dict(sessions[1], started="2024-02-01T10:00:00+02:00")])
    walk, trot = monthly_gaits(sessions, "2025-02", "Practice")
    assert (walk["q1"], walk["median"], walk["q3"]) == (60, 65, 70)
    assert (walk["lower"], walk["upper"]) == (60, 70)
    assert len(walk["points"]) == 9
    assert len(trot["points"]) == 1 and trot["reason"]
    assert sorted(p["flag"] for p in walk["points"] if p["flag"]) == ["High", "Low"]
    assert not monthly_gaits(sessions, "2025-01", "Practice")
    figure, summary = monthly_view([walk, trot])
    assert figure.data[1].customdata[0][0] == "0"
    assert figure.data[1].marker.symbol.count("diamond") == 2
    assert summary[1].children[0].children == "Review flagged bouts (2)"


@pytest.mark.parametrize("values,count", [
    ([20, 50, 55, 60, 65, 70, 150], 3),
    ([20, 50, 55, 60, 65, 70, 75, 150], 2),
    ([20, 60, 60, 60, 60, 60, 60, 150], 3),
])
def test_monthly_gaits_suppress_flags_without_evidence(values, count):
    group, = monthly_gaits(_monthly_sessions(values, count), "2025-02", "Practice")
    assert group["reason"]
    assert not any(p["flag"] for p in group["points"])
    assert (group["lower"], group["upper"]) == (20, 150)


def test_values_on_monthly_fences_are_included():
    group, = monthly_gaits(_monthly_sessions([45, 60, 60, 65, 65, 70, 70, 85]), "2025-02", "Practice")
    assert group["reason"] is None
    assert not any(p["flag"] for p in group["points"])
