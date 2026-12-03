"""Generate complete simulated on-chain and Lightning payment strategy candidates."""

from pathlib import Path

from app.algorithms.fees.estimator import (
    confirmation_probability,
    estimate_dynamic_fee,
    expected_confirmation_blocks,
)
from app.algorithms.routing.bfs_router import bfs_route
from app.algorithms.routing.dijkstra_router import dijkstra_route
from app.algorithms.routing.k_shortest_router import k_shortest_routes
from app.algorithms.routing.multipart_router import multipart_route
from app.algorithms.routing.uncertainty_router import uncertainty_priced_route
from app.algorithms.fees.size_model import estimate_vbytes
from app.algorithms.utxo.branch_and_bound import branch_and_bound_select
from app.algorithms.utxo.greedy import greedy_select
from app.algorithms.utxo.waste_aware import waste_aware_select
from app.algorithms.utxo.weighted_optimizer import weighted_select
from app.core.schemas import (
    PaymentRail,
    PaymentRequest,
    PaymentStrategy,
    PreferredMode,
    RoutingWeights,
    Scenario,
    UTXOSelectionResult,
)
from app.ml.features import route_features
from app.ml.predict import predict_success_probability


def _onchain_strategy(
    *,
    name: str,
    selection: UTXOSelectionResult,
    payment: PaymentRequest,
    scenario: Scenario,
    fee_rate_sat_vb: float,
) -> PaymentStrategy:
    if not selection.feasible:
        return PaymentStrategy(
            name=name,
            payment_rail=PaymentRail.ONCHAIN,
            estimated_fee_sat=0,
            estimated_latency=0,
            success_probability=0,
            failure_risk=1,
            privacy_risk=1,
            feasible=False,
            rejection_reasons=[selection.termination_reason or "No fee-covered UTXO selection"],
            explanation="Rejected because the simulated wallet could not cover the payment and fee.",
        )
    probability = confirmation_probability(
        fee_rate_sat_vb=fee_rate_sat_vb,
        mempool_state=scenario.mempool_state,
        transaction_vbytes=selection.estimated_vbytes,
        target_confirmation_blocks=payment.target_confirmation_blocks,
    )
    expected_blocks = expected_confirmation_blocks(fee_rate_sat_vb, scenario.mempool_state)
    return PaymentStrategy(
        name=name,
        payment_rail=PaymentRail.ONCHAIN,
        selected_utxos=selection.selected_utxos,
        fee_rate_sat_vb=fee_rate_sat_vb,
        estimated_fee_sat=selection.estimated_fee_sat,
        estimated_latency=round(expected_blocks * 600_000, 2),
        success_probability=probability,
        failure_risk=round(1 - probability, 4),
        privacy_risk=selection.privacy_risk,
        feasible=True,
        explanation=(
            f"Simulated {selection.algorithm} UTXO selection uses {len(selection.selected_utxos)} inputs. "
            "Confirmation probability and latency are simulated from the scenario mempool model."
        ),
    )


def generate_onchain_strategies(payment: PaymentRequest, scenario: Scenario) -> list[PaymentStrategy]:
    """Combine selection baselines with economical, standard, and urgent dynamic fee choices.

    Sizes account for the recipient's script type (a Taproot payment output is 12 vB larger
    than P2WPKH, as measured on the test network)."""
    recipient = payment.recipient_script_type
    typical_vbytes = estimate_vbytes(scenario.wallet_utxos[:1] or [], 2, recipient_script_type=recipient) if scenario.wallet_utxos else 141
    economical_fee = estimate_dynamic_fee(
        scenario.mempool_state, typical_vbytes, "low", min(144, payment.target_confirmation_blocks + 4)
    )
    standard_fee = estimate_dynamic_fee(
        scenario.mempool_state, typical_vbytes, payment.urgency, payment.target_confirmation_blocks
    )
    urgent_fee = estimate_dynamic_fee(scenario.mempool_state, typical_vbytes, "urgent", 1)
    economical_selection = greedy_select(
        scenario.wallet_utxos, payment.amount_sat or 0, economical_fee.recommended_fee_rate_sat_vb, "smallest_sufficient",
        recipient_script_type=recipient,
    )
    balanced_selection = branch_and_bound_select(
        scenario.wallet_utxos, payment.amount_sat or 0, standard_fee.recommended_fee_rate_sat_vb,
        recipient_script_type=recipient,
    )
    urgent_selection = weighted_select(
        scenario.wallet_utxos, payment.amount_sat or 0, urgent_fee.recommended_fee_rate_sat_vb,
        recipient_script_type=recipient,
    )
    waste_aware_selection = waste_aware_select(
        scenario.wallet_utxos, payment.amount_sat or 0, standard_fee.recommended_fee_rate_sat_vb,
        recipient_script_type=recipient, seed=scenario.random_seed or 0,
    )
    return [
        _onchain_strategy(
            name="On-chain economical Greedy",
            selection=economical_selection,
            payment=payment,
            scenario=scenario,
            fee_rate_sat_vb=economical_fee.recommended_fee_rate_sat_vb,
        ),
        _onchain_strategy(
            name="On-chain balanced Branch-and-Bound",
            selection=balanced_selection,
            payment=payment,
            scenario=scenario,
            fee_rate_sat_vb=standard_fee.recommended_fee_rate_sat_vb,
        ),
        _onchain_strategy(
            name="On-chain urgent Weighted Optimizer",
            selection=urgent_selection,
            payment=payment,
            scenario=scenario,
            fee_rate_sat_vb=urgent_fee.recommended_fee_rate_sat_vb,
        ),
        _onchain_strategy(
            name="On-chain waste-aware (privacy-preserving)",
            selection=waste_aware_selection,
            payment=payment,
            scenario=scenario,
            fee_rate_sat_vb=standard_fee.recommended_fee_rate_sat_vb,
        ),
    ]


