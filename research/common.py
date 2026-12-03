"""Shared paths and statistics for the research experiments.

Every experiment script writes one JSON file into research/results/. Statistical tests are
paired (same seed / same payment for every method), non-parametric, and Holm-corrected.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
DATA = ROOT / "data" / "historical"
RESULTS = Path(__file__).resolve().parent / "results"
RESULTS.mkdir(exist_ok=True)
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


def save(name: str, payload: dict) -> Path:
    path = RESULTS / f"{name}.json"
    path.write_text(json.dumps(payload, indent=1, default=_default))
    return path


def load(name: str) -> dict:
    return json.loads((RESULTS / f"{name}.json").read_text())


def _default(value):
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    return str(value)


def describe(values) -> dict:
    """Mean, sd, median and a 95% t-interval half-width (plus a bootstrap CI of the mean)."""
    array = np.asarray([v for v in values if v is not None and np.isfinite(v)], dtype=float)
    n = len(array)
    if n == 0:
        return {"n": 0}
    sd = float(array.std(ddof=1)) if n > 1 else 0.0
    half = float(stats.t.ppf(0.975, n - 1) * sd / np.sqrt(n)) if n > 1 else 0.0
    rng = np.random.default_rng(0)
    if n > 1:
        boots = rng.choice(array, size=(2000, n), replace=True).mean(axis=1)
        lo, hi = np.percentile(boots, [2.5, 97.5])
    else:
        lo = hi = array[0]
    return {
        "n": n,
        "mean": float(array.mean()),
        "sd": sd,
        "median": float(np.median(array)),
        "ci95": half,
        "boot_lo": float(lo),
        "boot_hi": float(hi),
        "min": float(array.min()),
        "max": float(array.max()),
    }


def paired_test(a, b) -> dict:
    """Wilcoxon signed-rank test of a vs b plus the matched-pairs rank-biserial effect size.

    Effect size r_rb in [-1, 1]: positive means a tends to be LARGER than b.
    """
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    mask = np.isfinite(a) & np.isfinite(b)
    a, b = a[mask], b[mask]
    diff = a - b
    nonzero = diff[diff != 0]
    if len(nonzero) == 0:
        return {"n": int(len(diff)), "p": 1.0, "r_rb": 0.0, "median_diff": 0.0}
    ranks = stats.rankdata(np.abs(nonzero))
    r_plus = ranks[nonzero > 0].sum()
    r_minus = ranks[nonzero < 0].sum()
    r_rb = float((r_plus - r_minus) / (r_plus + r_minus))
    p = float(stats.wilcoxon(a, b, zero_method="wilcox").pvalue) if len(nonzero) >= 1 else 1.0
    return {"n": int(len(diff)), "p": p, "r_rb": r_rb, "median_diff": float(np.median(diff))}


def mcnemar(success_a, success_b) -> dict:
    """Exact McNemar test for paired binary outcomes."""
    a = np.asarray(success_a, dtype=bool)
    b = np.asarray(success_b, dtype=bool)
    only_a = int(np.sum(a & ~b))
    only_b = int(np.sum(~a & b))
    n = only_a + only_b
    p = float(stats.binomtest(only_a, n, 0.5).pvalue) if n else 1.0
    return {"only_a": only_a, "only_b": only_b, "p": p}


def holm(pvalues: dict[str, float]) -> dict[str, float]:
    """Holm-Bonferroni adjusted p-values."""
    items = sorted(pvalues.items(), key=lambda kv: kv[1])
    m = len(items)
    adjusted: dict[str, float] = {}
    running = 0.0
    for i, (key, p) in enumerate(items):
        running = max(running, min(1.0, (m - i) * p))
        adjusted[key] = running
    return adjusted


def wilson(successes: int, n: int) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    z = 1.96
    phat = successes / n
    denom = 1 + z**2 / n
    centre = (phat + z**2 / (2 * n)) / denom
    half = z * np.sqrt(phat * (1 - phat) / n + z**2 / (4 * n**2)) / denom
    return (float(centre - half), float(centre + half))
