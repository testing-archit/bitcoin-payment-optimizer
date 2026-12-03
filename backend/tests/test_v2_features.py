"""Features added after the real-data evaluation (paper, Section VII)."""

import numpy as np
from fastapi.testclient import TestClient

from app.algorithms.fees.estimator import estimate_recent_window_fee
from app.algorithms.routing.dijkstra_router import dijkstra_route
from app.algorithms.routing.multipart_router import multipart_route
from app.algorithms.routing.uncertainty_router import uncertainty_priced_route
from app.algorithms.utxo import core_suite
from app.algorithms.utxo.waste_aware import selection_waste, waste_aware_select
from app.core.schemas import (
    LightningChannel,
    LightningGraphData,
    LightningNode,
    PaymentRequest,
    RoutingWeights,
    ScenarioGenerationRequest,
    UTXO,
)
from app.main import app
from app.services.consolidation import advise_consolidation
from app.services.strategy_generator import generate_strategies
from app.simulation.scenario_generator import generate_scenario
from app.simulation.wallet_generator import WalletGenerationConfig, generate_wallet


def coin(value: int, index: int) -> UTXO:
    return UTXO(txid=f"tx-{index}", output_index=0, value_sat=value, confirmations=10, script_type="p2wpkh",
                cluster_id=f"c-{index}", age_blocks=100, privacy_score=0.8)


# --- waste-aware selection -------------------------------------------------------------------
def test_waste_aware_never_wastes_more_than_core_on_the_same_wallet():
    for seed in range(15):
        wallet = generate_wallet(WalletGenerationConfig(40, 4_000_000), np.random.default_rng(seed))
        wallet = [u.model_copy(update={"spendable": True}) for u in wallet]
        for rate in (2.0, 25.0):
            ours = waste_aware_select(wallet, 300_000, rate, change_privacy_cost_sat=0, seed=seed)
            _, core = core_suite.select_all(wallet, 300_000, rate, np.random.default_rng(seed))
            core_waste = selection_waste([c.utxo for c in core.coins], 300_000, rate)
            assert ours.feasible
            assert ours.waste_sat <= core_waste + 1e-6


def test_waste_aware_prefers_a_changeless_exact_match():
    # 100,000 + 110 vB * 10 sat/vB = 101,100: the 101,150 coin is an exact match (50 sat excess)
    wallet = [coin(101_150, 1), coin(500_000, 2), coin(300_000, 3)]
    result = waste_aware_select(wallet, 100_000, 10.0)
    assert result.feasible and result.change_sat == 0
    assert [u.txid for u in result.selected_utxos] == ["tx-1"]


def test_waste_aware_consolidates_more_inputs_when_fees_are_low():
    wallet = generate_wallet(WalletGenerationConfig(40, 4_000_000), np.random.default_rng(1))
    wallet = [u.model_copy(update={"spendable": True}) for u in wallet]
    cheap = waste_aware_select(wallet, 300_000, 1.0)
    dear = waste_aware_select(wallet, 300_000, 60.0)
    assert len(cheap.selected_utxos) > len(dear.selected_utxos)


# --- routing -------------------------------------------------------------------------------
def two_path_graph(liquidity: int) -> LightningGraphData:
    nodes = [LightningNode(node_id=n, alias=n) for n in ["S", "A", "B", "T"]]

    def ch(cid, a, b, liq, ppm=100, hist=0.95):
        return LightningChannel(channel_id=cid, source=a, target=b, capacity_sat=2 * liq, available_liquidity_sat=liq,
                                base_fee_msat=1_000, fee_rate_ppm=ppm, latency_ms=50, historical_success_rate=hist, age_days=100)

    return LightningGraphData(nodes=nodes, channels=[ch("sa", "S", "A", liquidity), ch("at", "A", "T", liquidity),
                                                     ch("sb", "S", "B", liquidity), ch("bt", "B", "T", liquidity)],
                              source_node_id="S", target_node_id="T")


