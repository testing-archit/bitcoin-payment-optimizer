"""Capacity-aware minimum-cost flow simplification for one simulated payment unit."""

from time import perf_counter

import networkx as nx

from app.algorithms.routing.common import (
    build_liquidity_graph,
    rejected_route,
    route_from_nodes,
    source_target_or_defaults,
)
from app.core.schemas import LightningGraphData, RouteCandidate, RoutingWeights


def min_cost_flow_route(
    graph_data: LightningGraphData,
    payment_amount_sat: int,
    weights: RoutingWeights,
    source_node_id: str | None = None,
    target_node_id: str | None = None,
) -> RouteCandidate:
    """Solve a capacity-aware flow for a single aggregate payment unit.

    Each eligible channel has capacity one only after proving it can carry the full requested
    amount. This keeps the MVP tractable and avoids per-satoshi flow expansion; it does not
    model multi-part payments. The resulting one-unit flow is reconstructed as a route.
    """
    started_at = perf_counter()
    source, target = source_target_or_defaults(graph_data, source_node_id, target_node_id)
    graph = build_liquidity_graph(graph_data, payment_amount_sat, weights)
    if source not in graph or target not in graph:
        return rejected_route("min_cost_flow", started_at, "Source or target node is unavailable")
    flow_graph = nx.DiGraph()
    for node in graph.nodes:
        flow_graph.add_node(node, demand=-1 if node == source else 1 if node == target else 0)
    for source_node, target_node, edge in graph.edges(data=True):
        flow_graph.add_edge(
            source_node,
            target_node,
            capacity=1,
            weight=max(1, round(edge["score"] * 1_000_000)),
        )
    try:
        flow = nx.min_cost_flow(flow_graph)
    except (nx.NetworkXError, nx.NetworkXUnfeasible):
        return rejected_route("min_cost_flow", started_at, "No liquidity-feasible flow")
    path = [source]
    current = source
    while current != target:
        next_nodes = [node for node, value in flow[current].items() if value > 0]
        if len(next_nodes) != 1:
            return rejected_route("min_cost_flow", started_at, "Unable to reconstruct flow path")
        current = next_nodes[0]
        path.append(current)
    return route_from_nodes(graph, path, payment_amount_sat, "min_cost_flow", started_at)
