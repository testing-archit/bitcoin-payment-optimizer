"""Bounded K-shortest simple-path routing using NetworkX's Yen implementation."""

from itertools import islice
from time import perf_counter

import networkx as nx

from app.algorithms.routing.common import (
    build_liquidity_graph,
    rejected_route,
    route_from_nodes,
    source_target_or_defaults,
)
from app.core.schemas import LightningGraphData, RouteCandidate, RoutingWeights


def k_shortest_routes(
    graph_data: LightningGraphData,
    payment_amount_sat: int,
    weights: RoutingWeights,
    *,
    k: int = 5,
    source_node_id: str | None = None,
    target_node_id: str | None = None,
) -> list[RouteCandidate]:
    """Generate up to `k` lowest normalized-score simple feasible paths."""
    started_at = perf_counter()
    if k < 1:
        return [rejected_route("k_shortest", started_at, "k must be at least 1")]
    source, target = source_target_or_defaults(graph_data, source_node_id, target_node_id)
    graph = build_liquidity_graph(graph_data, payment_amount_sat, weights)
    try:
        paths = list(islice(nx.shortest_simple_paths(graph, source, target, weight="score"), k))
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return [rejected_route("k_shortest", started_at, "No liquidity-feasible Lightning path")]
    return [
        route_from_nodes(graph, path, payment_amount_sat, f"k_shortest:{index}", started_at)
        for index, path in enumerate(paths, start=1)
    ]
