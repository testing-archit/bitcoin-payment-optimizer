"""E3 - Coin selection: PayGraph selectors vs Bitcoin Core's suite, with a chain-analysis adversary.

Design: 100 seeds x 3 wallet sizes (12 / 50 / 200 UTXOs). For each seed the fee rate is drawn from
the REAL 3-year history of block median fee rates (data/historical/fees/feerates_3y.json), the
payment amount is log-uniform in [10k, 2M] sat (rounded to 10k sat with probability 0.5, as many
real payments are), and the recipient script type follows a realistic mix. Every method sees the
identical wallet, amount and fee rate. Fee, inputs, change, Core's waste metric, the adversary's
change-identification rate and cluster linkage are reported, with paired Wilcoxon / McNemar tests
(Holm-corrected) against Core's final choice.
"""

from __future__ import annotations

import json
from math import ceil
from time import perf_counter

import numpy as np

import common
import core_coinselect as core
import privacy
from app.algorithms.fees.size_model import evaluate_selection, estimate_privacy_risk
from app.algorithms.utxo.branch_and_bound import branch_and_bound_select
from app.algorithms.utxo.greedy import greedy_select
from app.algorithms.utxo.waste_aware import waste_aware_select
from app.algorithms.utxo.weighted_optimizer import weighted_select
from app.simulation.wallet_generator import WalletGenerationConfig, generate_wallet

SEEDS = range(1, 101)
SIZES = {12: 1_500_000, 50: 6_000_000, 200: 25_000_000}


def real_fee_rates() -> np.ndarray:
    rows = json.loads((common.DATA / "fees" / "feerates_3y.json").read_text())
    return np.array([max(1.0, float(r["avgFee_50"])) for r in rows])


def tx_metrics(utxos, payment, feerate, recipient_script, rng_round):
    feasible, vb, fee, change = evaluate_selection(utxos, payment, feerate)
    if not feasible:
        return None
    view = privacy.TxView(
        input_values=[u.value_sat for u in utxos],
        input_scripts=[u.script_type for u in utxos],
        input_clusters=[u.cluster_id for u in utxos],
        payment_value=payment,
        payment_script=recipient_script,
        change_value=change,
        change_script=utxos[0].script_type,  # wallets reuse their own script type for change
    )
    adv = privacy.evaluate(view)
    # Core waste with the shared accounting (long-term feerate 10 sat/vB)
    timing = sum(ceil(core.input_vb(u) * feerate) - ceil(core.input_vb(u) * core.LONG_TERM_FEERATE) for u in utxos)
    excess_or_change = core.cost_of_change(feerate) if change > 0 else fee - ceil(vb * feerate)
    return {
        "fee_sat": fee,
        "inputs": len(utxos),
        "change_sat": change,
        "has_change": int(change > 0),
        "waste": timing + excess_or_change,
        "privacy_heuristic": estimate_privacy_risk(utxos, change),
        "change_identified": int(adv["change_identified"]),
        "clusters_merged": adv["clusters_merged"],
    }


