from app.algorithms.routing.bfs_router import bfs_route
from app.algorithms.routing.dijkstra_router import dijkstra_route
from app.algorithms.routing.k_shortest_router import k_shortest_routes
from app.algorithms.routing.min_cost_flow_router import min_cost_flow_route
from app.core.schemas import LightningChannel, LightningGraphData, LightningNode, RoutingWeights


def channel(
    channel_id: str,
    source: str,
    target: str,
    *,
    liquidity: int = 1_000,
    base_fee_msat: int = 100,
    ppm: int = 100,
    success: float = 0.9,
    enabled: bool = True,
) -> LightningChannel:
    return LightningChannel(
        channel_id=channel_id, source=source, target=target, capacity_sat=2_000,
        available_liquidity_sat=liquidity, base_fee_msat=base_fee_msat, fee_rate_ppm=ppm,
        latency_ms=10, historical_success_rate=success, age_days=100, enabled=enabled,
    )


def graph(channels: list[LightningChannel]) -> LightningGraphData:
    return LightningGraphData(
        nodes=[LightningNode(node_id=node) for node in ["a", "b", "c", "d"]],
        channels=channels, source_node_id="a", target_node_id="d",
    )


def test_disconnected_graph_and_insufficient_liquidity_return_rejections() -> None:
    result = bfs_route(graph([channel("ab", "a", "b", liquidity=10)]), 100, RoutingWeights())

    assert not result.feasible
    assert result.rejection_reason == "No liquidity-feasible Lightning path"


def test_direct_route_is_returned_when_feasible() -> None:
    result = bfs_route(graph([channel("ad", "a", "d")]), 100, RoutingWeights())

    assert result.feasible
    assert result.nodes == ["a", "d"]
    assert result.hop_count == 1


def test_min_cost_flow_returns_a_capacity_feasible_aggregate_payment_route() -> None:
    result = min_cost_flow_route(graph([channel("ad", "a", "d")]), 100, RoutingWeights())

    assert result.feasible
    assert result.nodes == ["a", "d"]
    assert result.algorithm == "min_cost_flow"


def test_dijkstra_finds_cost_aware_route_and_k_shortest_returns_alternatives() -> None:
    routes = graph(
        [
            channel("ab", "a", "b", base_fee_msat=100, success=0.99),
            channel("bd", "b", "d", base_fee_msat=100, success=0.99),
            channel("ac", "a", "c", base_fee_msat=900, success=0.7),
            channel("cd", "c", "d", base_fee_msat=900, success=0.7),
        ]
    )
    dijkstra = dijkstra_route(routes, 100, RoutingWeights())
    alternatives = k_shortest_routes(routes, 100, RoutingWeights(), k=5)

    assert dijkstra.feasible
    assert dijkstra.nodes == ["a", "b", "d"]
    assert len(alternatives) == 2
    assert all(route.feasible for route in alternatives)
