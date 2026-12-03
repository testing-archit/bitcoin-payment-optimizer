"""E1b - Cost/reliability frontier: sweep the recent-window quantile q (and window length) and
place every estimator's (success rate, cost relative to the hindsight oracle) against it."""

import numpy as np

import common
import exp_fee_replay as fr

QS = [0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.93, 0.95, 0.97, 0.98, 0.99]


def main():
    out = {}
    for window in fr.WINDOWS:
        rows = fr.load_window(window)
        thr = fr.thresholds(rows, 1)
        k = 3
        hs = range(fr.WARMUP, len(rows) - k)
        oracle = np.array([fr.window_min(thr, h, k) for h in hs])
        hist = {}
        for h in hs:
            js = np.arange(max(0, h - 72 - k + 1), h - k + 1)
            hist[h] = np.array([thr[j:j + k].min() for j in js])
        curve = []
        for q in QS:
            rate = np.array([max(1.0, np.quantile(hist[h], q)) for h in hs])
            curve.append({"q": q, "success": float(np.mean(rate >= oracle)), "cost_ratio": float(rate.sum() / oracle.sum())})
        points = {}
        for name, fn in fr.ESTIMATORS.items():
            rate = np.array([fn(rows, thr, h, k) for h in hs])
            points[name] = {"success": float(np.mean(rate >= oracle)), "cost_ratio": float(rate.sum() / oracle.sum())}
        out[window] = {"curve": curve, "points": points}
        print(window, flush=True)
    common.save("e1b_fee_frontier", out)


if __name__ == "__main__":
    main()
