"""Lightning payment simulation on a real topology with hidden channel balances.

Model (standard in the LN pathfinding literature, e.g. Pickhardt & Richter 2021, Tikhomirov 2020):
  * each channel of capacity c has a hidden balance b ~ U[0, c] on one side and c - b on the other;
  * a sender knows only the gossip (fees, capacity proxy) plus what it learns from its own
    attempts: per direction a lower bound L (an HTLC of that size got through) and an upper bound
    U (an HTLC of that size failed at that hop);
  * an attempt fails at the first hop whose remaining balance (minus our own in-flight HTLCs) is
    below the amount; the sender learns U for that hop and L for the hops before it;
  * single-path routers retry with updated knowledge up to MAX_ATTEMPTS times; the MPP router
    re-plans the undelivered remainder for up to MAX_ROUNDS rounds.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from time import perf_counter

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from ln_graph import LNGraph

MAX_ATTEMPTS = 10
MAX_ROUNDS = 10
MAX_HOPS = 20
LND_ATTEMPT_COST_SAT = 100
LND_ATTEMPT_COST_PPM = 1000
LND_APRIORI = 0.6
MAX_PPM = 20_000  # 2 %
MAX_BASE_MSAT = 10_000_000  # 10,000 sat


class Arrays:
    def __init__(self, g: LNGraph):
        ch = g.channels
        self.n_nodes = len(g.node_keys)
        self.src = np.array([c.src for c in ch])
        self.dst = np.array([c.dst for c in ch])
        self.cap = np.array([c.capacity_sat for c in ch], dtype=float)
        self.base = np.array([c.base_msat for c in ch], dtype=float)
        self.ppm = np.array([c.ppm for c in ch], dtype=float)
        self.cltv = np.array([c.cltv for c in ch], dtype=float)
        self.htlc_max = np.array([c.htlc_max_sat for c in ch], dtype=float)
        self.pair = np.array([c.pair for c in ch])
        self.age = np.array([c.age_blocks for c in ch], dtype=float)
        deg = np.bincount(self.src, minlength=self.n_nodes)
        self.node_degree = deg
        self.m = len(ch)
        # Policies that are effectively "disabled" (fees up to 2^31 ppm are used that way).
        self.enabled = (self.ppm <= MAX_PPM) & (self.base <= MAX_BASE_MSAT)

    def fee_sat(self, amount, idx=None):
        if idx is None:
            return self.base / 1000 + amount * self.ppm / 1e6
        return self.base[idx] / 1000 + amount * self.ppm[idx] / 1e6


@dataclass
class Knowledge:
    L: np.ndarray
    U: np.ndarray
    reserved: np.ndarray

    @classmethod
    def fresh(cls, arr: Arrays, bal=None, sender=None):
        know = cls(np.zeros(arr.m), arr.cap + 1, np.zeros(arr.m))
        know.U[~arr.enabled] = 0
        if bal is not None and sender is not None:
            # a sender knows the exact balances of its own channels
            own = np.nonzero(arr.src == sender)[0]
            know.L[own] = bal[own]
            know.U[own] = np.where(arr.enabled[own], bal[own] + 1, 0)
        return know

    def prob(self, amount):
        """P(edge can forward `amount` more) under a uniform prior conditioned on bounds."""
        a = amount + self.reserved
        p = np.where(a < self.L, 1.0, np.clip((self.U - a) / np.maximum(self.U - self.L, 1e-9), 0, 1))
        return p


def draw_balances(arr: Arrays, rng) -> np.ndarray:
    bal = np.zeros(arr.m)
    done = np.zeros(arr.m, dtype=bool)
    u = rng.random(arr.m)
    for i in range(arr.m):
        if done[i]:
            continue
        j = arr.pair[i]
        b = math.floor(u[i] * (arr.cap[i] + 1))
        bal[i] = b
        done[i] = True
        if j >= 0:
            bal[j] = arr.cap[i] - b
            done[j] = True
    return bal


def shortest_path(arr: Arrays, weights: np.ndarray, usable: np.ndarray, s: int, t: int):
    """Dijkstra over usable directed edges; parallel edges collapse to the cheapest."""
    idx = np.nonzero(usable)[0]
    if len(idx) == 0:
        return None
    w = np.maximum(weights[idx], 1e-12)
    order = np.lexsort((w, arr.dst[idx], arr.src[idx]))
    idx, w = idx[order], w[order]
    keys = arr.src[idx].astype(np.int64) * arr.n_nodes + arr.dst[idx]
    first = np.ones(len(keys), dtype=bool)
    first[1:] = keys[1:] != keys[:-1]
    idx, w = idx[first], w[first]
    mat = csr_matrix((w, (arr.src[idx], arr.dst[idx])), shape=(arr.n_nodes, arr.n_nodes))
    dist, pred = dijkstra(mat, directed=True, indices=s, return_predecessors=True)
    if not np.isfinite(dist[t]):
        return None
    lookup = {(int(arr.src[e]), int(arr.dst[e])): int(e) for e in idx}
    path = []
    v = t
    while v != s:
        u = pred[v]
        if u < 0:
            return None
        path.append(lookup[(int(u), int(v))])
        v = u
        if len(path) > MAX_HOPS:
            return None
    return path[::-1]


def attempt(arr: Arrays, bal: np.ndarray, know: Knowledge, path: list[int], amount: float) -> bool:
    """Send an HTLC along `path`; learn from the outcome. In-flight HTLCs stay reserved."""
    for k, e in enumerate(path):
        if bal[e] - know.reserved[e] < amount:
            know.U[e] = min(know.U[e], know.reserved[e] + amount)
            for prev in path[:k]:
                know.L[prev] = max(know.L[prev], know.reserved[prev] + amount)
            return False
    for e in path:
        know.L[e] = max(know.L[e], know.reserved[e] + amount)
        know.reserved[e] += amount
    return True


# --- single-path weight functions -----------------------------------------------------------
def _norm(x, mask):
    if not mask.any():
        return x * 0
    lo, hi = x[mask].min(), x[mask].max()
    return (x - lo) / (hi - lo) if hi > lo else x * 0


def w_bfs(arr, know, amount):
    return np.ones(arr.m)


def w_cheapest(arr, know, amount):
    return arr.fee_sat(amount)


def w_lnd(arr, know, amount):
    a = amount + know.reserved
    z = np.clip((a - 0.75 * arr.cap) / np.maximum(0.1 * arr.cap, 1), -50, 50)
    capfactor = 1 / (1 + np.exp(z))
    p = np.where(a < know.L, 0.95, LND_APRIORI * capfactor)
    p = np.where(a >= know.U, 0.0, p)
    attempt_cost = LND_ATTEMPT_COST_SAT + amount * LND_ATTEMPT_COST_PPM / 1e6
    return arr.fee_sat(amount) + attempt_cost * -np.log(np.maximum(p, 1e-9))


def w_paygraph_v1(arr, know, amount):
    """PayGraph's original composite: min-max normalized fee, (1 - P) and lock-time."""
    p = know.prob(amount)
    mask = p > 0
    return _norm(arr.fee_sat(amount), mask) + 1.0 * _norm(1 - p, mask) + 0.5 * _norm(arr.cltv, mask)


