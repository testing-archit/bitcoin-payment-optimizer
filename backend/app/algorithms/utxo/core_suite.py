"""Bitcoin Core wallet coin-selection suite (v27-era behaviour), used as a PayGraph candidate source.

Follows src/wallet/coinselection.cpp and spend.cpp as documented upstream:
  * every algorithm works on EFFECTIVE values  ev = value - input_vbytes * feerate;
  * BnB: exact match (no change) with excess <= cost_of_change, DFS, 100,000-try limit,
         lowest waste among matches;
  * Knapsack: Core's ApproximateBestSubset (1,000 randomized two-pass iterations) against
         target + randomized min change, compared with the smallest single larger coin;
  * SRD: random draw until target + change fee + CHANGE_LOWER is reached;
  * CoinGrinder: minimizes input weight (only run when feerate > 3 x long-term feerate);
  * final choice: the result with the lowest waste metric (ties -> more inputs, as Core).
Sizes use the same vbyte templates as PayGraph so every method is judged by one accounting.
This is a faithful-in-spirit port, not Core's code. research/core_coinselect.py re-exports it.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil

import numpy as np

from app.core.constants import DEFAULT_TRANSACTION_VBYTES as V

CHANGE_LOWER = 50_000
CHANGE_UPPER = 1_000_000
BNB_TOTAL_TRIES = 100_000
LONG_TERM_FEERATE = 10.0  # Core's default -consolidatefeerate
TX_OVERHEAD = V["overhead"]
PAYMENT_OUT = V["p2wpkh_output"]
CHANGE_OUT = V["p2wpkh_output"]
CHANGE_SPEND = V["p2wpkh_input"]


def input_vb(utxo) -> int:
    return V.get(f"{utxo.script_type}_input", V["p2wpkh_input"])


@dataclass
class Coin:
    utxo: object
    vb: int
    ev: int  # effective value
    lt_fee: int  # cost to spend at long-term feerate


@dataclass
class Selection:
    algorithm: str
    coins: list
    has_change: bool
    waste: float
    tries: int = 0


def make_coins(utxos, feerate):
    coins = []
    for u in utxos:
        if not u.spendable:
            continue
        vb = input_vb(u)
        ev = u.value_sat - ceil(vb * feerate)
        if ev > 0:
            coins.append(Coin(u, vb, ev, ceil(vb * LONG_TERM_FEERATE)))
    return coins


def not_input_fees(feerate) -> int:
    return ceil((TX_OVERHEAD + PAYMENT_OUT) * feerate)


def change_fee(feerate) -> int:
    return ceil(CHANGE_OUT * feerate)


def cost_of_change(feerate) -> int:
    return change_fee(feerate) + ceil(CHANGE_SPEND * LONG_TERM_FEERATE)


def waste(coins, feerate, target, has_change) -> float:
    """Core's GetSelectionWaste: timing cost of inputs + (change cost | excess)."""
    w = sum(ceil(c.vb * feerate) - c.lt_fee for c in coins)
    if has_change:
        w += cost_of_change(feerate)
    else:
        w += sum(c.ev for c in coins) - target
    return float(w)


# --- Branch and Bound ------------------------------------------------------------------------
def bnb(coins, target, feerate):
    """Depth-first exact-match search (include branch first, coins by descending ev), with
    Core's pruning: overshoot beyond cost_of_change, insufficient remaining value, and - when
    the feerate is above the long-term rate - partial waste already worse than the best."""
    coc = cost_of_change(feerate)
    pool = sorted(coins, key=lambda c: c.ev, reverse=True)
    suffix = [0] * (len(pool) + 1)
    for i in range(len(pool) - 1, -1, -1):
        suffix[i] = suffix[i + 1] + pool[i].ev
    if suffix[0] < target:
        return None
    high = feerate > LONG_TERM_FEERATE
    state = {"tries": 0, "best": None, "best_waste": float("inf")}
    chosen = []

    def dfs(i, value, cur_waste, prev_omitted_ev):
        state["tries"] += 1
        if state["tries"] > BNB_TOTAL_TRIES:
            return
        if value + suffix[i] < target or value > target + coc:
            return
        if high and cur_waste > state["best_waste"]:
            return
        if value >= target:
            w = cur_waste + (value - target)
            if w <= state["best_waste"]:
                state["best"], state["best_waste"] = list(chosen), w
            return
        if i >= len(pool):
            return
        c = pool[i]
        # Core skips including a coin equivalent to one just omitted (duplicate pruning)
        if prev_omitted_ev != c.ev:
            chosen.append(c)
            dfs(i + 1, value + c.ev, cur_waste + ceil(c.vb * feerate) - c.lt_fee, None)
            chosen.pop()
        dfs(i + 1, value, cur_waste, c.ev)

    dfs(0, 0, 0.0, None)
    if state["best"] is None:
        return None
    best = state["best"]
    return Selection("core_bnb", best, False, waste(best, feerate, target, False), state["tries"])