def test_multipart_payment_succeeds_where_no_single_path_can():
    graph = two_path_graph(60_000)
    assert not dijkstra_route(graph, 100_000, RoutingWeights()).feasible
    route = multipart_route(graph, 100_000)
    assert route.feasible and len(route.parts) == 2
    assert sum(p.amount_sat for p in route.parts) == 100_000
    assert all(p.amount_sat <= 60_000 for p in route.parts)


def test_multipart_payment_fails_when_total_liquidity_is_short():
    route = multipart_route(two_path_graph(40_000), 100_000)
    assert not route.feasible


def test_uncertainty_router_trades_a_little_fee_for_reliability():
    graph = two_path_graph(500_000)
    graph.channels[0] = graph.channels[0].model_copy(update={"fee_rate_ppm": 10, "historical_success_rate": 0.40})
    graph.channels[1] = graph.channels[1].model_copy(update={"fee_rate_ppm": 10, "historical_success_rate": 0.40})
    cheapest = dijkstra_route(graph, 100_000, RoutingWeights(fee_component=1.0, lambda_risk=0.0, mu_latency=0.0))
    up = uncertainty_priced_route(graph, 100_000)
    assert cheapest.nodes == ["S", "A", "T"]
    assert up.nodes == ["S", "B", "T"]


# --- fees and consolidation ------------------------------------------------------------------
def test_recent_window_fee_is_the_quantile_of_window_minima():
    rates = [10.0] * 70 + [50.0, 2.0]
    # 3-block windows ending in the last blocks contain the 2 sat/vB block
    assert estimate_recent_window_fee(rates, 1, 0.5) == 10.0
    assert estimate_recent_window_fee(rates, 3, 0.01) < 10.0


def test_consolidation_advice_triggers_only_when_fees_are_low():
    wallet = [coin(20_000 + i, i) for i in range(40)]
    history = list(np.linspace(5, 50, 200))
    no = advise_consolidation(wallet, 30.0, history)
    yes = advise_consolidation(wallet, 2.0, history)
    assert not no.should_consolidate and yes.should_consolidate
    assert len(yes.coins_to_sweep) == 30
    assert yes.cost_now_sat < yes.cost_later_median_sat


# --- integration ---------------------------------------------------------------------------
def test_strategies_include_the_new_components_and_respect_recipient_script():
    scenario = generate_scenario(ScenarioGenerationRequest(preset="low_congestion_high_liquidity", random_seed=7))
    names = {s.name for s in generate_strategies(scenario.payment_request, scenario)}
    assert "On-chain waste-aware (privacy-preserving)" in names
    assert "Lightning PayGraph-UP (uncertainty-priced)" in names
    # a single-part MPP route duplicates PayGraph-UP's path and is dropped; multi-part routes stay
    taproot = PaymentRequest(amount_sat=scenario.payment_request.amount_sat, recipient_script_type="p2tr", preferred_mode="onchain")
    p2wpkh = taproot.model_copy(update={"recipient_script_type": "p2wpkh"})
    fee_tr = sum(s.estimated_fee_sat for s in generate_strategies(taproot, scenario) if s.feasible)
    fee_wp = sum(s.estimated_fee_sat for s in generate_strategies(p2wpkh, scenario) if s.feasible)
    assert fee_tr > fee_wp


def test_new_endpoints():
    client = TestClient(app)
    r = client.post("/api/fees/recent-window", json={"recent_inclusion_rates": [5, 6, 7, 8, 9], "target_confirmation_blocks": 1})
    assert r.status_code == 200 and r.json()["recommended_fee_rate_sat_vb"] > 0
    wallet = [coin(20_000 + i, i).model_dump() for i in range(40)]
    r = client.post("/api/utxo/consolidation-advice", json={"utxos": wallet, "current_fee_rate": 2, "fee_rate_history": list(range(5, 60))})
    assert r.status_code == 200 and r.json()["should_consolidate"]
