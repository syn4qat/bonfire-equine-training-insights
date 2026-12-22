"""Read paired Garmin Blaze CSV exports from a bounded ZIP stream."""

import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import PurePosixPath
from zipfile import BadZipFile, ZipFile, ZipInfo
from zlib import error as ZlibError

import pandas as pd

from bonfire.analysis import analyze_session
from bonfire.data import SessionDataError, parse_session_csv
from bonfire.diary_analysis import activity_metrics
from bonfire.intervals import build_interval_data

MAX_ARCHIVE_BYTES = 32 * 1024 * 1024
MAX_EXPANDED_BYTES = 128 * 1024 * 1024
MAX_CSV_BYTES = 10 * 1024 * 1024
MAX_MEMBERS = 2_000
GARMIN_FILES = {"activitysummary.csv", "timeseriesdata.csv"}


@dataclass(frozen=True)
class ArchiveSession:
    key: str
    digest: str
    details: dict
    csv_text: str


@dataclass(frozen=True)
class ArchiveReport:
    sessions: list[ArchiveSession]
    skipped: list[str]
    ignored_files: int


def read_archive(payload: bytes) -> ArchiveReport:
    """Read direct activity folders or a single exported ZIP inside a wrapper ZIP."""
    if len(payload) > MAX_ARCHIVE_BYTES:
        raise SessionDataError("The ZIP exceeds the 32 MiB upload limit.")
    try:
        with ZipFile(BytesIO(payload)) as archive:
            members = _files(archive, MAX_EXPANDED_BYTES)
            nested = [entry for entry in members if PurePosixPath(entry.filename).suffix.lower() == ".zip"]
            if nested:
                is_wrapper = len(nested) == 1 and not any(
                    PurePosixPath(entry.filename).name.lower() in GARMIN_FILES for entry in members
                )
                if not is_wrapper:
                    raise SessionDataError("Choose one Garmin export ZIP or a ZIP containing one export ZIP.")
                with ZipFile(BytesIO(_read(archive, nested[0], MAX_ARCHIVE_BYTES))) as inner:
                    room = MAX_EXPANDED_BYTES - nested[0].file_size
                    return _activities(inner, _files(inner, room), len(members) - 1)
            return _activities(archive, members)
    except BadZipFile as error:
        raise SessionDataError("The Garmin ZIP could not be opened.") from error


def _files(archive: ZipFile, budget: int) -> list[ZipInfo]:
    entries = archive.infolist()
    if len(entries) > MAX_MEMBERS or sum(entry.file_size for entry in entries) > budget:
        raise SessionDataError("The ZIP contains too many entries or exceeds the unpacked size limit.")
    return [entry for entry in entries if not entry.is_dir()]


def _read(archive: ZipFile, entry: ZipInfo, limit: int) -> bytes:
    if entry.flag_bits & 1:
        raise SessionDataError("An activity file or wrapper ZIP is encrypted.")
    if entry.file_size > limit:
        raise SessionDataError("An activity file or wrapper ZIP exceeds its size limit.")
    try:
        with archive.open(entry) as source:
            data = source.read(limit + 1)
        if len(data) != entry.file_size or len(data) > limit:
            raise SessionDataError("An archive member has an invalid size.")
        return data
    except (BadZipFile, RuntimeError, NotImplementedError, ZlibError) as error:
        raise SessionDataError("An archive member uses unsupported compression or is damaged.") from error


def _activities(archive: ZipFile, entries: list[ZipInfo], ignored_files: int = 0) -> ArchiveReport:
    groups: dict[PurePosixPath, dict[str, list[ZipInfo]]] = {}
    for entry in entries:
        path = PurePosixPath(entry.filename)
        name = path.name.lower()
        if path.is_absolute() or ".." in path.parts or "\\" in entry.filename:
            raise SessionDataError("The ZIP contains an invalid entry path.")
        if path.suffix.lower() == ".zip":
            raise SessionDataError("Only one level of ZIP wrapping is supported.")
        if name in GARMIN_FILES:
            groups.setdefault(path.parent, {}).setdefault(name, []).append(entry)
        else:
            ignored_files += 1
    if not groups:
        raise SessionDataError("The ZIP has no Garmin activity summary or time-series files.")

    sessions, skipped = [], []
    for folder, files in groups.items():
        try:
            if set(files) != GARMIN_FILES or any(len(matches) != 1 for matches in files.values()):
                raise SessionDataError("Expected one ActivitySummary.csv and one TimeSeriesData.csv in the folder.")
            summary = _read(archive, files["activitysummary.csv"][0], MAX_CSV_BYTES).decode("utf-8-sig")
            series = _read(archive, files["timeseriesdata.csv"][0], MAX_CSV_BYTES).decode("utf-8-sig")
            sessions.append(_pair(summary, series))
        except UnicodeError:
            skipped.append(f"{folder}. The CSV files must use UTF-8.")
        except SessionDataError as error:
            skipped.append(f"{folder}. {error}")
    return ArchiveReport(sessions, skipped, ignored_files)


def _pair(summary_text: str, series_text: str) -> ArchiveSession:
    try:
        reader = csv.reader(StringIO(summary_text, newline=""), strict=True)
        headers, values = (row for row in reader if row)
    except (csv.Error, ValueError) as error:
        raise SessionDataError("The summary must contain a header and one activity row.") from error
    if len(headers) != len(values) or len(set(headers)) != len(headers):
        raise SessionDataError("The summary contains invalid or repeated columns.")
    summary = dict(zip(headers, values))
    try:
        started = datetime.fromisoformat(summary.get("Date", "").strip())
    except ValueError as error:
        raise SessionDataError("The summary needs a valid start date with a UTC offset.") from error
    if started.utcoffset() is None:
        raise SessionDataError("The summary needs a valid start date with a UTC offset.")

    session = analyze_session(parse_session_csv(series_text))
    if (summary.get("Horse Name", "").strip(), summary.get("Activity Type", "").strip()) != (
        session.horse_name, session.activity_type
    ):
        raise SessionDataError("Horse or activity type disagrees between the two files.")
    first_record = pd.Timestamp(session.samples["Timestamp"].iloc[0])
    if first_record.tzinfo is None or first_record != started:
        raise SessionDataError("The summary start does not match the first sensor timestamp with its UTC offset.")

    identity = f"{session.horse_name}\0{started.astimezone(timezone.utc).isoformat()}"
    key = sha256(identity.encode()).hexdigest()
    digest = sha256((json.dumps(summary, sort_keys=True) + "\0" + series_text).encode()).hexdigest()
    data = build_interval_data(session, key)
    details = {
        "id": key,
        "horse": session.horse_name,
        "activity_type": session.activity_type,
        "started": started.isoformat(),
        "garmin_summary": summary,
        **activity_metrics(session, data, summary),
    }
    return ArchiveSession(key, digest, details, series_text)
