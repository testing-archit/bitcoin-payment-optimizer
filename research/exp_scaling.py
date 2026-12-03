"""E7 - Runtime scaling.

(a) Coin selection vs wallet size (10 .. 1,000 UTXOs), 20 seeds per size: PayGraph selectors and
    the Core suite; for PayGraph BnB/weighted also how often the search bound was hit.
(b) Routing vs graph size on induced subgraphs of the real 2023 Lightning graph (BFS balls of
    500 .. 15,071 nodes): single-path PayGraph-UP search, 5-candidate generation, and the
    Pickhardt MPP min-cost-flow solve, 20 payments per size.
"""

from __future__ import annotations

from time import perf_counter

import numpy as np

import common
import core_coinselect as core
import ln_graph
import ln_sim
from app.algorithms.utxo.branch_and_bound import branch_and_bound_select
from app.algorithms.utxo.greedy import greedy_select
from app.algorithms.utxo.waste_aware import waste_aware_select
from app.algorithms.utxo.weighted_optimizer import weighted_select
from app.simulation.wallet_generator import WalletGenerationConfig, generate_wallet

WALLET_SIZES = [10, 25, 50, 100, 200, 500, 1000]
GRAPH_SIZES = [500, 1000, 2000, 5000, 10000, None]


def timed(fn):
    t0 = perf_counter()
    r = fn()
    return r, (perf_counter() - t0) * 1000


def coin_scaling():
    out = {}
    for size in WALLET_SIZES:
        rec = {k: [] for k in ["pg_greedy", "pg_bnb", "pg_weighted", "core_suite", "pg_waste"]}
        bound_hit = {"pg_bnb": 0, "pg_weighted": 0}
        for seed in range(20):
            rng = np.random.default_rng(seed)
            w = generate_wallet(WalletGenerationConfig(size, size * 125_000), rng)
            amount, rate = 400_000, 15.0
            _, ms = timed(lambda: greedy_select(w, amount, rate)); rec["pg_greedy"].append(ms)
            r, ms = timed(lambda: branch_and_bound_select(w, amount, rate)); rec["pg_bnb"].append(ms)
            bound_hit["pg_bnb"] += int(bool(r.fallback_used or r.termination_reason))
            r, ms = timed(lambda: weighted_select(w, amount, rate)); rec["pg_weighted"].append(ms)
            bound_hit["pg_weighted"] += int(bool(getattr(r, "fallback_used", False) or r.termination_reason))
            _, ms = timed(lambda: core.select_all(w, amount, rate, np.random.default_rng(seed))); rec["core_suite"].append(ms)
            _, ms = timed(lambda: waste_aware_select(w, amount, rate, seed=seed)); rec["pg_waste"].append(ms)
        out[size] = {k: common.describe(v) for k, v in rec.items()} | {"bound_hit": bound_hit}
        print("wallet", size, {k: round(np.median(v), 2) for k, v in rec.items()}, flush=True)
    return out


def induced(g: ln_graph.LNGraph, nodes: set[int]) -> ln_graph.LNGraph:
    remap = {n: i for i, n in enumerate(sorted(nodes))}
    keep = [c for c in g.channels if c.src in nodes and c.dst in nodes]
    index = {id(c): i for i, c in enumerate(keep)}
    chans = []
    old_to_new = {}
    for i_old, c in enumerate(g.channels):
        if c.src in nodes and c.dst in nodes:
            old_to_new[i_old] = len(chans)
            chans.append(ln_graph.Channel(**{**c.__dict__, "src": remap[c.src], "dst": remap[c.dst]}))
    for c in chans:
        c.pair = old_to_new.get(c.pair, -1) if c.pair >= 0 else -1
    sub = ln_graph.LNGraph(g.snapshot, [g.node_keys[n] for n in sorted(nodes)], chans, tip_height=g.tip_height)
    for i, c in enumerate(chans):
        sub.out_edges.setdefault(c.src, []).append(i)
    return sub


def graph_scaling():
    g = ln_graph.load()
    scc = ln_graph.largest_scc_nodes(g)
    nxg = g.nx_graph().to_undirected()
    rng = np.random.default_rng(0)
    centre = int(max(scc, key=lambda n: nxg.degree(n)))
    order = []
    seen = {centre}
    frontier = [centre]
    while frontier:  # BFS order from the best-connected node
        nxt = []
        for v in frontier:
            order.append(v)
            for u in nxg.neighbors(v):
                if u not in seen:
                    seen.add(u)
                    nxt.append(u)
        frontier = nxt
    order = [v for v in order if v in set(scc)]
    out = {}
    for size in GRAPH_SIZES:
        nodes = set(order[: size or len(order)])
        sub = induced(g, nodes)
        arr = ln_sim.Arrays(sub)
        rec = {"single_path": [], "candidates_k5": [], "mpp_round": []}
        n = len(sub.node_keys)
        for _ in range(20):
            s, t = (int(x) for x in rng.choice(n, 2, replace=False))
            know = ln_sim.Knowledge.fresh(arr)
            usable = (know.prob(100_000) > 0) & (arr.htlc_max >= 100_000)
            _, ms = timed(lambda: ln_sim.shortest_path(arr, ln_sim.w_paygraph_up(arr, know, 100_000), usable, s, t)); rec["single_path"].append(ms)
            _, ms = timed(lambda: ln_sim.candidates(arr, know, s, t, 100_000)); rec["candidates_k5"].append(ms)
            bal = ln_sim.draw_balances(arr, np.random.default_rng(1))
            r, ms = timed(lambda: ln_sim.pay_mcf(arr, bal, s, t, 100_000))
            rec["mpp_round"].append(ms / max(r.get("rounds", 1), 1))
        out[n] = {"edges": arr.m} | {k: common.describe(v) for k, v in rec.items()}
        print("graph", n, {k: round(np.median(v), 1) for k, v in rec.items()}, flush=True)
    return out


def main():
    common.save("e7_scaling", {"wallet": coin_scaling(), "graph": graph_scaling()})


if __name__ == "__main__":
    main()
