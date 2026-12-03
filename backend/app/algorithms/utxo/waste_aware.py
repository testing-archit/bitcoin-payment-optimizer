"""Waste- and change-privacy-aware UTXO selection (PayGraph v2).

The evaluation against Bitcoin Core (paper, RQ2-RQ3) showed two gaps in the original selectors:
they minimised today's fee only, so they fragmented wallets (Core's waste metric does not), and
they almost always created change, which a chain-analysis adversary identified in up to 85% of
payments. This selector closes both gaps:

* Candidates: Bitcoin Core's suite (BnB, Knapsack, SRD, CoinGrinder), PayGraph's bounded
  enumeration of minimal fee-covered subsets, and largest-first Greedy. Every candidate is
  re-scored with PayGraph's one accounting (`evaluate_selection`), so no source is favoured.
* Objective: Core's waste (the cost of spending these inputs now rather than at the long-term
  fee rate, plus the cost of change or the excess paid to miners) plus a change-privacy penalty
  in satoshis for transactions that create change.

With penalty 0 this is Core's choice over a superset of Core's candidates, so its waste is never
higher than Core's on the same candidates; a positive penalty trades a bounded amount of waste for
changeless (unlinkable-change) transactions.
"""

from __future__ import annotations

from math import ceil
from time import perf_counter

import numpy as np

from app.algorithms.fees.size_model import _input_vbytes, estimate_vbytes, evaluate_selection
from app.algorithms.utxo import core_suite
from app.algorithms.utxo.common import EnumerationLimits, build_result, eligible_utxos, enumerate_feasible_subsets
from app.algorithms.utxo.greedy import greedy_select
from app.core.constants import DEFAULT_TRANSACTION_VBYTES
from app.core.schemas import UTXO, UTXOSelectionResult

DEFAULT_LONG_TERM_FEE_RATE = core_suite.LONG_TERM_FEERATE


def change_cost_sat(fee_rate_sat_vb: float, long_term_fee_rate: float) -> int:
    """Cost of a change output: creating it now plus spending it later at the long-term rate."""
    return ceil(DEFAULT_TRANSACTION_VBYTES["p2wpkh_output"] * fee_rate_sat_vb) + ceil(
        DEFAULT_TRANSACTION_VBYTES["p2wpkh_input"] * long_term_fee_rate
    )


def selection_waste(
    selection: list[UTXO],
    payment_amount_sat: int,
    fee_rate_sat_vb: float,
    long_term_fee_rate: float = DEFAULT_LONG_TERM_FEE_RATE,
    recipient_script_type: str | None = None,
) -> float | None:
    """Core's waste metric under PayGraph's accounting; None if the selection is infeasible."""
    feasible, _, fee, change = evaluate_selection(selection, payment_amount_sat, fee_rate_sat_vb, recipient_script_type)
    if not feasible:
        return None
    timing = sum(
        ceil(_input_vbytes(u.script_type) * fee_rate_sat_vb) - ceil(_input_vbytes(u.script_type) * long_term_fee_rate)
        for u in selection
    )
    if change > 0:
        return float(timing + change_cost_sat(fee_rate_sat_vb, long_term_fee_rate))
    base_fee = ceil(estimate_vbytes(selection, 1, recipient_script_type=recipient_script_type) * fee_rate_sat_vb)
    return float(timing + (fee - base_fee))  # excess paid to miners


def waste_aware_select(
    utxos: list[UTXO],
    payment_amount_sat: int,
    fee_rate_sat_vb: float,
    *,
    long_term_fee_rate: float = DEFAULT_LONG_TERM_FEE_RATE,
    change_privacy_cost_sat: float | None = None,
    recipient_script_type: str | None = None,
    seed: int = 0,
    max_search_nodes: int = 20_000,
    timeout_seconds: float = 0.5,
    maximum_utxo_set_size: int = 18,
) -> UTXOSelectionResult:
    """Pick the candidate minimising waste + change-privacy penalty (both in satoshis).

    `change_privacy_cost_sat` defaults to the cost of the change output itself, i.e. a
    transaction with change is charged its change cost twice: once as waste, once for privacy.
    Pass 0 to reproduce Core's pure lowest-waste choice.
    """
    started_at = perf_counter()
    penalty = change_cost_sat(fee_rate_sat_vb, long_term_fee_rate) if change_privacy_cost_sat is None else change_privacy_cost_sat
    spendable = eligible_utxos(utxos)
    pool: dict[tuple, tuple[str, list[UTXO]]] = {}

    def add(source: str, selection: list[UTXO]) -> None:
        if selection:
            key = tuple(sorted((u.txid, u.output_index) for u in selection))
            pool.setdefault(key, (source, list(selection)))

    results, _ = core_suite.select_all(spendable, payment_amount_sat, fee_rate_sat_vb, np.random.default_rng(seed))
    for name, sel in results.items():
        add(name, [c.utxo for c in sel.coins])
    candidates, state = enumerate_feasible_subsets(
        spendable,
        payment_amount_sat,
        fee_rate_sat_vb,
        EnumerationLimits(max_nodes=max_search_nodes, timeout_seconds=timeout_seconds,
                          max_set_size=maximum_utxo_set_size, max_candidates=2_000),
        recipient_script_type,
    )
    for selection in candidates:
        add("paygraph_enumeration", selection)
    greedy = greedy_select(spendable, payment_amount_sat, fee_rate_sat_vb, recipient_script_type=recipient_script_type)
    if greedy.feasible:
        add("greedy", greedy.selected_utxos)

    best = None
    for source, selection in pool.values():
        w = selection_waste(selection, payment_amount_sat, fee_rate_sat_vb, long_term_fee_rate, recipient_script_type)
        if w is None:
            continue
        _, _, fee, change = evaluate_selection(selection, payment_amount_sat, fee_rate_sat_vb, recipient_script_type)
        key = (w + (penalty if change > 0 else 0.0), fee, -len(selection))
        if best is None or key < best[0]:
            best = (key, source, selection, w)
    if best is None:
        return build_result(
            algorithm="waste_aware",
            selected_utxos=[],
            payment_amount_sat=payment_amount_sat,
            fee_rate_sat_vb=fee_rate_sat_vb,
            started_at=started_at,
            nodes_explored=state.nodes_explored,
            termination_reason="Insufficient spendable wallet balance",
            recipient_script_type=recipient_script_type,
        )
    _, source, selection, w = best
    result = build_result(
        algorithm="waste_aware",
        selected_utxos=selection,
        payment_amount_sat=payment_amount_sat,
        fee_rate_sat_vb=fee_rate_sat_vb,
        started_at=started_at,
        nodes_explored=state.nodes_explored,
        recipient_script_type=recipient_script_type,
    )
    result.waste_sat = round(w, 2)
    result.candidate_source = source
    return result