def w_paygraph_up(arr, know, amount):
    """PayGraph-UP (proposed): fee + price of uncertainty, i.e. fee + c(a) * -ln P_uniform.
    Additive -ln P makes the path cost the log of the path success probability."""
    p = know.prob(amount)
    attempt_cost = LND_ATTEMPT_COST_SAT + amount * LND_ATTEMPT_COST_PPM / 1e6
    return arr.fee_sat(amount) + attempt_cost * -np.log(np.maximum(p, 1e-9))


SINGLE_PATH = {
    "bfs": w_bfs,
    "cheapest": w_cheapest,
    "lnd_apriori": w_lnd,
    "paygraph_v1": w_paygraph_v1,
    "paygraph_up": w_paygraph_up,
}


def route_features(arr: Arrays, know: Knowledge, path, amount):
    p = know.prob(amount)[path]
    caps = arr.cap[path]
    return {
        "hops": len(path),
        "fee_sat": float(arr.fee_sat(amount, path).sum()),
        "log_min_cap_ratio": float(np.log(caps.min() / amount)),
        "mean_log_cap": float(np.log(caps).mean()),
        "neg_log_prob": float(-np.log(np.maximum(p, 1e-9)).sum()),
        "min_prob": float(p.min()),
        "min_age_blocks": float(arr.age[path].min()),
        "mean_degree": float(np.mean(arr.node_degree[arr.dst[path]])),
        "max_cltv": float(arr.cltv[path].max()),
        "known_lower_hops": float(np.mean(know.L[path] > amount + know.reserved[path])),
    }


