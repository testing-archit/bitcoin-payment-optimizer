"""Normalized-cost Dijkstra route search."""

from time import perf_counter

import networkx as nx

from app.algorithms.routing.common import (
    build_liquidity_graph,
    rejected_route,
    route_from_nodes,
    source_target_or_defaults,
)
from app.core.schemas import LightningGraphData, RouteCandidate, RoutingWeights


def dijkstra_route(
    graph_data: LightningGraphData,
    payment_amount_sat: int,
    weights: RoutingWeights,
    source_node_id: str | None = None,
    target_node_id: str | None = None,
    algorithm_name: str = "dijkstra",
) -> RouteCandidate:
    """Find the lowest non-negative normalized edge-score route."""
    started_at = perf_counter()
    source, target = source_target_or_defaults(graph_data, source_node_id, target_node_id)
    graph = build_liquidity_graph(graph_data, payment_amount_sat, weights)
    try:
        path = nx.dijkstra_path(graph, source, target, weight="score")
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return rejected_route(algorithm_name, started_at, "No liquidity-feasible Lightning path")
    return route_from_nodes(graph, path, payment_amount_sat, algorithm_name, started_at)
