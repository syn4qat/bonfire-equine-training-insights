"""Read and validate a single Garmin Blaze CSV export."""

import base64
import binascii
import csv
from io import StringIO
from pathlib import Path

import pandas as pd

STRIDE_GAITS = {
    "Stride Count Gallop": "Gallop",
    "Stride Count Canter/Light Gallop": "Canter/Light Gallop",
    "Stride Count Trot/Jog": "Trot/Jog",
    "Stride Count Walk": "Walk",
}
METADATA_COLUMNS = ("Horse Name", "Activity Type")
REQUIRED_COLUMNS = (
    "Timestamp", *METADATA_COLUMNS, "Activity Duration", "Distance (m)",
    "Heart Rate", *STRIDE_GAITS,
)


class SessionDataError(ValueError):
    """A session input problem that can be shown to the user."""


def load_session_csv(path: str | Path) -> pd.DataFrame:
    """Read an export from disk using the same rules as the upload form."""
    try:
        return parse_session_csv(Path(path).read_text(encoding="utf-8-sig"))
    except OSError as error:
        raise SessionDataError("The session file could not be read.") from error
    except UnicodeError as error:
        raise SessionDataError("Save the export as a UTF-8 CSV and try again.") from error


def parse_session_csv(content: str) -> pd.DataFrame:
    """Read comma-separated UTF-8 text with a single, unambiguous header."""
    if "\x00" in content:
        raise SessionDataError("The file contains binary data. Select a UTF-8 CSV export.")
    content = content.removeprefix("\ufeff")
    if not content.strip():
        raise SessionDataError("The CSV is empty.")
    source = StringIO(content, newline="")
    try:
        rows = csv.reader(source, strict=True)
        header = next((row for row in rows if row), [])
        if not header:
            raise SessionDataError("The CSV is empty.")
        if len(set(header)) != len(header):
            raise SessionDataError("The CSV contains duplicate column names.")
        _require_columns(header)
        if any(len(row) > len(header) for row in rows):
            raise SessionDataError("A CSV row has more fields than the header.")
        source.seek(0)
        export = pd.read_csv(source)
    except (csv.Error, pd.errors.ParserError) as error:
        raise SessionDataError("The CSV has invalid quoting or field delimiters.") from error
    except pd.errors.EmptyDataError as error:
        raise SessionDataError("The CSV is empty.") from error
    if export.empty:
        raise SessionDataError("The CSV contains headers but no observations.")
    return export


def prepare_session(export: pd.DataFrame) -> pd.DataFrame:
    """Validate session identity and time, then return a sorted copy."""
    if not export.columns.is_unique:
        raise SessionDataError("The CSV contains duplicate column names.")
    _require_columns(export.columns)
    if export.empty:
        raise SessionDataError("The CSV contains no observations.")

    samples = export.reset_index(drop=True).copy()
    for column in METADATA_COLUMNS:
        values = samples[column].astype("string").str.strip()
        values = values.mask(values.eq(""))
        if values.nunique() != 1:
            raise SessionDataError(f"The export must identify exactly one {column}.")
        samples[column] = values

    timestamps = pd.to_datetime(
        samples["Timestamp"].astype("string"), format="mixed", errors="coerce", utc=True
    )
    if timestamps.isna().any() or timestamps.duplicated().any():
        raise SessionDataError("Timestamp must contain a valid, unique date and time in each row.")

    duration_text = samples["Activity Duration"].astype("string").str.strip()
    # Reject numeric strings and bound the hours before Pandas clock conversion.
    valid_clock = duration_text.str.fullmatch(r"[0-9]{1,6}:[0-5][0-9]:[0-5][0-9](\.[0-9]{1,9})?")
    duration = pd.to_timedelta(duration_text.where(valid_clock), errors="coerce")
    if duration.isna().any() or duration.duplicated().any():
        raise SessionDataError("Activity Duration must contain unique elapsed times in HH:MM:SS format.")

    samples["Activity Duration timedelta"] = duration
    samples["Activity Duration in Seconds"] = duration.dt.total_seconds()
    order = duration.sort_values().index
    if not timestamps.loc[order].is_monotonic_increasing:
        raise SessionDataError("Timestamp and Activity Duration disagree on the order of observations.")
    return samples.loc[order].reset_index(drop=True)


def _require_columns(columns) -> None:
    missing = [column for column in REQUIRED_COLUMNS if column not in columns]
    if missing:
        raise SessionDataError(f"Missing required columns: {', '.join(missing)}.")


def decode_upload(contents: str, limit: int, limit_message: str) -> bytes:
    """Decode a Dash upload while bounding the encoded and decoded sizes."""
    if not isinstance(contents, str):
        raise SessionDataError("The upload could not be decoded. Select one file.")
    header, separator, encoded = contents.partition(",")
    if not separator or not header.startswith("data:") or not header.endswith(";base64"):
        raise SessionDataError("The upload could not be decoded. Select the file again.")
    if len(encoded) > 4 * ((limit + 2) // 3):
        raise SessionDataError(limit_message)
    try:
        data = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as error:
        raise SessionDataError("The upload has invalid base64 data.") from error
    if len(data) > limit:
        raise SessionDataError(limit_message)
    return data