FEATURE_KEYS = ["hops", "fee_sat", "log_min_cap_ratio", "mean_log_cap", "neg_log_prob", "min_prob",
                "min_age_blocks", "mean_degree", "max_cltv", "known_lower_hops"]


def candidates(arr, know, s, t, amount, k=5):
    """K diverse candidates by iterative edge penalisation on the PayGraph-UP weight."""
    base = w_paygraph_up(arr, know, amount)
    usable = (know.prob(amount) > 0) & (arr.htlc_max >= amount)
    penalty = np.ones(arr.m)
    found, seen = [], set()
    for _ in range(k * 2):
        path = shortest_path(arr, base * penalty, usable, s, t)
        if path is None:
            break
        key = tuple(path)
        if key not in seen:
            seen.add(key)
            found.append(path)
        penalty[path] *= 3.0
        if len(found) >= k:
            break
    return found


def pay_single(arr, bal, s, t, amount, weight_fn=None, ml_model=None, log=None):
    know = Knowledge.fresh(arr, bal, s)
    fees = 0.0
    hops_used = 0
    t0 = perf_counter()
    n = 0
    for _ in range(MAX_ATTEMPTS):
        if ml_model is not None:
            cands = candidates(arr, know, s, t, amount)
            if not cands:
                break
            feats = np.array([[route_features(arr, know, c, amount)[k] for k in FEATURE_KEYS] for c in cands])
            score = ml_model.predict_proba(feats)[:, 1]
            # choose the most likely to succeed; break ties by fee
            path = cands[int(np.argmax(score - 1e-6 * feats[:, 1]))]
        else:
            usable = (know.prob(amount) > 0) & (arr.htlc_max >= amount)
            path = shortest_path(arr, weight_fn(arr, know, amount), usable, s, t)
            if path is None:
                break
        feats = route_features(arr, know, path, amount) if log is not None else None
        n += 1
        ok = attempt(arr, bal, know, path, amount)
        if log is not None:
            log.append({**feats, "success": int(ok)})
        if ok:
            fees = float(arr.fee_sat(amount, path).sum())
            hops_used = len(path)
            return {"success": 1, "attempts": n, "fee_sat": fees, "hops": hops_used,
                    "parts": 1, "ms": (perf_counter() - t0) * 1000}
    return {"success": 0, "attempts": n, "fee_sat": None, "hops": None, "parts": 0,
            "ms": (perf_counter() - t0) * 1000}


# --- Pickhardt-Richter MPP via linearized min-cost flow (OR-tools) ---------------------------
def decompose(flow, out, arr, s, t):
    """Split an s-t flow into paths. Zero-cost cycles (possible through 0-ppm channels) are
    cancelled when met instead of aborting the decomposition."""
    parts = []
    while True:
        path, pos, v = [], {s: 0}, s
        while v != t:
            nxt = next((e for e in out.get(v, []) if flow.get(e, 0) > 0), None)
            if nxt is None:
                path = None
                break
            path.append(nxt)
            v = int(arr.dst[nxt])
            if v in pos:  # cycle: cancel it and continue from v
                cyc = path[pos[v]:]
                f = min(flow[e] for e in cyc)
                for e in cyc:
                    flow[e] -= f
                del path[pos[v]:]
                pos = {k: i for k, i in pos.items() if i <= pos[v]}
            else:
                pos[v] = len(path)
        if not path:
            return parts
        f = min(flow[e] for e in path)
        for e in path:
            flow[e] -= f
        parts.append((path, f))


