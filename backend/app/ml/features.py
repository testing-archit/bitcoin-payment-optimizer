"""Leak-free route-level feature definitions shared by synthetic data and predictions."""

from collections.abc import Mapping

import pandas as pd

from app.core.schemas import LightningGraphData, RouteCandidate


FEATURE_NAMES = [
    "payment_amount_sat",
    "hop_count",
    "total_routing_fee_sat",
    "mean_channel_liquidity_sat",
    "minimum_channel_liquidity_sat",
    "liquidity_to_payment_ratio",
    "average_node_degree",
    "average_node_centrality",
    "average_channel_age_days",
    "minimum_channel_age_days",
    "previous_failure_rate",
    "mean_channel_success_rate",
    "total_latency_ms",
    "congestion_indicator",
]
LABEL_NAME = "route_succeeded"


def build_feature_frame(rows: pd.DataFrame | list[Mapping[str, float]]) -> pd.DataFrame:
    """Select only documented pre-outcome features and reject incomplete input explicitly."""
    frame = rows.copy() if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows)
    missing = sorted(set(FEATURE_NAMES) - set(frame.columns))
    if missing:
        raise ValueError(f"Missing route features: {', '.join(missing)}")
    return frame[FEATURE_NAMES].astype(float)


def route_features(
    route: RouteCandidate,
    graph: LightningGraphData,
    payment_amount_sat: int,
    congestion_indicator: float = 1.0,
) -> dict[str, float]:
    """Derive prediction inputs from a candidate route without accessing an outcome label."""
    channels_by_id = {channel.channel_id: channel for channel in graph.channels}
    nodes_by_id = {node.node_id: node for node in graph.nodes}
    channels = [channels_by_id[channel_id] for channel_id in route.channel_ids if channel_id in channels_by_id]
    route_nodes = [nodes_by_id[node_id] for node_id in route.nodes if node_id in nodes_by_id]
    if not channels:
        raise ValueError("Cannot generate ML features for a route without known channels")
    mean_success = sum(channel.historical_success_rate for channel in channels) / len(channels)
    return {
        "payment_amount_sat": float(payment_amount_sat),
        "hop_count": float(route.hop_count),
        "total_routing_fee_sat": float(route.routing_fee_sat),
        "mean_channel_liquidity_sat": sum(channel.available_liquidity_sat for channel in channels)
        / len(channels),
        "minimum_channel_liquidity_sat": float(min(channel.available_liquidity_sat for channel in channels)),
        "liquidity_to_payment_ratio": min(channel.available_liquidity_sat for channel in channels)
        / max(payment_amount_sat, 1),
        "average_node_degree": sum(node.degree for node in route_nodes) / max(len(route_nodes), 1),
        "average_node_centrality": sum((node.centrality or 0) for node in route_nodes)
        / max(len(route_nodes), 1),
        "average_channel_age_days": sum(channel.age_days for channel in channels) / len(channels),
        "minimum_channel_age_days": float(min(channel.age_days for channel in channels)),
        "previous_failure_rate": 1 - mean_success,
        "mean_channel_success_rate": mean_success,
        "total_latency_ms": float(route.latency_ms),
        "congestion_indicator": congestion_indicator,
    }
