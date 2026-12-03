"""E1 - Fee estimators replayed block by block on real Bitcoin mainnet fee data.

Data: per-block fee ranges (min, p10, p25, p50, p75, p90, max sat/vB) of three 2016-block windows
downloaded from a public mempool.space instance (research/fetch_blocks.py).

Replay model (stated in the paper as an approximation): at decision time t (just after block
h-1 is found) an estimator sees ONLY blocks < h and returns a fee rate r for a target of k blocks.
The transaction counts as confirmed within k blocks if r >= the inclusion threshold of at least
one of blocks h..h+k-1, where a block's inclusion threshold is its 10th-percentile fee rate
(a sensitivity run uses the 25th percentile). The hindsight oracle pays exactly the minimum
threshold in that window. Overpayment = r - oracle (sat/vB) for successful decisions.
"""

from __future__ import annotations

import json
import math

import numpy as np

import common
from app.algorithms.fees.estimator import estimate_dynamic_fee, estimate_recent_window_fee
from app.core.schemas import CongestionLevel, MempoolState, Urgency
from app.simulation.mempool_generator import CONGESTION_PARAMETERS

WINDOWS = ["calm_recent", "ordinals_dec2023", "halving_2024"]
TARGETS = [1, 3, 6]
WARMUP = 288  # two days of history before the first scored decision
CORE_DECAY = 0.9952  # Bitcoin Core's medium-horizon decay
CORE_SUCCESS = 0.85  # Core's "economical" success threshold
BUCKETS = np.array([1.0 * 1.05**i for i in range(0, 160)])  # 1 .. ~2400 sat/vB, 5% spacing
MIN_RELAY = 1.0


def load_window(name: str) -> list[dict]:
    rows = json.loads((common.DATA / "fees" / f"blocks_{name}.json").read_text())
    return [r for r in rows if r.get("fee_range")]


def thresholds(rows: list[dict], percentile_index: int) -> np.ndarray:
    return np.array([max(MIN_RELAY, float(r["fee_range"][percentile_index])) for r in rows])


def window_min(thr: np.ndarray, h: int, k: int) -> float:
    return float(thr[h : h + k].min())


# --- estimators --------------------------------------------------------------------------------
def est_static(rate):
    return lambda rows, thr, h, k: rate


def est_last_median(rows, thr, h, k):
    return max(MIN_RELAY, float(rows[h - 1]["median_fee"]))


def est_core_like(rows, thr, h, k):
    """Bitcoin Core-inspired decayed history: lowest bucket whose decayed historical success
    rate (would a tx at this rate have confirmed within k blocks?) reaches 85%."""
    start = max(0, h - 1008)
    js = np.arange(start, h - k + 1)
    if len(js) == 0:
        return float(thr[h - 1])
    mins = np.array([thr[j : j + k].min() for j in js])
    ages = (h - 1) - (js + k - 1)
    weights = CORE_DECAY**ages
    total = weights.sum()
    for bucket in BUCKETS:
        if weights[mins <= bucket].sum() / total >= CORE_SUCCESS:
            return float(bucket)
    return float(BUCKETS[-1])


def _congestion(median_rate: float) -> CongestionLevel:
    if median_rate < 6:
        return CongestionLevel.LOW
    if median_rate < 20:
        return CongestionLevel.MEDIUM
    return CongestionLevel.HIGH


def est_paygraph(rows, thr, h, k):
    """The unmodified PayGraph dynamic estimator, fed a fee distribution built from the
    percentiles of the last six blocks (the only mempool view available in a replay)."""
    recent = rows[max(0, h - 6) : h]
    distribution = [float(v) for r in recent for v in r["fee_range"][1:6]]
    median = float(np.median([r["median_fee"] for r in recent]))
    level = _congestion(median)
    state = MempoolState(
        backlog_vbytes=int(CONGESTION_PARAMETERS[level]["backlog"]),
        congestion_level=level,
        low_priority_fee_rate=max(1.0, float(np.percentile(distribution, 10))),
        medium_priority_fee_rate=max(1.0, median),
        high_priority_fee_rate=max(1.0, float(np.percentile(distribution, 90))),
        fee_rate_distribution=[max(1.0, d) for d in distribution],
        historical_congestion_trend=[],
    )
    urgency = Urgency.URGENT if k == 1 else Urgency.NORMAL
    return float(estimate_dynamic_fee(state, 141, urgency, k).recommended_fee_rate_sat_vb)


