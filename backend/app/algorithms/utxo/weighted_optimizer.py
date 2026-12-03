"""Weighted UTXO selector using normalized, compatible objective metrics."""

from time import perf_counter

from app.algorithms.fees.size_model import estimate_privacy_risk, evaluate_selection
from app.algorithms.optimization.normalization import min_max_normalize
from app.algorithms.utxo.common import EnumerationLimits, build_result, enumerate_feasible_subsets
from app.algorithms.utxo.greedy import greedy_select
from app.core.schemas import UTXO, UTXOSelectionResult, UTXOSelectionWeights


def weighted_select(
    utxos: list[UTXO],
    payment_amount_sat: int,
    fee_rate_sat_vb: float,
    weights: UTXOSelectionWeights | None = None,
    *,
    max_search_nodes: int = 100_000,
    timeout_seconds: float = 2.0,
    maximum_utxo_set_size: int = 18,
    recipient_script_type: str | None = None,
) -> UTXOSelectionResult:
    """Minimize a weighted sum of per-candidate normalized UTXO metrics."""
    started_at = perf_counter()
    active_weights = weights or UTXOSelectionWeights()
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
    selections = list(candidates)
    if not selections:
        fallback = greedy_select(utxos, payment_amount_sat, fee_rate_sat_vb, recipient_script_type=recipient_script_type)
        if fallback.feasible:
            fallback.algorithm = "weighted_optimizer (greedy candidate)"
            fallback.objective_score = 0.0
            fallback.nodes_explored = state.nodes_explored
            fallback.fallback_used = True
            fallback.termination_reason = state.terminated_reason
            return fallback
        fallback.algorithm = "weighted_optimizer"
        fallback.nodes_explored = state.nodes_explored
        fallback.termination_reason = state.terminated_reason or fallback.termination_reason
        return fallback

    metrics: list[dict[str, float]] = []
    for selection in selections:
        _, _, fee, change = evaluate_selection(selection, payment_amount_sat, fee_rate_sat_vb, recipient_script_type)
        metrics.append(
            {
                "fee": float(fee),
                "input_count": float(len(selection)),
                "change": float(change),
                "privacy_risk": estimate_privacy_risk(selection, change),
            }
        )
    normalized = {
        name: min_max_normalize([candidate[name] for candidate in metrics])
        for name in ("fee", "input_count", "change", "privacy_risk")
    }
    weight_values = active_weights.model_dump()
    scores = [
        sum(weight_values[name] * normalized[name][index] for name in weight_values)
        for index in range(len(selections))
    ]
    winner = min(range(len(selections)), key=lambda index: scores[index])
    result = build_result(
        algorithm="weighted_optimizer",
        selected_utxos=selections[winner],
        payment_amount_sat=payment_amount_sat,
        fee_rate_sat_vb=fee_rate_sat_vb,
        started_at=started_at,
        recipient_script_type=recipient_script_type,
        nodes_explored=state.nodes_explored,
    )
    result.objective_score = round(scores[winner], 6)
    return result
