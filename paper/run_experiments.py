"""Reproduce every number reported in the paper. Run from backend/: python ../paper/run_experiments.py"""
import json, statistics as st, tempfile
from collections import defaultdict
from pathlib import Path
import numpy as np
from scipy import stats
from app.core.schemas import ScenarioGenerationRequest
from app.simulation.scenario_generator import generate_scenario, PRESETS
from app.services.experiment_runner import ExperimentRunner as R
from app.services.traditional_comparison import compare
from app.ml.train import generate_synthetic_route_dataset, train_models

SEEDS = list(range(1, 31))
out = {}

def ci(v):
    v = [x for x in v if x is not None]
    if len(v) < 2: return {"n": len(v), "mean": v[0] if v else None, "ci": 0}
    return {"n": len(v), "mean": float(np.mean(v)), "sd": float(np.std(v, ddof=1)), "median": float(np.median(v)),
            "ci": float(stats.t.ppf(0.975, len(v)-1) * np.std(v, ddof=1) / np.sqrt(len(v)))}

def scen(preset, seed):
    return generate_scenario(ScenarioGenerationRequest(preset=preset, random_seed=seed))

def agg(kind, fn, preset="low_congestion_high_liquidity", **kw):
    acc = defaultdict(lambda: defaultdict(list)); feas = defaultdict(list)
    for s in SEEDS:
        for r in fn(scen(preset, s), **kw):
            name = r.algorithm_name.split("#")[0]
            feas[name].append(int(r.feasible))
            if r.feasible:
                for k, v in r.metrics.items():
                    if isinstance(v, (int, float)) and not isinstance(v, bool): acc[name][k].append(v)
    return {a: {"feasible_rate": float(np.mean(feas[a])), **{k: ci(v) for k, v in m.items()}} for a, m in acc.items()} | \
           {a: {"feasible_rate": float(np.mean(feas[a]))} for a in feas if a not in acc}

# UTXO across presets with differing fee pressure
out["utxo"] = {p: agg("utxo", R._utxo_results, p) for p in ["low_congestion_high_liquidity", "high_congestion_high_liquidity", "large_payment"]}
out["routing"] = {p: agg("routing", R._routing_results, p, routing_k=5) for p in ["low_congestion_high_liquidity", "high_congestion_low_liquidity"]}
out["fee"] = {p: agg("fee", R._fee_results, p, static_fee_rate=5.0) for p in ["low_congestion_high_liquidity", "high_congestion_high_liquidity", "urgent_payment"]}
out["ablation"] = {p: agg("ablation", R._ablation_results, p) for p in ["low_congestion_high_liquidity", "privacy_sensitive_payment"]}

# Traditional vs platform, every preset
cmp = {}
for p in PRESETS:
    rows = []
    for s in SEEDS:
        sc = scen(p, s); h = compare(sc.payment_request, sc, 10.0)
        rows.append({"rail": h.platform.payment_rail.value if h.platform else None,
                     "trad_feasible": h.traditional.feasible, "plat_feasible": h.platform is not None,
                     "trad_fee": h.traditional.estimated_fee_sat if h.traditional.feasible else None,
                     "plat_fee": h.platform.estimated_fee_sat if h.platform else None,
                     "win": (h.platform_pool_score is not None and h.traditional.final_score is not None and h.platform_pool_score < h.traditional.final_score - 1e-9),
                     "tie": (h.platform_pool_score is not None and h.traditional.final_score is not None and abs(h.platform_pool_score - h.traditional.final_score) <= 1e-9),
                     "trad_rank": h.traditional_pool_rank, "pool": h.pool_size, "cands": h.candidates_evaluated,
                     "plat_ms": h.platform_runtime_ms, **{k: v for k, v in h.deltas.items()}})
    both = [r for r in rows if r["trad_feasible"] and r["plat_feasible"]]
    cmp[p] = {"n": len(rows), "both_feasible": len(both), "trad_feasible": sum(r["trad_feasible"] for r in rows),
              "plat_feasible": sum(r["plat_feasible"] for r in rows),
              "win_rate": float(np.mean([r["win"] for r in both])) if both else None,
              "tie_rate": float(np.mean([r["tie"] for r in both])) if both else None,
              "lightning_share": float(np.mean([r["rail"] == "lightning" for r in rows if r["rail"]])),
              "fee_saved_pct": ci([r["fee_saved_pct"] for r in both]),
              "latency_reduction_pct": ci([r["latency_reduction_pct"] for r in both]),
              "success_gain_pp": ci([r["success_gain_pp"] for r in both]),
              "privacy_risk_reduction_pp": ci([r["privacy_risk_reduction_pp"] for r in both]),
              "trad_fee": ci([r["trad_fee"] for r in both]), "plat_fee": ci([r["plat_fee"] for r in both]),
              "candidates": ci([r["cands"] for r in rows]), "plat_ms": ci([r["plat_ms"] for r in rows])}
out["comparison"] = cmp

# ML
ds = generate_synthetic_route_dataset(5000, 42)
out["ml_dataset"] = {"rows": len(ds), "positive_rate": float(ds["route_succeeded"].mean())}
with tempfile.TemporaryDirectory() as d:
    ms = train_models(ds, ["logistic_regression", "random_forest", "boosted"], 42, Path(d))
out["ml"] = {m.model_name: {k: v for k, v in m.metrics.items() if k not in ("calibration_curve",)} | {"calibration_curve": m.metrics.get("calibration_curve")} for m in ms}

Path(__file__).with_name("results.json").write_text(json.dumps(out, indent=1, default=str))
print("ok")