def est_paygraph_rw(rows, thr, h, k):
    """PayGraph-RW (proposed): the shipped backend estimator (economy mode), fed the blocks
    before h. Identical to the research version it replaced."""
    if h - k + 1 <= 0:
        return float(thr[h - 1])
    return estimate_recent_window_fee(list(thr[:h]), k, 0.90, 72)


ESTIMATORS = {
    "static_5": est_static(5.0),
    "static_10": est_static(10.0),
    "last_block_median": est_last_median,
    "core_like": est_core_like,
    "paygraph_dynamic": est_paygraph,
    "paygraph_rw": est_paygraph_rw,
}


def replay(rows, thr, k):
    out = {name: {"success": [], "overpay": [], "rate": [], "oracle": []} for name in ESTIMATORS}
    for h in range(WARMUP, len(rows) - k):
        oracle = window_min(thr, h, k)
        for name, fn in ESTIMATORS.items():
            r = fn(rows, thr, h, k)
            ok = r >= oracle
            out[name]["success"].append(ok)
            out[name]["rate"].append(r)
            out[name]["oracle"].append(oracle)
            out[name]["overpay"].append(r - oracle)
    return out


def summarize(raw):
    summary = {}
    for name, d in raw.items():
        s = np.array(d["success"])
        over = np.array(d["overpay"])
        oracle = np.array(d["oracle"])
        rate = np.array(d["rate"])
        lo, hi = common.wilson(int(s.sum()), len(s))
        summary[name] = {
            "decisions": len(s),
            "success_rate": float(s.mean()),
            "success_ci": [lo, hi],
            "mean_rate": float(rate.mean()),
            "mean_oracle": float(oracle.mean()),
            "overpay_sat_vb_success": common.describe(over[s]),
            "overpay_pct_success": float(np.mean(over[s] / oracle[s]) * 100) if s.any() else None,
            "cost_ratio_to_oracle": float(rate.sum() / oracle.sum()),
            "fee_for_141vb_sat": float(rate.mean() * 141),
        }
    return summary


def main():
    result = {"config": {"targets": TARGETS, "warmup": WARMUP, "threshold": "p10 (sensitivity p25)",
                         "core_decay": CORE_DECAY, "core_success": CORE_SUCCESS}, "windows": {}}
    for window in WINDOWS:
        rows = load_window(window)
        meta = {
            "blocks": len(rows),
            "first_height": rows[0]["height"],
            "last_height": rows[-1]["height"],
            "first_time": rows[0]["timestamp"],
            "last_time": rows[-1]["timestamp"],
            "median_of_block_medians": float(np.median([r["median_fee"] for r in rows])),
            "p90_of_block_medians": float(np.percentile([r["median_fee"] for r in rows], 90)),
        }
        per_target = {}
        for pct_index, label in [(1, "p10"), (2, "p25")]:
            thr = thresholds(rows, pct_index)
            for k in TARGETS:
                raw = replay(rows, thr, k)
                summary = summarize(raw)
                tests = {}
                if label == "p10":
                    base = np.array(raw["paygraph_rw"]["rate"])
                    for other in ["core_like", "paygraph_dynamic", "last_block_median", "static_10"]:
                        tests[f"rw_vs_{other}_rate"] = common.paired_test(base, raw[other]["rate"])
                        tests[f"rw_vs_{other}_success"] = common.mcnemar(raw["paygraph_rw"]["success"], raw[other]["success"])
                    adj = common.holm({k2: v["p"] for k2, v in tests.items()})
                    for k2 in tests:
                        tests[k2]["p_holm"] = adj[k2]
                per_target[f"{label}_k{k}"] = {"summary": summary, "tests": tests}
                if label == "p10" and k == 3:
                    # keep a thinned time series for plotting
                    thin = slice(0, None, 12)
                    meta["series_k3"] = {
                        "height": [rows[h]["height"] for h in range(WARMUP, len(rows) - k)][thin],
                        "oracle": raw["core_like"]["oracle"][thin],
                        "core_like": raw["core_like"]["rate"][thin],
                        "paygraph_dynamic": raw["paygraph_dynamic"]["rate"][thin],
                        "paygraph_rw": raw["paygraph_rw"]["rate"][thin],
                    }
        result["windows"][window] = {"meta": meta, "results": per_target}
        print(window, "done", flush=True)
    common.save("e1_fee_replay", result)


if __name__ == "__main__":
    main()
