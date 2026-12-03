"""E6 - Three years of wallet life on REAL fee history: does saving fees now cost more later?

Timeline: mempool.space block fee-rate history, 2,193 periods of ~72 blocks (Dec 2023 - Dec 2026).
Each period the wallet may receive a deposit (p=0.45, lognormal, median ~150k sat) and may make a
payment (p=0.55, log-uniform 10k-500k sat, at most half the balance), paying that period's median
block fee rate. Policies run on identical event sequences (paired by seed):
  pg_weighted       PayGraph weighted selector, never consolidates
  pg_greedy         largest-first (typical simple wallet)
  core              Bitcoin Core suite, lowest-waste pick (consolidates implicitly at low fees)
  pg_weighted_c     PayGraph weighted + proposed fee-aware consolidation: when the current rate is
                    at or below the 20th percentile of the previous 60 periods (~30 days) and the
                    wallet holds more than 15 coins, sweep the smallest coins into one output.
Consolidation rule (v2): rate <= 30-day p20 AND rate <= half the 6-month median, > 30 coins.
Economic cost = fees paid + the cost of eventually spending every coin still held at the end
(at the long-run median rate), so a policy cannot look cheap by leaving dust behind.
"""

from __future__ import annotations

import json
from math import ceil
from multiprocessing import Pool

import numpy as np

import common
import core_coinselect as core
from app.algorithms.fees.size_model import estimate_vbytes, evaluate_selection
from app.algorithms.utxo.greedy import greedy_select
from app.algorithms.utxo.waste_aware import waste_aware_select
from app.algorithms.utxo.weighted_optimizer import weighted_select
from app.services.consolidation import advise_consolidation
from app.core.schemas import UTXO
from app.simulation.wallet_generator import WalletGenerationConfig, generate_wallet

SEEDS = list(range(1, 31))
POLICIES = ["pg_weighted", "pg_greedy", "core", "pg_weighted_c", "pg_waste"]
CONSOLIDATING = {"pg_weighted_c"}
CONSOLIDATE_ABOVE = 30
KEEP_AFTER = 10


def timeline():
    rows = json.loads((common.DATA / "fees" / "feerates_3y.json").read_text())
    return np.array([max(1.0, float(r["avgFee_50"])) for r in rows]), [int(r["timestamp"]) for r in rows]


def new_utxo(value, tag):
    return UTXO(txid=f"{abs(hash(tag)) % (1 << 63):016x}".ljust(64, "0"), output_index=0, value_sat=int(value),
                confirmations=6, script_type="p2wpkh", cluster_id=f"c-{tag % 7}", age_blocks=1,
                privacy_score=0.6, spendable=True)


def select(policy, wallet, amount, rate, rng):
    if policy == "pg_greedy":
        r = greedy_select(wallet, amount, rate)
        return r.selected_utxos if r.feasible else None
    if policy in ("pg_weighted", "pg_weighted_c"):
        r = weighted_select(wallet, amount, rate, timeout_seconds=0.5)
        return r.selected_utxos if r.feasible else None
    if policy == "pg_waste":
        r = waste_aware_select(wallet, amount, rate, seed=int(rng.integers(1 << 31)))
        return r.selected_utxos if r.feasible else None
    _, final = core.select_all(wallet, amount, rate, rng)
    return [c.utxo for c in final.coins] if final else None


