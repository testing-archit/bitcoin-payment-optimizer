"""E4/E5 - Lightning routing on the real 2023-07-16 topology with hidden balances, plus an ML
route re-ranker trained on simulated attempts (separate training payments).

Payments: 3 amount tiers; endpoints sampled uniformly from the largest strongly connected
component; balances drawn per payment; a payment is kept only if it is feasible in hindsight
(true max-flow >= amount), the convention used to compare pathfinding methods. Every router sees
the same endpoints, amount and hidden balances (paired design).
"""

from __future__ import annotations

import sys
from time import perf_counter

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

import common
import ln_graph
import ln_sim

TIERS = [50_000, 250_000, 1_000_000]
N_EVAL = int(sys.argv[1]) if len(sys.argv) > 1 else 200
N_TRAIN = 400


def sample_payments(arr, scc, amount, n, seed):
    rng = np.random.default_rng(seed)
    out, tried, sp_feasible = [], 0, 0
    while len(out) < n:
        tried += 1
        s, t = (int(x) for x in rng.choice(scc, 2, replace=False))
        bseed = int(rng.integers(0, 2**31))
        bal = ln_sim.draw_balances(arr, np.random.default_rng(bseed))
        if ln_sim.oracle_max_flow(arr, bal, s, t) >= amount:
            single = ln_sim.oracle_single_path(arr, bal, s, t, amount)
            sp_feasible += int(single)
            out.append((s, t, bseed, single))
    return out, tried, sp_feasible


def train_ml(arr, scc):
    log = []
    for amount in TIERS:
        pays, _, _ = sample_payments(arr, scc, amount, N_TRAIN // len(TIERS), seed=10_000 + amount)
        for s, t, bseed, _ in pays:
            bal = ln_sim.draw_balances(arr, np.random.default_rng(bseed))
            ln_sim.pay_single(arr, bal, s, t, amount, ln_sim.w_paygraph_up, log=log)
            ln_sim.pay_single(arr, bal, s, t, amount, ln_sim.w_cheapest, log=log)
    X = np.array([[r[k] for k in ln_sim.FEATURE_KEYS] for r in log])
    y = np.array([r["success"] for r in log])
    rng = np.random.default_rng(0)
    idx = rng.permutation(len(y))
    cut = int(0.8 * len(y))
    tr, te = idx[:cut], idx[cut:]
    model = Pipeline([("s", StandardScaler()), ("c", LogisticRegression(max_iter=2000))]).fit(X[tr], y[tr])
    p = model.predict_proba(X[te])[:, 1]
    info = {"attempts_logged": len(y), "positive_rate": float(y.mean()),
            "holdout_auc": float(roc_auc_score(y[te], p)), "holdout_brier": float(brier_score_loss(y[te], p)),
            "coefficients": dict(zip(ln_sim.FEATURE_KEYS, model.named_steps["c"].coef_[0].round(3).tolist()))}
    model.fit(X, y)
    return model, info


def main():
    t0 = perf_counter()
    g = ln_graph.load()
    arr = ln_sim.Arrays(g)
    scc = ln_graph.largest_scc_nodes(g)
    graph_stats = ln_graph.stats(g)
    model, ml_info = train_ml(arr, scc)
    print("ml trained", ml_info["holdout_auc"], flush=True)
    routers = {name: (lambda fn: (lambda bal, s, t, a: ln_sim.pay_single(arr, bal, s, t, a, fn)))(fn)
               for name, fn in ln_sim.SINGLE_PATH.items()}
    routers["paygraph_ml"] = lambda bal, s, t, a: ln_sim.pay_single(arr, bal, s, t, a, ml_model=model)
    routers["pickhardt_mpp"] = lambda bal, s, t, a: ln_sim.pay_mcf(arr, bal, s, t, a)
    results = {}
    for amount in TIERS:
        pays, tried, sp_feasible = sample_payments(arr, scc, amount, N_EVAL, seed=amount)
        rows = []
        for s, t, bseed, single in pays:
            row = {"s": s, "t": t, "single_path_feasible": single}
            for name, fn in routers.items():
                bal = ln_sim.draw_balances(arr, np.random.default_rng(bseed))
                row[name] = fn(bal, s, t, amount)
            rows.append(row)
        summary = {"pairs_sampled": tried, "kept_feasible": len(pays),
                   "hindsight_feasible_share": len(pays) / tried,
                   "single_path_feasible_share": sp_feasible / len(pays), "routers": {}, "tests": {}}
        for name in routers:
            succ = [r[name]["success"] for r in rows]
            lo, hi = common.wilson(sum(succ), len(succ))
            ok = [r[name] for r in rows if r[name]["success"]]
            summary["routers"][name] = {
                "success_rate": float(np.mean(succ)), "success_ci": [lo, hi],
                "attempts_all": common.describe([r[name]["attempts"] for r in rows]),
                "attempts_success": common.describe([r["attempts"] for r in ok]),
                "fee_ppm_success": common.describe([r["fee_sat"] / amount * 1e6 for r in ok]),
                "ms": common.describe([r[name]["ms"] for r in rows]),
            }
        pv = {}
        for other in [n for n in routers if n != "paygraph_up"]:
            t = common.mcnemar([r["paygraph_up"]["success"] for r in rows], [r[other]["success"] for r in rows])
            summary["tests"][f"up_vs_{other}_success"] = t
            pv[f"up_vs_{other}_success"] = t["p"]
            t2 = common.paired_test([r["paygraph_up"]["attempts"] for r in rows], [r[other]["attempts"] for r in rows])
            summary["tests"][f"up_vs_{other}_attempts"] = t2
            pv[f"up_vs_{other}_attempts"] = t2["p"]
        for k, v in common.holm(pv).items():
            summary["tests"][k]["p_holm"] = v
        results[str(amount)] = summary
        print(amount, {n: round(v["success_rate"], 3) for n, v in summary["routers"].items()},
              round(perf_counter() - t0), flush=True)
    common.save("e4_ln_routing", {"graph": graph_stats, "ml": ml_info, "tiers": results,
                                   "config": {"n_eval": N_EVAL, "n_train": N_TRAIN, "max_attempts": ln_sim.MAX_ATTEMPTS,
                                              "max_ppm": ln_sim.MAX_PPM, "max_base_msat": ln_sim.MAX_BASE_MSAT}})


if __name__ == "__main__":
    main()
