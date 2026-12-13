"""GTFS ZIP ingestion."""
from __future__ import annotations

import io
import zipfile
from typing import Dict

import pandas as pd

REQUIRED_FILES = ["stops.txt", "routes.txt", "trips.txt", "stop_times.txt"]
OPTIONAL_FILES = [
    "calendar.txt", "calendar_dates.txt", "shapes.txt",
    "transfers.txt", "agency.txt",
]


def _find_member(names: list[str], target: str) -> str | None:
    """Return the archive member name matching `target` (ignoring sub-folders)."""
    for n in names:
        if n == target or n.endswith("/" + target):
            return n
    return None


def load_gtfs_from_zip(zip_bytes: bytes) -> Dict[str, pd.DataFrame]:
    """Read a GTFS ZIP archive and return a dict of DataFrames.

    Raises ``ValueError`` if a required file is missing.
    """
    tables: Dict[str, pd.DataFrame] = {}
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:
        raise ValueError(f"Uploaded file is not a valid ZIP archive: {exc}") from exc

    with zf:
        names = zf.namelist()
        for req in REQUIRED_FILES:
            if _find_member(names, req) is None:
                raise ValueError(f"Required GTFS file missing: {req}")

        for fname in REQUIRED_FILES + OPTIONAL_FILES:
            member = _find_member(names, fname)
            if member is None:
                continue
            with zf.open(member) as fh:
                df = pd.read_csv(fh, dtype=str, low_memory=False, encoding="utf-8-sig")
            tables[fname] = df

    return tables