def run_seed(seed):
    rates, _ = timeline()
    long_run_median = float(np.median(rates))
    ev_rng = np.random.default_rng(seed)
    events = []
    for _ in range(len(rates)):
        dep = float(np.exp(ev_rng.normal(np.log(150_000), 0.9))) if ev_rng.random() < 0.45 else 0
        pay_u = ev_rng.random()
        pay = float(np.exp(ev_rng.uniform(np.log(10_000), np.log(500_000)))) if ev_rng.random() < 0.55 else 0
        events.append((dep, pay, pay_u))
    start = generate_wallet(WalletGenerationConfig(20, 2_000_000), np.random.default_rng(seed))
    start = [u.model_copy(update={"spendable": True, "script_type": "p2wpkh"}) for u in start]
    out = {}
    for policy in POLICIES:
        wallet = list(start)
        rng = np.random.default_rng(seed + 99)
        fees = cons_fees = 0
        payments = failed = with_change = consolidations = 0
        counts = []
        tag = seed * 10_000_000
        for i, (dep, pay, _) in enumerate(events):
            rate = float(rates[i])
            if dep:
                tag += 1
                wallet.append(new_utxo(dep, tag))
            if pay:
                balance = sum(u.value_sat for u in wallet)
                amount = int(min(pay, balance * 0.5))
                if amount >= 5_000:
                    chosen = select(policy, wallet, amount, rate, rng)
                    if chosen:
                        ok, vb, fee, change = evaluate_selection(chosen, amount, rate)
                        if ok:
                            ids = {(u.txid, u.output_index) for u in chosen}
                            wallet = [u for u in wallet if (u.txid, u.output_index) not in ids]
                            fees += fee
                            payments += 1
                            if change > 0:
                                with_change += 1
                                tag += 1
                                wallet.append(new_utxo(change, tag))
                        else:
                            failed += 1
                    else:
                        failed += 1
            if policy in CONSOLIDATING and len(wallet) > CONSOLIDATE_ABOVE and i >= 60:
                # the shipped advisor (app.services.consolidation), same rule as before
                adv = advise_consolidation(wallet, rate, list(rates[max(0, i - 360):i]),
                                           min_coins=CONSOLIDATE_ABOVE, keep=KEEP_AFTER, recent_window=60)
                if adv.should_consolidate:
                    small = adv.coins_to_sweep
                    fee = adv.cost_now_sat
                    total = adv.swept_value_sat
                    ids = {(u.txid, u.output_index) for u in small}
                    wallet = [u for u in wallet if (u.txid, u.output_index) not in ids]
                    tag += 1
                    wallet.append(new_utxo(total - fee, tag))
                    cons_fees += fee
                    consolidations += 1
            counts.append(len(wallet))
        liability = sum(ceil(68 * long_run_median) for _ in wallet)
        liability_p90 = sum(ceil(68 * float(np.percentile(rates, 90))) for _ in wallet)
        out[policy] = {
            "fees_paid": fees + cons_fees,
            "payment_fees": fees,
            "consolidation_fees": cons_fees,
            "consolidations": consolidations,
            "payments": payments,
            "failed": failed,
            "change_share": with_change / max(payments, 1),
            "mean_utxos": float(np.mean(counts)),
            "final_utxos": len(wallet),
            "end_liability": liability,
            "economic_cost": fees + cons_fees + liability,
            "end_liability_p90": liability_p90,
            "economic_cost_p90": fees + cons_fees + liability_p90,
            "utxo_series": counts[::24],
        }
    return seed, out


def main():
    with Pool(8) as pool:
        results = dict(pool.map(run_seed, SEEDS))
    rates, stamps = timeline()
    summary = {}
    for p in POLICIES:
        summary[p] = {k: common.describe([results[s][p][k] for s in SEEDS])
                      for k in ["fees_paid", "payment_fees", "consolidation_fees", "consolidations", "payments", "failed",
                                "change_share", "mean_utxos", "final_utxos", "end_liability", "economic_cost", "end_liability_p90", "economic_cost_p90"]}
    tests, pv = {}, {}
    for p in ["pg_weighted", "pg_greedy", "pg_weighted_c", "pg_waste"]:
        t = common.paired_test([results[s][p]["economic_cost_p90"] for s in SEEDS], [results[s]["core"]["economic_cost_p90"] for s in SEEDS])
        tests[f"{p}_vs_core_economic_cost_p90"] = t
        pv[f"{p}_vs_core_economic_cost_p90"] = t["p"]
        t = common.paired_test([results[s][p]["economic_cost"] for s in SEEDS], [results[s]["core"]["economic_cost"] for s in SEEDS])
        tests[f"{p}_vs_core_economic_cost"] = t
        pv[f"{p}_vs_core_economic_cost"] = t["p"]
    t = common.paired_test([results[s]["pg_weighted_c"]["economic_cost"] for s in SEEDS], [results[s]["pg_weighted"]["economic_cost"] for s in SEEDS])
    tests["c_vs_nonc_economic_cost"] = t
    pv["c_vs_nonc_economic_cost"] = t["p"]
    for k, v in common.holm(pv).items():
        tests[k]["p_holm"] = v
    series = {p: np.mean([results[s][p]["utxo_series"] for s in SEEDS], axis=0).tolist() for p in POLICIES}
    common.save("e6_longitudinal", {"summary": summary, "tests": tests, "utxo_series_mean": series,
                                     "timeline": {"periods": len(rates), "first": stamps[0], "last": stamps[-1],
                                                  "median_rate": float(np.median(rates)),
                                                  "p90_rate": float(np.percentile(rates, 90)),
                                                  "rates_thin": rates[::24].tolist(), "stamps_thin": stamps[::24]},
                                     "per_seed": results})
    for p in POLICIES:
        print(p, round(summary[p]["economic_cost"]["mean"]), round(summary[p]["fees_paid"]["mean"]), round(summary[p]["mean_utxos"]["mean"], 1))


if __name__ == "__main__":
    main()
