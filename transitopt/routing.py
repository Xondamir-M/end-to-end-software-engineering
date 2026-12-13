"""Shortest-path journey planning on the route-aware graph."""
from __future__ import annotations

from typing import Optional

import networkx as nx

SRC = ("__SRC__", "__SRC__")
DST = ("__DST__", "__DST__")


def _min_weight_edge_data(G: nx.MultiDiGraph, u, v) -> Optional[dict]:
    data = G.get_edge_data(u, v)
    if not data:
        return None
    return data[min(data, key=lambda k: data[k]["weight"])]


def shortest_route_aware_journey(
    G: nx.MultiDiGraph,
    origin: str,
    destination: str,
) -> Optional[dict]:
    """Return a dict with cost, transfers, path, and ride_legs, or ``None``."""
    if origin == destination:
        return {
            "cost": 0.0, "transfers": 0, "path": [], "ride_legs": [],
            "origin": origin, "destination": destination,
        }

    stations_in_graph = {st for st, _ in G.nodes()}
    if origin not in stations_in_graph or destination not in stations_in_graph:
        return None

    # Work on a copy so the original graph is never mutated.
    G2 = nx.MultiDiGraph()
    G2.add_nodes_from(G.nodes(data=True))
    G2.add_edges_from(G.edges(keys=True, data=True))
    G2.add_node(SRC, station="__SRC__")
    G2.add_node(DST, station="__DST__")

    for node in G.nodes():
        st = node[0]
        if st == origin:
            G2.add_edge(SRC, node, key=f"start::{node}", weight=0.0, kind="start")
        if st == destination:
            G2.add_edge(node, DST, key=f"end::{node}", weight=0.0, kind="end")

    try:
        path = nx.shortest_path(G2, SRC, DST, weight="weight")
    except nx.NetworkXNoPath:
        return None

    cost = 0.0
    transfers = 0
    ride_legs: list[dict] = []

    for u, v in zip(path, path[1:]):
        ed = _min_weight_edge_data(G2, u, v)
        if ed is None:
            continue
        cost += ed["weight"]
        if ed["kind"] == "transfer":
            transfers += 1
        elif ed["kind"] == "ride":
            ride_legs.append({
                "from": u[0], "to": v[0],
                "route": ed["route"], "runtime": ed["weight"],
            })

    cleaned = [n for n in path if n[0] not in ("__SRC__", "__DST__")]
    return {
        "cost": cost,
        "transfers": transfers,
        "path": cleaned,
        "ride_legs": ride_legs,
        "origin": origin,
        "destination": destination,
    }
