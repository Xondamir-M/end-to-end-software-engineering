"""GTFS preprocessing: filtering, consolidation, calendar handling."""
from __future__ import annotations

from datetime import date
from typing import Dict, Tuple

import numpy as np
import pandas as pd

from config import BERLIN_BBOX

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

def parse_gtfs_time(t: str) -> float:
    """Convert a GTFS 'HH:MM:SS' string into seconds from midnight (NaN-safe)."""
    if pd.isna(t):
        return np.nan
    parts = str(t).split(":")
    if len(parts) != 3:
        return np.nan
    try:
        h, m, s = int(parts[0]), int(parts[1]), int(parts[2])
    except ValueError:
        return np.nan
    return h * 3600 + m * 60 + s


def time_str_to_seconds(t: str) -> int:
    val = parse_gtfs_time(t)
    if pd.isna(val):
        raise ValueError(f"Invalid GTFS time: {t!r}")
    return int(val)

def filter_berlin_stops(stops: pd.DataFrame) -> pd.DataFrame:
    """Keep stops whose coordinates fall inside the Berlin bounding box."""
    s = stops.copy()
    s["stop_lat"] = pd.to_numeric(s["stop_lat"], errors="coerce")
    s["stop_lon"] = pd.to_numeric(s["stop_lon"], errors="coerce")
    s = s.dropna(subset=["stop_lat", "stop_lon"])
    lat_ok = (s["stop_lat"] >= BERLIN_BBOX[0]) & (s["stop_lat"] <= BERLIN_BBOX[1])
    lon_ok = (s["stop_lon"] >= BERLIN_BBOX[2]) & (s["stop_lon"] <= BERLIN_BBOX[3])
    return s[lat_ok & lon_ok].copy()


def consolidate_parent_stations(
    stops: pd.DataFrame,
) -> Tuple[pd.DataFrame, Dict[str, str]]:
    """Reduce platform-level stops to parent stations.

    Returns:
        stations: one row per ``station_id`` with averaged coordinates.
        stop_to_station: mapping from every original ``stop_id`` to ``station_id``.
    """
    s = stops.copy()
    if "parent_station" not in s.columns:
        s["parent_station"] = ""
    s["parent_station"] = s["parent_station"].fillna("").astype(str)
    s["station_id"] = np.where(s["parent_station"] != "", s["parent_station"], s["stop_id"])

    stations = (
        s.groupby("station_id")
        .agg(
            station_name=("stop_name", "first"),
            station_lat=("stop_lat", "mean"),
            station_lon=("stop_lon", "mean"),
        )
        .reset_index()
    )
    stop_to_station = dict(
        zip(s["stop_id"].astype(str), s["station_id"].astype(str))
    )
    return stations, stop_to_station

def available_date_range(tables: Dict[str, pd.DataFrame]) -> Tuple[pd.Timestamp | None, pd.Timestamp | None]:
    if "calendar.txt" not in tables:
        return None, None
    c = tables["calendar.txt"]
    start = pd.to_datetime(c["start_date"], format="%Y%m%d", errors="coerce")
    end = pd.to_datetime(c["end_date"], format="%Y%m%d", errors="coerce")
    return start.min(), end.max()


def is_date_in_calendar(tables: Dict[str, pd.DataFrame], target: date) -> bool:
    ts = pd.Timestamp(target)
    if "calendar.txt" in tables:
        c = tables["calendar.txt"]
        start = pd.to_datetime(c["start_date"], format="%Y%m%d", errors="coerce")
        end = pd.to_datetime(c["end_date"], format="%Y%m%d", errors="coerce")
        if ((start <= ts) & (end >= ts)).any():
            return True
    if "calendar_dates.txt" in tables:
        cd = tables["calendar_dates.txt"]
        d = pd.to_datetime(cd["date"], format="%Y%m%d", errors="coerce")
        if (d == ts).any():
            return True
    return False