def _lightning_privacy_risk(route, scenario: Scenario) -> float:
    centrality_by_node = {node.node_id: node.centrality or 0.0 for node in scenario.lightning_graph.nodes}
    mean_centrality = sum(centrality_by_node.get(node_id, 0) for node_id in route.nodes) / max(
        len(route.nodes), 1
    )
    return round(
        min(1.0, 0.06 + 0.05 * route.hop_count + 0.01 * len(route.nodes) + 0.1 * mean_centrality),
        4,
    )


def _lightning_strategy(
    name: str,
    route,
    payment: PaymentRequest,
    scenario: Scenario,
    model_artifact_path: Path | None,
) -> PaymentStrategy:
    if not route.feasible:
        return PaymentStrategy(
            name=name,
            payment_rail=PaymentRail.LIGHTNING,
            estimated_fee_sat=0,
            estimated_latency=0,
            success_probability=0,
            failure_risk=1,
            privacy_risk=1,
            route=route,
            feasible=False,
            rejection_reasons=[route.rejection_reason or "No feasible Lightning route"],
            explanation="Rejected because enabled channels with sufficient simulated liquidity form no route.",
        )
    model_label = "deterministic simulated channel-reliability fallback"
    success_probability = route.predicted_success_probability
    if model_artifact_path is not None:
        try:
            features = route_features(
                route,
                scenario.lightning_graph,
                payment.amount_sat or 0,
                congestion_indicator={"low": 0.0, "medium": 1.0, "high": 2.0}[
                    scenario.mempool_state.congestion_level
                ],
            )
            success_probability = round(predict_success_probability(model_artifact_path, features), 4)
            model_label = "synthetic-data ML prediction"
        except (FileNotFoundError, ValueError):
            model_label = "deterministic simulated fallback after unavailable ML artifact"
    route.predicted_success_probability = success_probability
    route.failure_risk = round(1 - success_probability, 4)
    return PaymentStrategy(
        name=name,
        payment_rail=PaymentRail.LIGHTNING,
        route=route,
        estimated_fee_sat=route.routing_fee_sat,
        estimated_latency=route.latency_ms,
        success_probability=success_probability,
        failure_risk=round(1 - success_probability, 4),
        privacy_risk=_lightning_privacy_risk(route, scenario),
        feasible=True,
        explanation=(
            f"Route generated by {route.algorithm}; success is a {model_label}, not a causal "
            "or live-network guarantee."
        ),
    )


def generate_lightning_strategies(
    payment: PaymentRequest,
    scenario: Scenario,
    model_artifact_path: Path | None = None,
) -> list[PaymentStrategy]:
    """Generate diverse feasible routing decisions, discarding exact route duplicates."""
    amount = payment.amount_sat or 0
    shared = (scenario.lightning_graph, amount)
    routes = [
        # proposed routers first: when two routers find the same path, it keeps the first name
        ("Lightning PayGraph-UP (uncertainty-priced)", uncertainty_priced_route(*shared)),
        ("Lightning multi-part payment (min-cost flow)", multipart_route(*shared)),
        ("Lightning cheapest Dijkstra", dijkstra_route(*shared, RoutingWeights())),
        ("Lightning lowest-hop BFS baseline", bfs_route(*shared, RoutingWeights())),
    ]
    routes.extend(
        (f"Lightning K-shortest alternative {index}", route)
        for index, route in enumerate(k_shortest_routes(*shared, RoutingWeights(), k=5), start=1)
    )
    seen_routes: set[tuple[str, ...]] = set()
    strategies: list[PaymentStrategy] = []
    for name, route in routes:
        signature = tuple(route.channel_ids)
        if route.feasible and signature in seen_routes:
            continue
        if route.feasible:
            seen_routes.add(signature)
        strategies.append(_lightning_strategy(name, route, payment, scenario, model_artifact_path))
    return strategies


def generate_strategies(
    payment: PaymentRequest,
    scenario: Scenario,
    model_artifact_path: Path | None = None,
) -> list[PaymentStrategy]:
    """Respect the requested rail preference while keeping auto mode fully comparative."""
    strategies: list[PaymentStrategy] = []
    if payment.preferred_mode in {PreferredMode.AUTO, PreferredMode.ONCHAIN}:
        strategies.extend(generate_onchain_strategies(payment, scenario))
    if payment.preferred_mode in {PreferredMode.AUTO, PreferredMode.LIGHTNING}:
        strategies.extend(generate_lightning_strategies(payment, scenario, model_artifact_path))
    return strategies
