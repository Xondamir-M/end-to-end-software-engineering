"""Network graph construction."""
from __future__ import annotations

import networkx as nx
import pandas as pd


def build_station_graph(agg_edges: pd.DataFrame) -> nx.DiGraph:
    """Station-level DiGraph; edge weight = median scheduled run-time in seconds."""
    G = nx.DiGraph()
    if agg_edges.empty:
        return G
    edges = (
        agg_edges.groupby(["from_station", "to_station"])["runtime"]
        .median()
        .reset_index()
    )
    for _, row in edges.iterrows():
        u, v, w = row["from_station"], row["to_station"], float(row["runtime"])
        if u == v or w <= 0:
            continue
        if G.has_edge(u, v):
            G[u][v]["weight"] = min(G[u][v]["weight"], w)
        else:
            G.add_edge(u, v, weight=w)
    return G


def build_route_aware_graph(
    agg_edges: pd.DataFrame,
    transfer_penalty_sec: float,
) -> nx.MultiDiGraph:
    """Route-aware graph.

    Nodes are ``(station_id, route_id)`` tuples. Ride edges keep the same route,
    transfer edges connect two different routes at the same station and cost
    ``transfer_penalty_sec``.
    """
    G = nx.MultiDiGraph()
    if agg_edges.empty:
        return G

    for _, row in agg_edges.iterrows():
        w = float(row["runtime"])
        if w <= 0:
            continue
        u = (row["from_station"], row["route_id"])
        v = (row["to_station"], row["route_id"])
        rt = row.get("route_type")
        G.add_node(u, station=row["from_station"], route=row["route_id"], route_type=rt)
        G.add_node(v, station=row["to_station"], route=row["route_id"], route_type=rt)
        G.add_edge(
            u, v,
            key=f"ride::{row['route_id']}",
            weight=w, kind="ride", route=row["route_id"],
        )

    routes_at: dict[str, set[str]] = {}
    for (st, rt) in G.nodes():
        routes_at.setdefault(st, set()).add(rt)

    for station, routes in routes_at.items():
        rlist = sorted(routes)
        for i, r1 in enumerate(rlist):
            for r2 in rlist[i + 1:]:
                G.add_edge(
                    (station, r1), (station, r2),
                    key=f"xfer::{r1}::{r2}",
                    weight=float(transfer_penalty_sec), kind="transfer",
                )
                G.add_edge(
                    (station, r2), (station, r1),
                    key=f"xfer::{r2}::{r1}",
                    weight=float(transfer_penalty_sec), kind="transfer",
                )
    return G