def run():
    fee_history = real_fee_rates()
    records = []
    for size, balance in SIZES.items():
        for seed in SEEDS:
            rng = np.random.default_rng(seed * 1000 + size)
            wallet = generate_wallet(WalletGenerationConfig(size, balance), rng)
            feerate = float(rng.choice(fee_history))
            payment = int(np.exp(rng.uniform(np.log(10_000), np.log(min(2_000_000, balance * 0.6)))))
            if rng.random() < 0.5:
                payment = max(10_000, round(payment, -4))
            scripts, probs = privacy.RECIPIENT_SCRIPT_MIX
            recipient = str(rng.choice(scripts, p=probs))
            row = {"size": size, "seed": seed, "feerate": feerate, "payment": payment, "methods": {}}
            ours = {
                "pg_greedy": lambda: greedy_select(wallet, payment, feerate),
                "pg_bnb": lambda: branch_and_bound_select(wallet, payment, feerate),
                "pg_weighted": lambda: weighted_select(wallet, payment, feerate),
            }
            for name, fn in ours.items():
                t0 = perf_counter()
                res = fn()
                ms = (perf_counter() - t0) * 1000
                m = tx_metrics(res.selected_utxos, payment, feerate, recipient, rng) if res.feasible else None
                if m:
                    m["runtime_ms"] = ms
                row["methods"][name] = m
            core_rng = np.random.default_rng(seed)
            t0 = perf_counter()
            individual, final = core.select_all(wallet, payment, feerate, core_rng)
            core_ms = (perf_counter() - t0) * 1000
            for name in ["core_bnb", "core_knapsack", "core_srd", "core_coingrinder"]:
                sel = individual.get(name)
                row["methods"][name] = tx_metrics([c.utxo for c in sel.coins], payment, feerate, recipient, rng) if sel else None
            m = tx_metrics([c.utxo for c in final.coins], payment, feerate, recipient, rng) if final else None
            if m:
                m["runtime_ms"] = core_ms
                m["picked"] = final.algorithm
            row["methods"]["core_final"] = m
            # PayGraph v2 (added after this comparison): evaluated last, with its own RNG, so the
            # earlier methods' results are unchanged.
            v2_rng = np.random.default_rng(seed * 7919 + size)
            for name, fn in {
                "pg_waste": lambda: waste_aware_select(wallet, payment, feerate, seed=seed),
                "pg_waste0": lambda: waste_aware_select(wallet, payment, feerate, seed=seed, change_privacy_cost_sat=0),
            }.items():
                t0 = perf_counter()
                res = fn()
                ms = (perf_counter() - t0) * 1000
                m = tx_metrics(res.selected_utxos, payment, feerate, recipient, v2_rng) if res.feasible else None
                if m:
                    m["runtime_ms"] = ms
                row["methods"][name] = m
            records.append(row)
        print("size", size, "done", flush=True)
    return records


def analyse(records):
    methods = ["pg_greedy", "pg_bnb", "pg_weighted", "pg_waste", "pg_waste0", "core_bnb", "core_knapsack", "core_srd", "core_coingrinder", "core_final"]
    metrics = ["fee_sat", "inputs", "change_sat", "has_change", "waste", "privacy_heuristic", "change_identified", "clusters_merged", "runtime_ms"]
    out = {}
    for size in SIZES:
        rows = [r for r in records if r["size"] == size]
        block = {"n": len(rows), "methods": {}, "tests": {}}
        for m in methods:
            vals = [r["methods"][m] for r in rows]
            ok = [v for v in vals if v]
            block["methods"][m] = {"feasible": len(ok), **{k: common.describe([v[k] for v in ok if k in v]) for k in metrics}}
        picks = [r["methods"]["core_final"]["picked"] for r in rows if r["methods"]["core_final"]]
        block["core_final_picks"] = {p: picks.count(p) for p in set(picks)}
        both = [r for r in rows if r["methods"]["core_final"] and all(r["methods"][m] for m in ["pg_greedy", "pg_bnb", "pg_weighted", "pg_waste", "pg_waste0"])]
        pvals = {}
        for m in ["pg_greedy", "pg_bnb", "pg_weighted", "pg_waste", "pg_waste0"]:
            for k in ["fee_sat", "waste", "inputs"]:
                t = common.paired_test([r["methods"][m][k] for r in both], [r["methods"]["core_final"][k] for r in both])
                block["tests"][f"{m}_vs_core_{k}"] = t
                pvals[f"{m}_vs_core_{k}"] = t["p"]
            t = common.mcnemar([r["methods"][m]["change_identified"] for r in both], [r["methods"]["core_final"]["change_identified"] for r in both])
            block["tests"][f"{m}_vs_core_change_identified"] = t
            pvals[f"{m}_vs_core_change_identified"] = t["p"]
        adj = common.holm(pvals)
        for k, v in adj.items():
            block["tests"][k]["p_holm"] = v
        out[str(size)] = block
    return out


def main():
    records = run()
    common.save("e3_coinselect", {"analysis": analyse(records), "records": records})


if __name__ == "__main__":
    main()
