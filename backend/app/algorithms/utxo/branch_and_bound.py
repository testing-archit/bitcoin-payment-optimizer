"""Bounded Branch-and-Bound UTXO search minimizing simulated change and fee."""

from time import perf_counter

from app.algorithms.utxo.common import EnumerationLimits, build_result, enumerate_feasible_subsets
from app.algorithms.fees.size_model import estimate_privacy_risk, evaluate_selection
from app.algorithms.utxo.greedy import greedy_select
from app.core.schemas import UTXO, UTXOSelectionResult


def branch_and_bound_select(
    utxos: list[UTXO],
    payment_amount_sat: int,
    fee_rate_sat_vb: float,
    *,
    max_search_nodes: int = 100_000,
    timeout_seconds: float = 2.0,
    maximum_utxo_set_size: int = 18,
    recipient_script_type: str | None = None,
    fallback_to_greedy: bool = True,
) -> UTXOSelectionResult:
    """Search feasible subsets with hard workload bounds and a safe Greedy fallback."""
    started_at = perf_counter()
    candidates, state = enumerate_feasible_subsets(
        utxos,
        payment_amount_sat,
        fee_rate_sat_vb,
        EnumerationLimits(
            max_nodes=max_search_nodes,
            timeout_seconds=timeout_seconds,
            max_set_size=maximum_utxo_set_size,
        ),
        recipient_script_type,
    )
    best_selection: list[UTXO] | None = None
    best_key: tuple[float, ...] | None = None
    for selection in candidates:
        _, _, fee, change = evaluate_selection(selection, payment_amount_sat, fee_rate_sat_vb, recipient_script_type)
        key = (
            change,
            fee,
            len(selection),
            estimate_privacy_risk(selection, change),
            sum(item.value_sat for item in selection),
        )
        if best_key is None or key < best_key:
            best_selection, best_key = selection, key
    if best_selection is not None:
        return build_result(
            algorithm="branch_and_bound",
            selected_utxos=best_selection,
            payment_amount_sat=payment_amount_sat,
            fee_rate_sat_vb=fee_rate_sat_vb,
            started_at=started_at,
            recipient_script_type=recipient_script_type,
            nodes_explored=state.nodes_explored,
        )
    if state.terminated_reason and fallback_to_greedy:
        fallback = greedy_select(utxos, payment_amount_sat, fee_rate_sat_vb, recipient_script_type=recipient_script_type)
        fallback.algorithm = "branch_and_bound (greedy fallback)"
        fallback.nodes_explored = state.nodes_explored
        fallback.fallback_used = True
        fallback.termination_reason = state.terminated_reason
        return fallback
    return build_result(
        algorithm="branch_and_bound",
        selected_utxos=[],
        payment_amount_sat=payment_amount_sat,
        fee_rate_sat_vb=fee_rate_sat_vb,
        started_at=started_at,
        recipient_script_type=recipient_script_type,
        nodes_explored=state.nodes_explored,
        termination_reason=state.terminated_reason or "Insufficient spendable wallet balance",
    )
