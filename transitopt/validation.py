"""Structural validation of GTFS tables."""
from __future__ import annotations

from typing import Dict, List

import pandas as pd

REQUIRED_COLUMNS = {
    "stops.txt": ["stop_id", "stop_name", "stop_lat", "stop_lon"],
    "routes.txt": ["route_id", "route_type"],
    "trips.txt": ["trip_id", "route_id", "service_id"],
    "stop_times.txt": ["trip_id", "stop_id", "arrival_time", "departure_time", "stop_sequence"],
}


def validate_gtfs(tables: Dict[str, pd.DataFrame]) -> Dict[str, List[str]]:
    """Return a dict with ``errors`` and ``warnings`` lists."""
    errors: List[str] = []
    warnings: List[str] = []

    for fname, cols in REQUIRED_COLUMNS.items():
        if fname not in tables:
            errors.append(f"Missing required file: {fname}")
            continue
        missing = [c for c in cols if c not in tables[fname].columns]
        if missing:
            errors.append(f"{fname} is missing columns: {missing}")

    if "stops.txt" in tables:
        s = tables["stops.txt"]
        lat = pd.to_numeric(s.get("stop_lat"), errors="coerce")
        lon = pd.to_numeric(s.get("stop_lon"), errors="coerce")
        if lat is not None and lon is not None:
            bad = lat.isna() | lon.isna() | (lat < -90) | (lat > 90) | (lon < -180) | (lon > 180)
            n_bad = int(bad.sum())
            if n_bad:
                warnings.append(f"{n_bad} stops have invalid coordinates and will be dropped.")

    return {"errors": errors, "warnings": warnings}
