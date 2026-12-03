"""Chain-analysis adversary used to measure coin-selection privacy empirically.

Instead of a hand-weighted score, we build the transaction a selection produces and ask how often
standard change-detection heuristics from the literature identify the change output:
  H1 optimal-change / unnecessary-input heuristic: an output smaller than every input is change
      (otherwise some input would have been unnecessary) [Meiklejohn'13, Ermilov'17 / BlockSci];
  H2 address-type heuristic: change reuses the input script type, the payment does not;
  H3 round-number heuristic: a round payment amount marks the other output as change.
The adversary applies H1, then H2, then H3; the first heuristic that singles out exactly one
output is its guess. We report the rate of CORRECT change identification (lower is better) and
the common-input-ownership linkage (distinct clusters merged by spending them together).
"""

from __future__ import annotations

from dataclasses import dataclass

RECIPIENT_SCRIPT_MIX = (["p2wpkh", "p2tr", "p2pkh", "p2sh"], [0.55, 0.25, 0.10, 0.10])


@dataclass
class TxView:
    input_values: list[int]
    input_scripts: list[str]
    input_clusters: list[str]
    payment_value: int
    payment_script: str
    change_value: int  # 0 = no change output
    change_script: str = "p2wpkh"


def is_round(value: int) -> bool:
    return value % 10_000 == 0


def adversary_guess(tx: TxView) -> str | None:
    """Return 'payment', 'change' or None for the output the adversary labels as change."""
    if tx.change_value <= 0:
        return None
    outputs = {"payment": (tx.payment_value, tx.payment_script), "change": (tx.change_value, tx.change_script)}
    smallest_input = min(tx.input_values)
    h1 = [k for k, (v, _) in outputs.items() if v < smallest_input]
    if len(h1) == 1:
        return h1[0]
    input_types = set(tx.input_scripts)
    if len(input_types) == 1:
        h2 = [k for k, (_, s) in outputs.items() if s in input_types]
        if len(h2) == 1:
            return h2[0]
    h3 = [k for k, (v, _) in outputs.items() if not is_round(v)]
    if len(h3) == 1 and any(is_round(v) for v, _ in outputs.values()):
        return h3[0]
    return None


def evaluate(tx: TxView) -> dict:
    guess = adversary_guess(tx)
    return {
        "has_change": tx.change_value > 0,
        "change_identified": guess == "change",
        "clusters_merged": len(set(tx.input_clusters)) - 1,
        "inputs_linked": len(tx.input_values) - 1,
    }
