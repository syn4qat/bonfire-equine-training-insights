"""Load the CSV input for a Bonfire session."""

from pathlib import Path

import pandas as pd


def load_session_csv(path: str | Path) -> pd.DataFrame:
    """Read an export using Pandas' existing CSV parsing defaults."""
    return pd.read_csv(path)