def pay_mcf(arr, bal, s, t, amount, mu=1.0, pieces=4):
    from ortools.graph.python import min_cost_flow

    know = Knowledge.fresh(arr, bal, s)
    remaining = float(amount)
    fees = 0.0
    parts_sent = 0
    t0 = perf_counter()
    unit = max(1.0, amount / 100)  # flow measured in units of 1% of the payment
    for rnd in range(1, MAX_ROUNDS + 1):
        demand = int(math.ceil(remaining / unit))
        avail = np.floor((np.minimum(know.U - 1, arr.htlc_max) - know.reserved) / unit)
        certain = np.floor(np.maximum(know.L - know.reserved, 0) / unit)
        usable = np.nonzero(avail > 0)[0]
        a_total = avail[usable].astype(np.int64)
        c_cert = np.minimum(certain[usable], a_total).astype(np.int64)
        rest = a_total - c_cert
        span = np.maximum(know.U[usable] - know.L[usable], 1.0) / unit
        tails, heads, caps, costs, edges = [], [], [], [], []
        m = c_cert > 0
        tails.append(arr.src[usable][m]); heads.append(arr.dst[usable][m]); caps.append(c_cert[m])
        costs.append((mu * arr.ppm[usable][m]).astype(np.int64)); edges.append(usable[m])
        step = np.maximum(1, rest // pieces)
        for k in range(pieces):
            cap_k = step if k < pieces - 1 else rest - step * (pieces - 1)
            cap_k = np.where(k * step < rest, np.minimum(cap_k, rest - k * step), 0)
            m = cap_k > 0
            unc = 1e6 * (k + 1) / (pieces * span[m])
            tails.append(arr.src[usable][m]); heads.append(arr.dst[usable][m]); caps.append(cap_k[m])
            costs.append(np.minimum(unc + mu * arr.ppm[usable][m], 4e12).astype(np.int64)); edges.append(usable[m])
        tails = np.concatenate(tails).astype(np.int32); heads = np.concatenate(heads).astype(np.int32)
        caps = np.concatenate(caps).astype(np.int64); costs = np.concatenate(costs).astype(np.int64)
        arc_edge = np.concatenate(edges)
        smcf = min_cost_flow.SimpleMinCostFlow()
        arcs = smcf.add_arcs_with_capacity_and_unit_cost(tails, heads, caps, costs)
        smcf.set_node_supply(int(s), demand)
        smcf.set_node_supply(int(t), -demand)
        status = smcf.solve()
        if status != smcf.OPTIMAL:
            break
        flows = smcf.flows(arcs)
        nz = np.nonzero(flows > 0)[0]
        flow = {}
        for a in nz:
            e = int(arc_edge[a])
            flow[e] = flow.get(e, 0) + int(flows[a])
        out = {}
        for e, f in flow.items():
            out.setdefault(int(arr.src[e]), []).append(e)
        parts = decompose(flow, out, arr, int(s), int(t))
        delivered_round = 0.0
        for path, f in parts:
            part_amt = min(f * unit, remaining - delivered_round)
            if part_amt <= 0:
                break
            parts_sent += 1
            if len(path) <= MAX_HOPS and attempt(arr, bal, know, path, part_amt):
                delivered_round += part_amt
                fees += float(arr.fee_sat(part_amt, path).sum())
        remaining -= delivered_round
        if remaining <= 1e-6:
            return {"success": 1, "attempts": parts_sent, "rounds": rnd, "fee_sat": fees,
                    "parts": parts_sent, "ms": (perf_counter() - t0) * 1000}
    return {"success": 0, "attempts": parts_sent, "rounds": rnd, "fee_sat": None, "parts": parts_sent,
            "ms": (perf_counter() - t0) * 1000, "delivered_share": 1 - remaining / amount}


# --- oracles (know the hidden balances) ---------------------------------------------------------
def oracle_single_path(arr, bal, s, t, amount) -> bool:
    usable = arr.enabled & (bal >= amount) & (arr.htlc_max >= amount)
    return shortest_path(arr, np.ones(arr.m), usable, s, t) is not None


def oracle_max_flow(arr, bal, s, t) -> float:
    from ortools.graph.python import max_flow

    use = np.nonzero(arr.enabled & (np.minimum(bal, arr.htlc_max) >= 1))[0]
    smf = max_flow.SimpleMaxFlow()
    smf.add_arcs_with_capacity(arr.src[use].astype(np.int32), arr.dst[use].astype(np.int32),
                               np.minimum(bal[use], arr.htlc_max[use]).astype(np.int64))
    if smf.solve(int(s), int(t)) != smf.OPTIMAL:
        return 0.0
    return float(smf.optimal_flow())
