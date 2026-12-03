"""E9 - Sensitivity of the recommendation to the objective weights.

For 100 seeded scenarios (cycling through the 8 presets) the candidate pool is generated once and
re-scored under every weight vector on the 4-simplex with step 0.1 (286 vectors). Reported:
how often each rail wins, how many distinct winners a scenario has across the simplex, how much of
the simplex agrees with the balanced profile's winner, and the Pareto-front size.
"""

from __future__ import annotations

import itertools
from collections import Counter

import numpy as np

import common
from app.algorithms.optimization.pareto import mark_pareto_frontier
from app.algorithms.optimization.scorer import score_strategies
from app.core.constants import OPTIMIZATION_WEIGHTS
from app.core.schemas import ScenarioGenerationRequest
from app.services.strategy_generator import generate_strategies
from app.simulation.scenario_generator import PRESETS, generate_scenario

SEEDS = range(1, 101)


def simplex(step=0.1):
    n = int(round(1 / step))
    for a, b, c in itertools.product(range(n + 1), repeat=3):
        d = n - a - b - c
        if d >= 0:
            yield {"cost": a / n, "failure": b / n, "latency": c / n, "privacy": d / n}


def main():
    grid = list(simplex())
    presets = list(PRESETS)
    per_scenario = []
    rail_by_weight = np.zeros((len(grid), 2))  # lightning, onchain counts
    for seed in SEEDS:
        preset = presets[seed % len(presets)]
        sc = generate_scenario(ScenarioGenerationRequest(preset=preset, random_seed=seed))
        pool = generate_strategies(sc.payment_request, sc)
        feasible = [s for s in pool if s.feasible]
        front, _ = mark_pareto_frontier(score_strategies([s.model_copy(deep=True) for s in feasible], OPTIMIZATION_WEIGHTS["balanced"]))
        balanced = score_strategies([s.model_copy(deep=True) for s in feasible], OPTIMIZATION_WEIGHTS["balanced"])[0].name
        winners = []
        for gi, w in enumerate(grid):
            ranked = score_strategies([s.model_copy(deep=True) for s in feasible], w)
            win = ranked[0]
            winners.append(win.name)
            rail_by_weight[gi, 0 if win.payment_rail.value == "lightning" else 1] += 1
        counts = Counter(winners)
        per_scenario.append({
            "seed": seed, "preset": preset, "candidates": len(feasible), "pareto_size": len(front),
            "distinct_winners": len(counts), "agree_with_balanced": counts[balanced] / len(grid),
            "onchain_win_share": float(np.mean(["on-chain" in n.lower() or "onchain" in n.lower() for n in winners])),
        })
    share_ln = rail_by_weight[:, 0] / rail_by_weight.sum(axis=1)
    # marginal effect of each weight on the Lightning share
    marg = {}
    for key in ["cost", "failure", "latency", "privacy"]:
        vals = sorted({w[key] for w in grid})
        marg[key] = [{"w": v, "lightning_share": float(np.mean([share_ln[i] for i, w in enumerate(grid) if w[key] == v]))} for v in vals]
    common.save("e9_sensitivity", {
        "grid_size": len(grid),
        "distinct_winners": common.describe([p["distinct_winners"] for p in per_scenario]),
        "agree_with_balanced": common.describe([p["agree_with_balanced"] for p in per_scenario]),
        "pareto_size": common.describe([p["pareto_size"] for p in per_scenario]),
        "candidates": common.describe([p["candidates"] for p in per_scenario]),
        "lightning_share_overall": float(share_ln.mean()),
        "lightning_share_by_weight": marg,
        "per_scenario": per_scenario,
    })
    print("done", float(share_ln.mean()))


if __name__ == "__main__":
    main()
