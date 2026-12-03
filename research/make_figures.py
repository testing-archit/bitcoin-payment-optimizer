"""Turn research/results/*.json into LaTeX tables and pgfplots data under paper/generated/.
Every number in the paper's tables and figures comes from here, never typed by hand."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import numpy as np

import common

OUT = common.ROOT / "paper" / "generated"
OUT.mkdir(parents=True, exist_ok=True)


def w(name, text):
    (OUT / name).write_text(text)


def fmt(x, d=1):
    if x is None:
        return "--"
    return f"{x:,.{d}f}"


def pval(p):
    if p is None:
        return "--"
    if p < 0.001:
        return "$<$0.001"
    return f"{p:.3f}"


macros = {}


_DIGITS = dict(zip("0123456789", ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]))


def macro(name, value):
    """LaTeX command names may only contain letters: spell digits out, drop the rest."""
    clean = "".join(_DIGITS.get(ch, ch) for ch in name if ch.isalnum())
    macros[clean] = value


# --- E1 fee replay -------------------------------------------------------------------------------
def fee_tables():
    d = common.load("e1_fee_replay")
    names = {"static_10": "Static 10 sat/vB", "last_block_median": "Last-block median",
             "core_like": "Core-like (decayed, 85\\%)", "paygraph_dynamic": "PayGraph dynamic",
             "paygraph_rw": "PayGraph-RW (q=0.9)"}
    wlabel = {"calm_recent": "Calm", "ordinals_dec2023": "Inscriptions", "halving_2024": "Halving"}
    lines = []
    for wkey, wl in wlabel.items():
        res = d["windows"][wkey]["results"]["p10_k3"]["summary"]
        first = True
        for key, label in names.items():
            s = res[key]
            lo, hi = s["success_ci"]
            lines.append(f"{wl if first else ''} & {label} & {fmt(s['success_rate']*100)} & [{fmt(lo*100)}, {fmt(hi*100)}] & {fmt(s['mean_rate'])} & {fmt(s['cost_ratio_to_oracle'], 2)} \\\\")
            first = False
        lines.append("\\midrule")
    w("tab_fee.tex", "\n".join(lines[:-1]) + "\n")
    meta = {k: d["windows"][k]["meta"] for k in wlabel}
    for k, m in meta.items():
        macro(f"fee{k.replace('_', '').replace('2023','').replace('2024','')}start", str(m["first_height"]))
    # k-sensitivity summary for text
    for wkey in wlabel:
        for k in (1, 3, 6):
            s = d["windows"][wkey]["results"][f"p10_k{k}"]["summary"]
            macro(f"pg{wkey.split('_')[0]}k{k}", fmt(s["paygraph_dynamic"]["success_rate"] * 100))
            macro(f"core{wkey.split('_')[0]}k{k}", fmt(s["core_like"]["success_rate"] * 100))
    # frontier plot data
    f = common.load("e1b_fee_frontier")
    for wkey in wlabel:
        rows = ["success cost"] + [f"{c['success']*100:.2f} {c['cost_ratio']:.3f}" for c in f[wkey]["curve"]]
        w(f"frontier_{wkey}.dat", "\n".join(rows) + "\n")
        pts = ["name success cost"] + [f"{n} {p['success']*100:.2f} {p['cost_ratio']:.3f}" for n, p in f[wkey]["points"].items() if not n.startswith("static")]
        w(f"frontier_points_{wkey}.dat", "\n".join(pts) + "\n")
    # timeline of the halving window
    series = d["windows"]["halving_2024"]["meta"]["series_k3"]
    rows = ["height oracle core pg"] + [f"{h} {o:.1f} {c:.1f} {p:.1f}" for h, o, c, p in zip(series["height"], series["oracle"], series["core_like"], series["paygraph_dynamic"])]
    w("fee_timeline_halving.dat", "\n".join(rows) + "\n")


# --- E3 coin selection ---------------------------------------------------------------------------
def coin_tables():
    a = common.load("e3_coinselect")["analysis"]
    names = {"pg_greedy": "PayGraph Greedy", "pg_bnb": "PayGraph BnB", "pg_weighted": "PayGraph Weighted",
             "core_bnb": "Core BnB$^\\dagger$", "core_knapsack": "Core Knapsack", "core_srd": "Core SRD",
             "core_final": "Core (min-waste pick)", "pg_waste0": "PG Waste-aware, $c_p{=}0$",
             "pg_waste": "PG Waste-aware (v2)"}
    lines = []
    for size in ["12", "50", "200"]:
        b = a[size]
        first = True
        for key, label in names.items():
            m = b["methods"][key]
            g = lambda k: m[k].get("mean") if m[k].get("n") else None
            lines.append(f"{size if first else ''} & {label} & {m['feasible']} & {fmt(g('fee_sat'),0)} & {fmt(g('waste'),0)} & {fmt(g('inputs'),2)} & {fmt(g('has_change')*100 if g('has_change') is not None else None,0)} & {fmt(g('change_identified')*100 if g('change_identified') is not None else None,0)} \\\\")
            first = False
        lines.append("\\midrule")
    w("tab_coin.tex", "\n".join(lines[:-1]) + "\n")
    for size in ["12", "50", "200"]:
        b = a[size]
        fee_pg = b["methods"]["pg_weighted"]["fee_sat"]["mean"]
        fee_core = b["methods"]["core_final"]["fee_sat"]["mean"]
        macro(f"coinfeesave{['a','b','c'][['12','50','200'].index(size)]}", fmt((fee_core - fee_pg) / fee_core * 100))
        macro(f"coinbnbci{['a','b','c'][['12','50','200'].index(size)]}", fmt(b["methods"]["pg_bnb"]["change_identified"]["mean"] * 100, 0))
        macro(f"corefinalci{['a','b','c'][['12','50','200'].index(size)]}", fmt(b["methods"]["core_final"]["change_identified"]["mean"] * 100, 0))
        tag = ['a', 'b', 'c'][['12', '50', '200'].index(size)]
        for key in ("pg_waste", "pg_waste0", "core_final"):
            m = b["methods"][key]
            macro(f"w{key.replace('_', '').replace('0', 'zero')}waste{tag}", fmt(m["waste"]["mean"], 0))
            macro(f"w{key.replace('_', '').replace('0', 'zero')}ci{tag}", fmt(m["change_identified"]["mean"] * 100, 0))
            macro(f"w{key.replace('_', '').replace('0', 'zero')}fee{tag}", fmt(m["fee_sat"]["mean"], 0))


# --- E10 synthetic head-to-head ------------------------------------------------------------------
def h2h_table():
    d = common.load("e10_synthetic")
    labels = {"low_congestion_high_liquidity": "Low cong., high liq.", "low_congestion_low_liquidity": "Low cong., low liq.",
              "high_congestion_high_liquidity": "High cong., high liq.", "high_congestion_low_liquidity": "High cong., low liq.",
              "small_payment": "Small payment", "large_payment": "Large payment", "urgent_payment": "Urgent payment",
              "privacy_sensitive_payment": "Privacy-sensitive"}
    lines = []
    for p, lab in labels.items():
        b = d["head_to_head"][p]["baselines"]
        cells = []
        for k in ["traditional", "modern_onchain", "ln_cheapest"]:
            v = b[k]
            cells.append(f"{v['wins']}/{v['ties']}/{v['losses']}")
            cells.append(f"{fmt(v['fee_saved_pct']['mean'],0)}")
            cells.append(f"{fmt(v['success_gain_pp']['mean'],1)}")
        lines.append(f"{lab} & " + " & ".join(cells) + " \\\\")
    w("tab_h2h.tex", "\n".join(lines) + "\n")
    fr = d["fee_routing"]["low_congestion_high_liquidity"]
    macro("dijfee", fmt(fr["dijkstra_fee"]["mean"]))
    macro("bfsfee", fmt(fr["bfs_fee"]["mean"]))
    macro("dijp", f"{fr['routing_fee_test']['p']:.2f}")
    lines = []
    for name, m in d["ml"]["models"].items():
        cv = m["cross_validation"]
        lines.append(f"{name} & {m['roc_auc']:.3f} & {cv['roc_auc_mean']:.3f}$\\pm${cv['roc_auc_std']:.3f} & {m['f1']:.3f} & {m['brier_score']:.3f} & {m['expected_calibration_error']:.3f} \\\\")
    w("tab_ml_synth.tex", "\n".join(lines) + "\n")


def tierlab(tier):
    t = int(tier)
    return f"{t // 1_000_000}M" if t >= 1_000_000 else f"{t // 1000}k"


# --- E4 Lightning routing ------------------------------------------------------------------------
def ln_tables():
    d = common.load("e4_ln_routing")
    names = {"bfs": "BFS (fewest hops)", "cheapest": "Cheapest fee", "lnd_apriori": "LND-style apriori",
             "paygraph_v1": "PayGraph v1 (normalized)", "paygraph_up": "PayGraph-UP (proposed)",
             "paygraph_ml": "PayGraph-UP + ML re-rank", "pickhardt_mpp": "Pickhardt MPP (min-cost flow)"}
    lines = []
    for tier, b in d["tiers"].items():
        first = True
        for key, label in names.items():
            r = b["routers"][key]
            lo, hi = r["success_ci"]
            att = r["attempts_success"]
            fee = r["fee_ppm_success"]
            t = b["tests"].get(f"up_vs_{key}_success")
            lines.append(f"{tierlab(tier)} & {label} & {fmt(r['success_rate']*100)} & [{fmt(lo*100,0)}, {fmt(hi*100,0)}] & {fmt(att.get('mean'),2)} & {fmt(fee.get('median'),0)} & {pval(t['p_holm']) if t else '--'} \\\\".replace(f"{tierlab(tier)} &", f"{tierlab(tier)} &" if first else " &", 1))
            first = False
        lines.append(f"\\multicolumn{{7}}{{l}}{{\\footnotesize Feasible in hindsight: {fmt(b['hindsight_feasible_share']*100,0)}\\% of sampled pairs; single path feasible: {fmt(b['single_path_feasible_share']*100,0)}\\% of kept payments}} \\\\")
        lines.append("\\midrule")
    w("tab_ln.tex", "\n".join(lines[:-1]) + "\n")
    for i, (tier, b) in enumerate(d["tiers"].items()):
        tag = "abc"[i]
        macro(f"lnfeas{tag}", fmt(b["hindsight_feasible_share"] * 100, 0))
        macro(f"lnsp{tag}", fmt(b["single_path_feasible_share"] * 100, 0))
        for key, r in b["routers"].items():
            macro(f"ln{tag}{key}succ", fmt(r["success_rate"] * 100))
            macro(f"ln{tag}{key}att", fmt(r["attempts_success"].get("mean"), 2))
            macro(f"ln{tag}{key}ppm", fmt(r["fee_ppm_success"].get("median"), 0))
            macro(f"ln{tag}{key}ms", fmt(r["ms"]["median"], 0))
    g = d["graph"]
    macro("lnnodes", f"{g['nodes']:,}")
    macro("lnchannels", f"{g['channels']:,}")
    macro("lnscc", f"{g['largest_scc_nodes']:,}")
    macro("lncapbtc", fmt(g["capacity_proxy_total_btc"], 0))
    macro("lnppm", fmt(g["ppm_median"], 0))
    macro("mlauc", f"{d['ml']['holdout_auc']:.3f}")
    macro("mlbrier", f"{d['ml']['holdout_brier']:.3f}")
    macro("mlattempts", f"{d['ml']['attempts_logged']:,}")
    rows = ["tier " + " ".join(names)]
    for tier, b in d["tiers"].items():
        rows.append(f"{int(tier)//1000} " + " ".join(f"{b['routers'][k]['success_rate']*100:.2f}" for k in names))
    w("ln_success.dat", "\n".join(rows) + "\n")


# --- E6 longitudinal ------------------------------------------------------------------------------
def long_tables():
    d = common.load("e6_longitudinal")
    names = {"pg_greedy": "Largest-first", "pg_weighted": "PG Weighted", "core": "Core suite",
             "pg_weighted_c": "PG Weighted + consol.", "pg_waste": "PG Waste-aware (v2)"}
    lines = []
    for key, label in names.items():
        s = d["summary"][key]
        lines.append(f"{label} & {fmt(s['payment_fees']['mean']/1e3,0)} & {fmt(s['consolidation_fees']['mean']/1e3,0)} & {fmt(s['mean_utxos']['mean'],0)} & {fmt(s['final_utxos']['mean'],0)} & {fmt(s['economic_cost']['mean']/1e3,0)}$\\pm${fmt(s['economic_cost']['ci95']/1e3,0)} & {fmt(s['economic_cost_p90']['mean']/1e3,0)} \\\\")
    w("tab_long.tex", "\n".join(lines) + "\n")
    series = d["utxo_series_mean"]
    n = len(series["core"])
    stamps = d["timeline"]["stamps_thin"][:n]
    rows = ["t " + " ".join(names)]
    for i in range(n):
        years = (stamps[i] - stamps[0]) / (365.25 * 86400)
        rows.append(f"{years:.3f} " + " ".join(f"{series[k][i]:.1f}" for k in names))
    w("long_utxos.dat", "\n".join(rows) + "\n")
    rates = d["timeline"]["rates_thin"]
    st = d["timeline"]["stamps_thin"]
    w("long_rates.dat", "t rate\n" + "\n".join(f"{(st[i]-st[0])/(365.25*86400):.3f} {rates[i]:.1f}" for i in range(len(rates))) + "\n")
    macro("longmedianrate", fmt(d["timeline"]["median_rate"], 1))
    macro("longperiods", f"{d['timeline']['periods']:,}")
    for k, t in d["tests"].items():
        macro("p" + k.replace("_", ""), pval(t.get("p_holm", t["p"])))
    for key, s in d["summary"].items():
        macro(f"long{key}cost", fmt(s["economic_cost"]["mean"] / 1e3, 0))
        macro(f"long{key}costp", fmt(s["economic_cost_p90"]["mean"] / 1e3, 0))
        macro(f"long{key}final", fmt(s["final_utxos"]["mean"], 0))
        macro(f"long{key}cons", fmt(s["consolidations"]["mean"], 1))
    macro("longpninetyrate", fmt(d["timeline"]["p90_rate"], 0))


# --- E7 scaling ------------------------------------------------------------------------------------
def scaling_data():
    d = common.load("e7_scaling")
    rows = ["n greedy bnb weighted core waste"]
    for size, v in d["wallet"].items():
        rows.append(f"{size} " + " ".join(f"{v[k]['median']:.4f}" for k in ["pg_greedy", "pg_bnb", "pg_weighted", "core_suite", "pg_waste"]))
    w("scale_wallet.dat", "\n".join(rows) + "\n")
    rows = ["n single cand mpp"]
    for size, v in d["graph"].items():
        rows.append(f"{size} " + " ".join(f"{v[k]['median']:.2f}" for k in ["single_path", "candidates_k5", "mpp_round"]))
    w("scale_graph.dat", "\n".join(rows) + "\n")


# --- E9 sensitivity ------------------------------------------------------------------------------------
def sens_data():
    d = common.load("e9_sensitivity")
    rows = ["w cost failure latency privacy"]
    by = d["lightning_share_by_weight"]
    for i in range(len(by["cost"])):
        rows.append(f"{by['cost'][i]['w']:.1f} " + " ".join(f"{by[k][i]['lightning_share']*100:.1f}" for k in ["cost", "failure", "latency", "privacy"]))
    w("sens_weights.dat", "\n".join(rows) + "\n")
    macro("sensdistinct", fmt(d["distinct_winners"]["mean"], 2))
    macro("sensagree", fmt(d["agree_with_balanced"]["mean"] * 100, 1))
    macro("senspareto", fmt(d["pareto_size"]["mean"], 2))


# --- E8 testnet ---------------------------------------------------------------------------------------
def testnet_table():
    path = common.RESULTS / "testnet_campaign.jsonl"
    rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    ok = [r for r in rows if "actual_vsize" in r]
    old = [json.loads(l) for l in (common.ROOT / "data/generated/testnet_transactions.jsonl").read_text().splitlines()[:2]]
    groups = defaultdict(list)
    for r in ok:
        key = (r.get("recipient", "p2wpkh"), bool(r.get("change", True)) if "fan-out" not in r["shape"] else "fan")
        groups[key].append(r["actual_vsize"] - r["model_vbytes"])
    lines = []
    label = {"p2wpkh": "P2WPKH", "p2tr": "P2TR (Taproot)", "p2pkh": "P2PKH (legacy)", "p2sh": "P2SH-P2WPKH"}
    for (rtype, ch), errs in sorted(groups.items(), key=lambda kv: (str(kv[0][1]), kv[0][0])):
        kind = "fan-out (2--12 outputs)" if ch == "fan" else ("with change" if ch else "changeless")
        lines.append(f"{label.get(rtype, rtype)} & {kind} & {len(errs)} & {min(errs):+d} & {max(errs):+d} & {np.mean(errs):+.1f} \\\\")
    w("tab_testnet.tex", "\n".join(lines) + "\n")
    errs = [r["actual_vsize"] - r["model_vbytes"] for r in ok]
    rel = [abs(r["actual_vsize"] - r["model_vbytes"]) / r["actual_vsize"] * 100 for r in ok]
    macro("tncount", str(len(ok) + len(old)))
    macro("tncampaign", str(len(ok)))
    macro("tnerrors", str(len([r for r in rows if "error" in r])))
    macro("tnmae", fmt(float(np.mean(np.abs(errs))), 2))
    macro("tnmape", fmt(float(np.mean(rel)), 2))
    macro("tnexact", str(sum(e == 0 for e in errs)))
    p2w = [r for r in ok if r.get("recipient") in ("p2wpkh", "p2sh")]
    macro("tnwithinone", str(sum(abs(r["actual_vsize"] - r["model_vbytes"]) <= 1 for r in p2w)))
    macro("tnpwcount", str(len(p2w)))
    feerates = [r["actual_fee_rate_sat_vb"] / r["requested_fee_rate_sat_vb"] for r in ok]
    macro("tnminrateratio", fmt(min(feerates), 3))
    txs = [r["txid"] for r in ok]
    (OUT / "testnet_txids.txt").write_text("\n".join(txs) + "\n")


def main():
    for fn in [fee_tables, coin_tables, h2h_table, ln_tables, long_tables, scaling_data, sens_data, testnet_table]:
        try:
            fn()
        except FileNotFoundError as exc:
            print("skipped", fn.__name__, exc)
    text = "\n".join(f"\\newcommand{{\\{k}}}{{{v}}}" for k, v in sorted(macros.items()))
    w("numbers.tex", text + "\n")
    print(f"{len(macros)} macros, files: {sorted(p.name for p in OUT.iterdir())}")


if __name__ == "__main__":
    main()
