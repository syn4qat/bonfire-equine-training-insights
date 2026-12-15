"""Persistence for the local Garmin activity diary."""

from contextlib import closing, contextmanager
import gzip
import json
import os
from pathlib import Path
import sqlite3

from bonfire.analysis import DEFAULT_ZONE_REFERENCE_BPM, zone_thresholds
from bonfire.archive import ArchiveReport


class Diary:
    def __init__(self, path: Path, default_reference: float = DEFAULT_ZONE_REFERENCE_BPM):
        self.path = path
        self.default_reference = default_reference

    @contextmanager
    def _database(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(fd)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS activities (
                    id TEXT PRIMARY KEY, digest TEXT NOT NULL, horse TEXT NOT NULL,
                    started TEXT NOT NULL, details TEXT NOT NULL, series BLOB NOT NULL
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS activity_horse ON activities(horse, started)")
            db.execute("""
                CREATE TABLE IF NOT EXISTS reference_bpm (
                    horse TEXT PRIMARY KEY, bpm REAL NOT NULL
                )
            """)
            yield db

    def add(self, report: ArchiveReport) -> list[tuple[str, dict]]:
        """Keep earlier imports when a re-export with the same identity differs."""
        prepared = [
            (session.key, session.digest, session.details["horse"], session.details["started"],
             json.dumps(session.details, allow_nan=False), gzip.compress(session.csv_text.encode()))
            for session in report.sessions
        ]
        outcomes = []
        with self._database() as db:
            for record, session in zip(prepared, report.sessions):
                result = db.execute(
                    "INSERT OR IGNORE INTO activities VALUES (?, ?, ?, ?, ?, ?)", record
                )
                if result.rowcount:
                    status = "Imported"
                else:
                    digest, = db.execute("SELECT digest FROM activities WHERE id = ?", (record[0],)).fetchone()
                    status = "Already in diary" if digest == record[1] else "Different export already in diary"
                outcomes.append((status, session.details))
        return outcomes

    def horses(self) -> list[str]:
        with self._database() as db:
            return [row[0] for row in db.execute("SELECT DISTINCT horse FROM activities ORDER BY horse")]

    def sessions(self, horse: str) -> list[dict]:
        with self._database() as db:
            rows = db.execute("SELECT details FROM activities WHERE horse = ?", (horse,))
            sessions = [json.loads(row[0]) for row in rows]
        return sorted(sessions, key=lambda row: row["started"])

    def activity(self, key: str) -> tuple[dict, str] | None:
        with self._database() as db:
            row = db.execute("SELECT details, series FROM activities WHERE id = ?", (key,)).fetchone()
        if row is None:
            return None
        return json.loads(row[0]), gzip.decompress(row[1]).decode()

    def reference(self, horse: str) -> float:
        with self._database() as db:
            row = db.execute("SELECT bpm FROM reference_bpm WHERE horse = ?", (horse,)).fetchone()
        return row[0] if row else self.default_reference

    def save_reference(self, horse: str, bpm: float) -> None:
        zone_thresholds(bpm)
        with self._database() as db:
            db.execute("INSERT OR REPLACE INTO reference_bpm VALUES (?, ?)", (horse, bpm))
