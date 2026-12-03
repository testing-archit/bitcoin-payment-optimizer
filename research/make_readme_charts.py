"""README charts (docs/images/*.png), drawn from research/results/*.json.

Static PNGs because GitHub cannot render interactive charts. The palette is the validated
4-slot categorical order (blue, orange, aqua, yellow); three of the four sit below 3:1 contrast
on white, so every chart carries direct value labels and the README repeats the numbers in tables.
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

import common  # noqa: E402

OUT = common.ROOT / "docs" / "images"
OUT.mkdir(parents=True, exist_ok=True)
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, INK2, GRID = "#1f1f1f", "#5f5f5f", "#e6e6e6"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10.5, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.titleweight": "bold", "axes.titlesize": 12.5,
    "axes.titlecolor": INK, "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True, "legend.frameon": False,
    "figure.dpi": 160, "savefig.bbox": "tight", "savefig.pad_inches": 0.25,
})


def finish(fig, name, subtitle=None):
    fig.tight_layout(rect=(0, 0.04, 1, 0.95))
    if subtitle:
        fig.text(0.01, 0.0, subtitle, fontsize=8.5, color=INK2, ha="left", va="bottom")
    fig.savefig(OUT / name, facecolor="white")
    plt.close(fig)
    print("wrote", OUT / name)


def bars(ax, groups, series, values, colors, fmt="{:.0f}", ylabel="", ymax=None):
    """Grouped thin bars, 2px gaps, direct value labels."""
    n = len(series)
    width = 0.8 / n
    x = np.arange(len(groups))
    for i, (name, col) in enumerate(zip(series, colors)):
        vals = values[i]
        pos = x - 0.4 + width * (i + 0.5)
        ax.bar(pos, vals, width * 0.9, color=col, label=name, linewidth=0)
        for p, v in zip(pos, vals):
            text = fmt(v) if callable(fmt) else fmt.format(v)
            ax.text(p, v, text, ha="center", va="bottom" if v >= 0 else "top", fontsize=8, color=INK)
    ax.set_xticks(x, groups)
    ax.set_ylabel(ylabel)
    ax.grid(axis="x", visible=False)
    if ymax:
        ax.set_ylim(0, ymax)


# 1. Fee estimation: reliability-cost frontier, halving window ------------------------------
def fee_frontier():
    f = common.load("e1b_fee_frontier")
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.0), sharey=True)
    for ax, (key, title) in zip(axes, [("ordinals_dec2023", "Inscription congestion, Dec 2023"), ("halving_2024", "Halving, Apr 2024")]):
        curve = f[key]["curve"]
        ax.plot([c["success"] * 100 for c in curve], [c["cost_ratio"] for c in curve], color=BLUE, lw=2, marker="o", ms=4,
                label="Recent-window quantile (economy mode)")
        pts = f[key]["points"]
        for name, col, mk, lab, off, ha in [("paygraph_dynamic", ORANGE, "o", "PayGraph dynamic", (-10, -30), "right"),
                                            ("core_like", AQUA, "s", "Bitcoin-Core-like", (-10, 8), "right"),
                                            ("last_block_median", YELLOW, "D", "Last-block median", (10, -18), "left")]:
            p = pts[name]
            ax.scatter(p["success"] * 100, p["cost_ratio"], s=90, color=col, marker=mk, edgecolor="white", linewidth=2, zorder=5, label=lab)
            ax.annotate(f"{lab}\n{p['success']*100:.1f}% at {p['cost_ratio']:.2f}x", (p["success"] * 100, p["cost_ratio"]),
                        textcoords="offset points", xytext=off, ha=ha, fontsize=8, color=INK)
        ax.set_title(title, loc="left")
        ax.set_xlabel("Met the 3-block target (%)")
        ax.set_xlim(70, 100.5)
    axes[0].set_ylabel("Cost vs. hindsight-optimal fee (x)")
    axes[0].legend(loc="upper left", fontsize=8.5)
    fig.suptitle("Fee estimation replayed on real mainnet blocks", x=0.06, ha="left", y=0.99, fontsize=14, fontweight="bold", color=INK)
    finish(fig, "fee_frontier.png", "Each estimator saw only past blocks. Lower-right is better. Source: research/exp_fee_frontier.py")


# 2. Lightning routing on the real graph ----------------------------------------------------
def routing():
    d = common.load("e4_ln_routing")
    tiers = list(d["tiers"])
    labels = [f"{int(t)//1000:,}k sat" if int(t) < 1_000_000 else "1M sat" for t in tiers]
    names = [("cheapest", "Cheapest fee", YELLOW), ("lnd_apriori", "LND-style", AQUA), ("paygraph_up", "PayGraph-UP", BLUE),
             ("pickhardt_mpp", "Multi-part (min-cost flow)", ORANGE)]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.0))
    vals = [[d["tiers"][t]["routers"][k]["success_rate"] * 100 for t in tiers] for k, _, _ in names]
    bars(axes[0], labels, [n for _, n, _ in names], vals, [c for _, _, c in names], "{:.0f}%", "Payments delivered (%)", 112)
    axes[0].set_title("Success by payment size", loc="left")
    att = [[d["tiers"][t]["routers"][k]["attempts_success"]["mean"] for t in tiers] for k, _, _ in names[:3]]
    bars(axes[1], labels, [n for _, n, _ in names[:3]], att, [c for _, _, c in names[:3]], "{:.2f}", "Attempts per delivered payment", 3.3)
    axes[1].set_title("Single-path attempts (fewer is better)", loc="left")
    axes[0].legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), fontsize=8.5, ncol=4)
    axes[1].legend(loc="upper left", fontsize=8.5)
    fig.suptitle(f"Routing on the real Lightning graph ({d['graph']['nodes']:,} nodes, hidden balances)", x=0.06, ha="left",
                 y=0.99, fontsize=14, fontweight="bold", color=INK)
    finish(fig, "routing.png", "300 hindsight-feasible payments per size. Source: research/exp_ln_routing.py")


# 3. Coin selection against Bitcoin Core ----------------------------------------------------
def coin_selection():
    a = common.load("e3_coinselect")["analysis"]
    sizes = ["12", "50", "200"]
    labels = [f"{s} coins" for s in sizes]
    names = [("pg_weighted", "PayGraph v1 (fee-only)", YELLOW), ("core_final", "Bitcoin Core", AQUA), ("pg_waste", "PayGraph v2 (waste-aware)", BLUE)]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.0))
    waste = [[a[s]["methods"][k]["waste"]["mean"] for s in sizes] for k, _, _ in names]
    ax = axes[0]
    bars(ax, labels, [n for _, n, _ in names], waste, [c for _, _, c in names],
         lambda v: f"{v/1000:+.1f}k" if abs(v) >= 1000 else f"{v:+.0f}", "Waste (sat, lower is better)")
    ax.set_ylim(min(min(w) for w in waste) * 1.15, max(max(w) for w in waste) * 1.2)
    ax.axhline(0, color=INK2, lw=0.8)
    ax.set_title("Waste: paying for coins now vs later", loc="left")
    ident = [[a[s]["methods"][k]["change_identified"]["mean"] * 100 for s in sizes] for k, _, _ in names]
    bars(axes[1], labels, [n for _, n, _ in names], ident, [c for _, _, c in names], "{:.0f}%", "Payments the adversary linked (%)", 100)
    axes[1].set_title("Privacy: change identified by chain analysis", loc="left")
    axes[1].legend(loc="upper right", fontsize=8.5)
    fig.suptitle("Coin selection against Bitcoin Core's suite (100 wallets per size)", x=0.06, ha="left", y=0.99, fontsize=14,
                 fontweight="bold", color=INK)
    finish(fig, "coin_selection.png", "Real fee rates; adversary uses optimal-change, address-type and round-amount heuristics. Source: research/exp_coinselect.py")


# 4. Three years of real fees ---------------------------------------------------------------
def longitudinal():
    d = common.load("e6_longitudinal")
    st = d["timeline"]["stamps_thin"]
    names = [("pg_weighted", "PayGraph v1 (fee-only)", YELLOW), ("core", "Bitcoin Core", AQUA),
             ("pg_weighted_c", "v1 + consolidation advisor", ORANGE), ("pg_waste", "PayGraph v2 (waste-aware)", BLUE)]
    fig, ax = plt.subplots(figsize=(10.5, 4.0))
    for k, lab, col in names:
        series = d["utxo_series_mean"].get(k)
        if series is None:
            continue
        t = [(st[i] - st[0]) / (365.25 * 86400) for i in range(len(series))]
        ax.plot(t, series, color=col, lw=2, label=lab)
        ax.annotate(f"{series[-1]:.0f}", (t[-1], series[-1]), textcoords="offset points", xytext=(6, -3), fontsize=8.5, color=INK)
    ax.set_yscale("log")
    ax.set_xlabel("Years since Dec 2023")
    ax.set_ylabel("Coins in the wallet (mean of 30)")
    ax.legend(loc="upper left", fontsize=8.5)
    ax.set_title("Wallet fragmentation over three years of real fees", loc="left", fontsize=14)
    finish(fig, "longitudinal.png", "About 1,200 payments per wallet over 2,193 real fee periods. Source: research/exp_longitudinal.py")


if __name__ == "__main__":
    for fn in (fee_frontier, routing, coin_selection, longitudinal):
        try:
            fn()
        except (FileNotFoundError, KeyError) as exc:
            print("skipped", fn.__name__, exc)
