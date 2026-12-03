"""Fast baseline UTXO selector with transparent order-based variants."""

from time import perf_counter

from app.algorithms.utxo.common import build_result, eligible_utxos
from app.core.schemas import UTXO, UTXOSelectionResult


def greedy_select(
    utxos: list[UTXO],
    payment_amount_sat: int,
    fee_rate_sat_vb: float,
    variant: str = "largest_first",
    *,
    recipient_script_type: str | None = None,
) -> UTXOSelectionResult:
    """Accumulate eligible UTXOs in a deterministic heuristic order until feasible."""
    started_at = perf_counter()
    candidates = eligible_utxos(utxos)
    if variant == "smallest_sufficient":
        ordered = sorted(candidates, key=lambda item: item.value_sat)
    elif variant == "privacy_aware":
        ordered = sorted(
            candidates,
            key=lambda item: (-item.privacy_score, -item.value_sat, item.cluster_id),
        )
    elif variant == "largest_first":
        ordered = sorted(candidates, key=lambda item: item.value_sat, reverse=True)
    else:
        return build_result(
            algorithm=f"greedy:{variant}",
            selected_utxos=[],
            payment_amount_sat=payment_amount_sat,
            fee_rate_sat_vb=fee_rate_sat_vb,
            started_at=started_at,
            recipient_script_type=recipient_script_type,
            termination_reason="Unknown greedy variant",
        )
    selected: list[UTXO] = []
    for utxo in ordered:
        selected.append(utxo)
        result = build_result(
            algorithm=f"greedy:{variant}",
            selected_utxos=selected,
            payment_amount_sat=payment_amount_sat,
            fee_rate_sat_vb=fee_rate_sat_vb,
            started_at=started_at,
            recipient_script_type=recipient_script_type,
            nodes_explored=len(selected),
        )
        if result.feasible:
            return result
    return build_result(
        algorithm=f"greedy:{variant}",
        selected_utxos=[],
        payment_amount_sat=payment_amount_sat,
        fee_rate_sat_vb=fee_rate_sat_vb,
        started_at=started_at,
        recipient_script_type=recipient_script_type,
        nodes_explored=len(selected),
        termination_reason="Insufficient spendable wallet balance",
    )