# --- Knapsack ----------------------------------------------------------------------------------
def change_target(payment, feerate, rng) -> int:
    if payment <= CHANGE_LOWER / 2:
        return change_fee(feerate) + CHANGE_LOWER
    upper = min(payment * 2, CHANGE_UPPER)
    return change_fee(feerate) + int(rng.integers(CHANGE_LOWER, max(CHANGE_LOWER + 1, upper)))


def approximate_best_subset(values, total_lower, target, rng, iterations=1000):
    n = len(values)
    best = np.ones(n, dtype=bool)
    best_value = total_lower
    for _ in range(iterations):
        if best_value == target:
            break
        included = np.zeros(n, dtype=bool)
        total = 0
        reached = False
        for npass in range(2):
            if reached:
                break
            for i in range(n):
                if (rng.random() < 0.5 if npass == 0 else not included[i]):
                    total += values[i]
                    included[i] = True
                    if total >= target:
                        reached = True
                        if total < best_value:
                            best_value = total
                            best = included.copy()
                        total -= values[i]
                        included[i] = False
    return best, best_value


def knapsack(coins, target, payment, feerate, rng):
    min_change = change_target(payment, feerate, rng)
    full_target = target + min_change
    exact = [c for c in coins if c.ev == target]
    if exact:
        return Selection("core_knapsack", [exact[0]], False, waste([exact[0]], feerate, target, False))
    smaller = sorted([c for c in coins if c.ev < full_target], key=lambda c: c.ev, reverse=True)
    lowest_larger = min([c for c in coins if c.ev >= full_target], key=lambda c: c.ev, default=None)
    total_lower = sum(c.ev for c in smaller)
    if total_lower == full_target:
        return Selection("core_knapsack", smaller, True, waste(smaller, feerate, target, True))
    if total_lower < full_target:
        if lowest_larger is None:
            # cannot hit target + min change: try plain target
            if total_lower >= target:
                return Selection("core_knapsack", smaller, True, waste(smaller, feerate, target, True))
            return None
        return Selection("core_knapsack", [lowest_larger], True, waste([lowest_larger], feerate, target, True))
    values = [c.ev for c in smaller]
    best, best_value = approximate_best_subset(values, total_lower, full_target, rng)
    chosen = [c for c, keep in zip(smaller, best) if keep]
    if lowest_larger is not None and (best_value != full_target and lowest_larger.ev <= best_value):
        chosen = [lowest_larger]
    return Selection("core_knapsack", chosen, True, waste(chosen, feerate, target, True))


# --- Single Random Draw ------------------------------------------------------------------------
def srd(coins, target, feerate, rng):
    goal = target + change_fee(feerate) + CHANGE_LOWER
    order = rng.permutation(len(coins))
    chosen, total = [], 0
    for i in order:
        chosen.append(coins[i])
        total += coins[i].ev
        if total >= goal:
            return Selection("core_srd", chosen, True, waste(chosen, feerate, target, True))
    return None


# --- CoinGrinder -------------------------------------------------------------------------------
def coingrinder(coins, target, feerate, max_tries=100_000):
    goal = target + change_fee(feerate) + CHANGE_LOWER // 10  # min viable change
    pool = sorted(coins, key=lambda c: (-c.ev, c.vb))
    suffix = [0] * (len(pool) + 1)
    for i in range(len(pool) - 1, -1, -1):
        suffix[i] = suffix[i + 1] + pool[i].ev
    if suffix[0] < goal:
        return None
    best, best_weight, best_excess = None, float("inf"), float("inf")
    tries = 0
    min_vb = min(c.vb for c in pool)

    def dfs(i, chosen, value, weight):
        nonlocal best, best_weight, best_excess, tries
        tries += 1
        if tries > max_tries:
            return
        if value >= goal:
            excess = value - goal
            if weight < best_weight or (weight == best_weight and excess < best_excess):
                best, best_weight, best_excess = list(chosen), weight, excess
            return
        if i >= len(pool) or value + suffix[i] < goal or weight + min_vb >= best_weight:
            return
        c = pool[i]
        chosen.append(c)
        dfs(i + 1, chosen, value + c.ev, weight + c.vb)
        chosen.pop()
        dfs(i + 1, chosen, value, weight)

    dfs(0, [], 0, 0)
    if best is None:
        return None
    return Selection("core_coingrinder", best, True, waste(best, feerate, target, True), tries)


def select_all(utxos, payment, feerate, rng):
    """Run every Core algorithm and return (dict of individual results, Core's final pick)."""
    coins = make_coins(utxos, feerate)
    target = payment + not_input_fees(feerate)
    results = {}
    r = bnb(coins, target, feerate)
    if r:
        results["core_bnb"] = r
    r = knapsack(coins, target, payment, feerate, rng)
    if r:
        results["core_knapsack"] = r
    r = srd(coins, target, feerate, rng)
    if r:
        results["core_srd"] = r
    if feerate > 3 * LONG_TERM_FEERATE:
        r = coingrinder(coins, target, feerate)
        if r:
            results["core_coingrinder"] = r
    if not results:
        return results, None
    final = min(results.values(), key=lambda s: (s.waste, -len(s.coins)))
    return results, final