def active_service_ids(tables: Dict[str, pd.DataFrame], target: date) -> set[str]:
    active: set[str] = set()
    ts = pd.Timestamp(target)
    weekday = WEEKDAYS[target.weekday()]

    if "calendar.txt" in tables:
        c = tables["calendar.txt"]
        start = pd.to_datetime(c["start_date"], format="%Y%m%d", errors="coerce")
        end = pd.to_datetime(c["end_date"], format="%Y%m%d", errors="coerce")
        mask = (start <= ts) & (end >= ts) & (c[weekday] == "1")
        active |= set(c.loc[mask, "service_id"])

    if "calendar_dates.txt" in tables:
        cd = tables["calendar_dates.txt"]
        d = pd.to_datetime(cd["date"], format="%Y%m%d", errors="coerce")
        added = cd.loc[(d == ts) & (cd["exception_type"] == "1"), "service_id"]
        removed = cd.loc[(d == ts) & (cd["exception_type"] == "2"), "service_id"]
        active |= set(added)
        active -= set(removed)

    return active

def build_route_edges(
    tables: Dict[str, pd.DataFrame],
    service_date: date,
    time_window_sec: Tuple[int, int],
) -> pd.DataFrame:
    """Return consecutive stop-pair rows for trips active on the date and window."""
    active = active_service_ids(tables, service_date)
    if not active:
        return pd.DataFrame()

    trips = tables["trips.txt"]
    trips = trips[trips["service_id"].isin(active)].copy()
    if trips.empty:
        return pd.DataFrame()

    st = tables["stop_times.txt"].copy()
    st = st[st["trip_id"].isin(trips["trip_id"])].copy()
    st["stop_sequence"] = pd.to_numeric(st["stop_sequence"], errors="coerce")
    st = st.dropna(subset=["stop_sequence"]).sort_values(["trip_id", "stop_sequence"])

    st["arr_sec"] = st["arrival_time"].map(parse_gtfs_time)
    st["dep_sec"] = st["departure_time"].map(parse_gtfs_time)

    grp = st.groupby("trip_id")
    st["next_stop_id"] = grp["stop_id"].shift(-1)
    st["next_arr_sec"] = grp["arr_sec"].shift(-1)

    st = st.dropna(subset=["next_stop_id", "next_arr_sec", "dep_sec"])
    st["runtime"] = st["next_arr_sec"] - st["dep_sec"]
    st = st[(st["runtime"] > 0) & (st["runtime"] < 3 * 3600)]
    st = st[(st["dep_sec"] >= time_window_sec[0]) & (st["dep_sec"] <= time_window_sec[1])]

    st = st.merge(trips[["trip_id", "route_id"]], on="trip_id", how="left")
    return st


def aggregate_route_edges(
    edge_rows: pd.DataFrame,
    stop_to_station: Dict[str, str],
    routes: pd.DataFrame,
) -> pd.DataFrame:
    """Aggregate to median run-time per (from_station, to_station, route)."""
    empty = pd.DataFrame(
        columns=["from_station", "to_station", "route_id", "runtime", "route_type", "route_short_name"]
    )
    if edge_rows.empty:
        return empty

    e = edge_rows.copy()
    e["from_station"] = e["stop_id"].astype(str).map(stop_to_station)
    e["to_station"] = e["next_stop_id"].astype(str).map(stop_to_station)
    e = e.dropna(subset=["from_station", "to_station"])
    e = e[e["from_station"] != e["to_station"]]

    agg = (
        e.groupby(["from_station", "to_station", "route_id"], as_index=False)["runtime"]
        .median()
    )
    rcols = [c for c in ["route_id", "route_type", "route_short_name"] if c in routes.columns]
    agg = agg.merge(routes[rcols].drop_duplicates("route_id"), on="route_id", how="left")
    if "route_short_name" not in agg.columns:
        agg["route_short_name"] = agg["route_id"]
    return agg
