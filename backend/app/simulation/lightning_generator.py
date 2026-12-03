"""NetworkX-backed generator for synthetic directed Lightning channel graphs."""

from dataclasses import dataclass

import networkx as nx
import numpy as np

from app.core.schemas import LightningChannel, LightningGraphData, LightningNode


@dataclass(frozen=True)
class LightningGenerationConfig:
    """Topology and economic parameters for a simulated Lightning graph."""

    number_of_nodes: int
    average_degree: int
    payment_amount_sat: int
    liquidity_level: str = "high"
    reliability: float = 0.9
    topology_type: str = "small_world"


def _connected_topology(config: LightningGenerationConfig, seed: int) -> nx.Graph:
    """Create a connected undirected topology before emitting directional channels."""
    nodes = config.number_of_nodes
    if nodes < 2:
        raise ValueError("Lightning graph needs at least two nodes")
    if nodes == 2:
        return nx.path_graph(2)
    if config.topology_type == "scale_free":
        topology = nx.barabasi_albert_graph(nodes, max(1, config.average_degree // 2), seed=seed)
    elif config.topology_type == "random":
        probability = min(1.0, max(0.1, config.average_degree / max(nodes - 1, 1)))
        topology = nx.gnp_random_graph(nodes, probability, seed=seed)
    else:
        neighbor_count = min(nodes - 1, max(2, config.average_degree))
        if neighbor_count % 2:
            neighbor_count -= 1
        topology = nx.watts_strogatz_graph(nodes, max(2, neighbor_count), 0.22, seed=seed)
    for index in range(nodes - 1):
        topology.add_edge(index, index + 1)
    return topology


def generate_lightning_graph(
    config: LightningGenerationConfig,
    rng: np.random.Generator,
) -> LightningGraphData:
    """Generate a usable graph with channel capacities, directional liquidity, and health data."""
    topology = _connected_topology(config, int(rng.integers(0, 2**31 - 1)))
    centrality = nx.degree_centrality(topology)
    liquidity_ratio_range = {
        "low": (0.35, 1.25),
        "medium": (0.8, 3.0),
        "high": (1.7, 8.0),
    }.get(config.liquidity_level, (1.7, 8.0))
    nodes = [
        LightningNode(
            node_id=f"node-{node_id}",
            alias=f"SimNode {node_id}",
            degree=int(topology.degree[node_id]),
            centrality=round(float(centrality[node_id]), 4),
            reliability_score=round(float(np.clip(rng.normal(config.reliability, 0.05), 0.1, 0.999)), 3),
        )
        for node_id in topology.nodes
    ]
    channels: list[LightningChannel] = []
    for source, target in topology.edges:
        capacity = int(
            max(
                config.payment_amount_sat * 1.2,
                rng.lognormal(np.log(max(config.payment_amount_sat * 8, 50_000)), 0.7),
            )
        )
        for channel_source, channel_target in ((source, target), (target, source)):
            liquidity = int(
                min(
                    capacity,
                    capacity * rng.uniform(*liquidity_ratio_range) / liquidity_ratio_range[1],
                )
            )
            channels.append(
                LightningChannel(
                    channel_id=f"ch-{source}-{target}-{channel_source}-{channel_target}",
                    source=f"node-{channel_source}",
                    target=f"node-{channel_target}",
                    capacity_sat=capacity,
                    available_liquidity_sat=max(0, liquidity),
                    base_fee_msat=int(rng.integers(100, 2_000)),
                    fee_rate_ppm=int(rng.integers(50, 1_000)),
                    latency_ms=round(float(rng.uniform(8, 140)), 2),
                    historical_success_rate=round(
                        float(np.clip(rng.normal(config.reliability, 0.07), 0.05, 0.999)), 3
                    ),
                    age_days=int(rng.integers(3, 2_000)),
                    enabled=bool(rng.random() > 0.025),
                )
            )
    return LightningGraphData(
        nodes=nodes,
        channels=channels,
        source_node_id="node-0",
        target_node_id=f"node-{config.number_of_nodes - 1}",
    )
