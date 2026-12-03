"""E10 - The original controlled (synthetic) suite, re-run at 100 seeds with paired significance
tests and two stronger baselines in the head-to-head:

  traditional   on-chain only, largest-first, fixed 10 sat/vB (the original strawman)
  modern_onchain on-chain only, Bitcoin Core coin selection + PayGraph's dynamic fee rate
  ln_cheapest   Lightning only, cheapest-fee route (fee-only Dijkstra, LND/CLN style)

Every comparison is scored in ONE shared normalized pool per scenario under the balanced profile.
Also re-trains the synthetic route-reliability models (XGBoost now available).
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from time import perf_counter

import numpy as np

import common
import core_coinselect as core
from app.algorithms.fees.estimator import estimate_dynamic_fee, static_fee_baseline
from app.algorithms.optimization.scorer import score_strategies
from app.algorithms.routing.bfs_router import bfs_route
from app.algorithms.routing.dijkstra_router import dijkstra_route
from app.algorithms.utxo.common import build_result
from app.core.constants import OPTIMIZATION_WEIGHTS
from app.core.schemas import RoutingWeights, ScenarioGenerationRequest
from app.ml.train import generate_synthetic_route_dataset, train_models
from app.services.payment_optimizer import PaymentOptimizer
from app.services.strategy_generator import _lightning_strategy, _onchain_strategy, generate_strategies
from app.services.traditional_comparison import traditional_strategy
from app.simulation.scenario_generator import PRESETS, generate_scenario

SEEDS = range(1, 101)


def modern_onchain(payment, sc):
    est = estimate_dynamic_fee(sc.mempool_state, 141, payment.urgency, payment.target_confirmation_blocks)
    rate = est.recommended_fee_rate_sat_vb
    _, final = core.select_all(sc.wallet_utxos, payment.amount_sat, rate, np.random.default_rng(sc.random_seed))
    coins = [c.utxo for c in final.coins] if final else []
    sel = build_result(algorithm="core_suite", selected_utxos=coins, payment_amount_sat=payment.amount_sat,
                       fee_rate_sat_vb=rate, started_at=perf_counter())
    return _onchain_strategy(name="Modern on-chain wallet (Core selection + dynamic fee)", selection=sel,
                             payment=payment, scenario=sc, fee_rate_sat_vb=rate)


def ln_cheapest(payment, sc):
    route = dijkstra_route(sc.lightning_graph, payment.amount_sat, RoutingWeights(fee_component=1.0, lambda_risk=0.0, mu_latency=0.0),
                           algorithm_name="fee_only_dijkstra")
    return _lightning_strategy("Lightning-only wallet (cheapest route)", route, payment, sc, None)


def head_to_head():
    out = {}
    for preset in PRESETS:
        rows = []
        for seed in SEEDS:
            sc = generate_scenario(ScenarioGenerationRequest(preset=preset, random_seed=seed))
            pay = sc.payment_request
            rec = PaymentOptimizer().recommend(pay, sc)
            weights = rec.weights
            pool = [s.model_copy(deep=True) for s in generate_strategies(pay, sc)]
            baselines = {"traditional": traditional_strategy(pay, sc, 10.0), "modern_onchain": modern_onchain(pay, sc),
                         "ln_cheapest": ln_cheapest(pay, sc)}
            copies = {k: v.model_copy(deep=True) for k, v in baselines.items()}
            ranked = score_strategies([*pool, *copies.values()], weights)
            winner = rec.recommended_strategy
            pg = next((s for s in ranked if winner and s.name == winner.name), None)
            row = {"seed": seed, "paygraph_score": pg.final_score if pg else None, "paygraph_rail": winner.payment_rail.value if winner else None,
                   "paygraph": {"fee": winner.estimated_fee_sat, "fail": winner.failure_risk, "lat": winner.estimated_latency, "priv": winner.privacy_risk} if winner else None}
            for k, c in copies.items():
                row[k] = {"feasible": c.feasible, "score": c.final_score if c.feasible else None,
                          "fee": c.estimated_fee_sat, "fail": c.failure_risk, "lat": c.estimated_latency, "priv": c.privacy_risk}
            rows.append(row)
        block = {"n": len(rows), "lightning_share": float(np.mean([r["paygraph_rail"] == "lightning" for r in rows])), "baselines": {}}
        pv = {}
        for b in ["traditional", "modern_onchain", "ln_cheapest"]:
            both = [r for r in rows if r[b]["feasible"] and r["paygraph_score"] is not None]
            wins = sum(r["paygraph_score"] < r[b]["score"] - 1e-9 for r in both)
            ties = sum(abs(r["paygraph_score"] - r[b]["score"]) <= 1e-9 for r in both)
            test = common.paired_test([r["paygraph_score"] for r in both], [r[b]["score"] for r in both])
            pv[b] = test["p"]
            fee_saved = [(r[b]["fee"] - r["paygraph"]["fee"]) / r[b]["fee"] * 100 for r in both if r[b]["fee"] > 0]
            block["baselines"][b] = {
                "both_feasible": len(both), "wins": wins, "ties": ties, "losses": len(both) - wins - ties,
                "score_test": test,
                "fee_saved_pct": common.describe(fee_saved),
                "success_gain_pp": common.describe([(r[b]["fail"] - r["paygraph"]["fail"]) * 100 for r in both]),
                "privacy_reduction_pp": common.describe([(r[b]["priv"] - r["paygraph"]["priv"]) * 100 for r in both]),
                "baseline_fee": common.describe([r[b]["fee"] for r in both]),
                "paygraph_fee": common.describe([r["paygraph"]["fee"] for r in both]),
            }
        for k, v in common.holm(pv).items():
            block["baselines"][k]["score_test"]["p_holm"] = v
        out[preset] = block
        print(preset, {b: (v["wins"], v["ties"], v["losses"]) for b, v in block["baselines"].items()}, flush=True)
    return out


def fee_and_routing():
    out = {}
    for preset in ["low_congestion_high_liquidity", "high_congestion_high_liquidity", "urgent_payment"]:
        dyn, sta, p_dyn, p_sta, bfs_fee, dij_fee, bfs_p, dij_p = [], [], [], [], [], [], [], []
        for seed in SEEDS:
            sc = generate_scenario(ScenarioGenerationRequest(preset=preset, random_seed=seed))
            pay = sc.payment_request
            d = estimate_dynamic_fee(sc.mempool_state, 141, pay.urgency, pay.target_confirmation_blocks)
            s = static_fee_baseline(sc.mempool_state, 141, pay.target_confirmation_blocks, 5.0)
            dyn.append(d.estimated_fee_sat); sta.append(s.estimated_fee_sat)
            p_dyn.append(d.probability_meeting_target); p_sta.append(s.probability_meeting_target)
            b = bfs_route(sc.lightning_graph, pay.amount_sat, RoutingWeights())
            j = dijkstra_route(sc.lightning_graph, pay.amount_sat, RoutingWeights())
            if b.feasible and j.feasible:
                bfs_fee.append(b.routing_fee_sat); dij_fee.append(j.routing_fee_sat)
                bfs_p.append(b.predicted_success_probability); dij_p.append(j.predicted_success_probability)
        out[preset] = {
            "dynamic_fee": common.describe(dyn), "static_fee": common.describe(sta),
            "dynamic_p": common.describe(p_dyn), "static_p": common.describe(p_sta),
            "fee_test": common.paired_test(dyn, sta), "p_test": common.paired_test(p_dyn, p_sta),
            "bfs_fee": common.describe(bfs_fee), "dijkstra_fee": common.describe(dij_fee),
            "routing_fee_test": common.paired_test(dij_fee, bfs_fee),
            "routing_p_test": common.paired_test(dij_p, bfs_p),
        }
    return out


def ml():
    ds = generate_synthetic_route_dataset(5000, 42)
    with tempfile.TemporaryDirectory() as d:
        models = train_models(ds, ["logistic_regression", "random_forest", "boosted"], 42, Path(d))
    keep = ["roc_auc", "f1", "precision", "recall", "accuracy", "brier_score", "expected_calibration_error",
            "selection_score", "cross_validation", "feature_importance", "validation_metrics", "calibration_curve"]
    return {"dataset": {"rows": len(ds), "positive_rate": float(ds["route_succeeded"].mean())},
            "models": {m.model_name: {k: m.metrics.get(k) for k in keep} for m in models}}


def main():
    common.save("e10_synthetic", {"head_to_head": head_to_head(), "fee_routing": fee_and_routing(), "ml": ml()})


if __name__ == "__main__":
    main()
