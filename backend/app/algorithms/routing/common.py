"""Graph construction, normalized edge scoring, and route metric helpers."""

from collections.abc import Sequence
from time import perf_counter

import networkx as nx
import numpy as np

from app.core.schemas import LightningChannel, LightningGraphData, RouteCandidate, RoutingWeights


def routing_fee_sat(channel: LightningChannel, payment_amount_sat: int) -> float:
    """Calculate a simulated directional Lightning routing fee in satoshis."""
    return channel.base_fee_msat / 1_000 + payment_amount_sat * channel.fee_rate_ppm / 1_000_000


def build_liquidity_graph(
    graph_data: LightningGraphData,
    payment_amount_sat: int,
    weights: RoutingWeights,
) -> nx.DiGraph:
    """Build a directed graph while removing disabled or liquidity-infeasible channels.

    Edge costs normalize fee, historical risk, and latency over channels feasible in this
    specific payment scenario. This avoids directly adding incompatible raw units.
    """
    graph = nx.DiGraph()
    graph.add_nodes_from(node.node_id for node in graph_data.nodes)
    feasible_channels = [
        channel
        for channel in graph_data.channels
        if channel.enabled and channel.available_liquidity_sat >= payment_amount_sat
    ]
    if not feasible_channels:
        return graph
    fees = [routing_fee_sat(channel, payment_amount_sat) for channel in feasible_channels]
    risks = [1 - channel.historical_success_rate for channel in feasible_channels]
    latencies = [channel.latency_ms for channel in feasible_channels]

    def normalized(value: float, values: list[float]) -> float:
        minimum, maximum = min(values), max(values)
        return 0.0 if maximum == minimum else (value - minimum) / (maximum - minimum)

    for channel, fee, risk, latency in zip(feasible_channels, fees, risks, latencies, strict=True):
        score = (
            weights.fee_component * normalized(fee, fees)
            + weights.lambda_risk * normalized(risk, risks)
            + weights.mu_latency * normalized(latency, latencies)
        )
        existing = graph.get_edge_data(channel.source, channel.target)
        if existing is None or score < existing["score"]:
            graph.add_edge(
                channel.source,
                channel.target,
                channel=channel,
                fee_sat=fee,
                score=max(0.0, score),
            )
    return graph


def fallback_route_success_probability(
    channels: Sequence[LightningChannel], payment_amount_sat: int,
) -> float:
    """Return deterministic pre-ML reliability estimate from simulated channel attributes."""
    if not channels:
        return 0.0
    historical_component = float(np.prod([channel.historical_success_rate for channel in channels]))
    liquidity_ratio = min(channel.available_liquidity_sat for channel in channels) / payment_amount_sat
    liquidity_component = min(1.0, 0.65 + 0.18 * min(liquidity_ratio, 2.0))
    latency_component = max(0.75, 1 - sum(channel.latency_ms for channel in channels) / 20_000)
    return round(float(np.clip(historical_component * liquidity_component * latency_component, 0.01, 0.999)), 4)


def route_from_nodes(
    graph: nx.DiGraph,
    nodes: list[str],
    payment_amount_sat: int,
    algorithm: str,
    started_at: float,
) -> RouteCandidate:
    """Convert a graph path into a portable candidate with fully calculated route metrics."""
    if len(nodes) < 2:
        return rejected_route(algorithm, started_at, "Source and target must differ")
    edges = [graph.get_edge_data(source, target) for source, target in zip(nodes, nodes[1:])]
    if any(edge is None for edge in edges):
        return rejected_route(algorithm, started_at, "Path contains unavailable channel")
    channels = [edge["channel"] for edge in edges]
    success_probability = fallback_route_success_probability(channels, payment_amount_sat)
    return RouteCandidate(
        nodes=nodes,
        channel_ids=[channel.channel_id for channel in channels],
        hop_count=len(channels),
        routing_fee_sat=round(sum(edge["fee_sat"] for edge in edges), 4),
        latency_ms=round(sum(channel.latency_ms for channel in channels), 2),
        minimum_liquidity_sat=min(channel.available_liquidity_sat for channel in channels),
        predicted_success_probability=success_probability,
        failure_risk=round(1 - success_probability, 4),
        total_route_score=round(sum(edge["score"] for edge in edges), 6),
        feasible=True,
        algorithm=algorithm,
        runtime_ms=round((perf_counter() - started_at) * 1_000, 3),
    )


def rejected_route(algorithm: str, started_at: float, reason: str) -> RouteCandidate:
    """Build an explicit infeasible route result instead of raising opaque graph errors."""
    return RouteCandidate(
        feasible=False,
        rejection_reason=reason,
        algorithm=algorithm,
        runtime_ms=round((perf_counter() - started_at) * 1_000, 3),
    )


def source_target_or_defaults(
    graph_data: LightningGraphData,
    source_node_id: str | None,
    target_node_id: str | None,
) -> tuple[str, str]:
    return source_node_id or graph_data.source_node_id, target_node_id or graph_data.target_node_id
