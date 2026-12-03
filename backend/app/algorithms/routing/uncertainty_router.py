"""PayGraph-UP: uncertainty-priced single-path routing.

The original reliability-aware router scored edges with a min-max-normalised blend of fee,
(1 - success) and latency. That cost is not additive along a path ((1-p) does not compose) and its
scale depends on the graph. PayGraph-UP prices uncertainty in satoshis instead:

    w_e(x) = fee_e(x) + kappa(x) * (-ln p_e),     kappa(x) = base_attempt_cost + attempt_ppm * x / 1e6

so a path's weight is its fee plus kappa times -ln(path success probability): the expected cost of
a failed attempt, as LND's attempt cost does. On the real 2023 Lightning graph this needed fewer
attempts than fee-only, hop-count and LND-style routing at near-minimal fees (paper, RQ4).
"""

from math import log
from time import perf_counter

import networkx as nx

from app.algorithms.routing.common import (
    build_liquidity_graph,
    rejected_route,
    route_from_nodes,
    source_target_or_defaults,
)
from app.core.schemas import LightningChannel, LightningGraphData, RouteCandidate, RoutingWeights

BASE_ATTEMPT_COST_SAT = 100.0
ATTEMPT_COST_PPM = 1_000.0
MIN_PROBABILITY = 1e-6


def attempt_cost_sat(payment_amount_sat: int) -> float:
    """kappa(x): LND's default attempt cost (100 sat + 1,000 ppm of the amount)."""
    return BASE_ATTEMPT_COST_SAT + ATTEMPT_COST_PPM * payment_amount_sat / 1_000_000


def channel_success_probability(channel: LightningChannel, payment_amount_sat: int) -> float:
    """Per-hop success: historical reliability, discounted when the amount nears the liquidity."""
    headroom = 1.0 if channel.available_liquidity_sat <= 0 else max(
        0.0, 1.0 - payment_amount_sat / (channel.available_liquidity_sat + 1)
    )
    # Uniform-balance prior on the unused share (Pickhardt et al.), blended with history.
    liquidity_term = 0.5 + 0.5 * headroom
    return max(MIN_PROBABILITY, channel.historical_success_rate * liquidity_term)


def uncertainty_priced_route(
    graph_data: LightningGraphData,
    payment_amount_sat: int,
    weights: RoutingWeights | None = None,
    source_node_id: str | None = None,
    target_node_id: str | None = None,
    algorithm_name: str = "paygraph_up",
) -> RouteCandidate:
    """Dijkstra on fee + kappa * (-ln p), both in satoshis."""
    started_at = perf_counter()
    source, target = source_target_or_defaults(graph_data, source_node_id, target_node_id)
    graph = build_liquidity_graph(graph_data, payment_amount_sat, weights or RoutingWeights())
    kappa = attempt_cost_sat(payment_amount_sat)
    for _, _, edge in graph.edges(data=True):
        p = channel_success_probability(edge["channel"], payment_amount_sat)
        edge["up_cost"] = edge["fee_sat"] + kappa * -log(p)
    try:
        path = nx.dijkstra_path(graph, source, target, weight="up_cost")
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return rejected_route(algorithm_name, started_at, "No liquidity-feasible Lightning path")
    # total_route_score stays the shared normalized score (as for every router) so routes from
    # different algorithms remain comparable; the satoshi cost only chooses the path.
    return route_from_nodes(graph, path, payment_amount_sat, algorithm_name, started_at)
