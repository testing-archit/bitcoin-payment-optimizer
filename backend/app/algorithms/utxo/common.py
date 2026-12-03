"""Shared UTXO result construction and bounded candidate enumeration."""

from collections.abc import Iterator
from dataclasses import dataclass
from time import perf_counter

from app.algorithms.fees.size_model import estimate_privacy_risk, evaluate_selection
from app.core.schemas import UTXO, UTXOSelectionResult


def eligible_utxos(utxos: list[UTXO]) -> list[UTXO]:
    """Filter the synthetic wallet to positive, confirmed, spendable outputs."""
    return [utxo for utxo in utxos if utxo.spendable and utxo.value_sat > 0]


def build_result(
    *,
    algorithm: str,
    selected_utxos: list[UTXO],
    payment_amount_sat: int,
    fee_rate_sat_vb: float,
    started_at: float,
    nodes_explored: int = 0,
    termination_reason: str | None = None,
    fallback_used: bool = False,
    recipient_script_type: str | None = None,
) -> UTXOSelectionResult:
    """Evaluate one candidate with consistent accounting and metrics."""
    feasible, vbytes, fee, change = evaluate_selection(
        selected_utxos, payment_amount_sat, fee_rate_sat_vb, recipient_script_type
    )
    return UTXOSelectionResult(
        algorithm=algorithm,
        selected_utxos=selected_utxos if feasible else [],
        total_selected_value_sat=sum(utxo.value_sat for utxo in selected_utxos) if feasible else 0,
        payment_amount_sat=payment_amount_sat,
        estimated_vbytes=vbytes,
        estimated_fee_sat=fee,
        change_sat=max(0, change),
        privacy_risk=estimate_privacy_risk(selected_utxos, change) if feasible else 1.0,
        runtime_ms=(perf_counter() - started_at) * 1_000,
        nodes_explored=nodes_explored,
        feasible=feasible,
        termination_reason=termination_reason if not feasible else None,
        fallback_used=fallback_used,
    )


@dataclass(frozen=True)
class EnumerationLimits:
    max_nodes: int = 100_000
    timeout_seconds: float = 2.0
    max_set_size: int = 18
    max_candidates: int = 5_000


@dataclass
class EnumerationState:
    nodes_explored: int = 0
    terminated_reason: str | None = None


def enumerate_feasible_subsets(
    utxos: list[UTXO],
    payment_amount_sat: int,
    fee_rate_sat_vb: float,
    limits: EnumerationLimits,
    recipient_script_type: str | None = None,
) -> tuple[Iterator[list[UTXO]], EnumerationState]:
    """Enumerate bounded feasible combinations with capacity and time pruning.

    The traversal stops extending a selection after it is feasible because adding another
    input cannot reduce fee, input count, or change under this model. The caller receives a
    lazy iterator so weighted search can score candidates without keeping a huge tree.
    """
    sorted_utxos = sorted(eligible_utxos(utxos), key=lambda item: item.value_sat, reverse=True)
    suffix_values = [0] * (len(sorted_utxos) + 1)
    for index in range(len(sorted_utxos) - 1, -1, -1):
        suffix_values[index] = suffix_values[index + 1] + sorted_utxos[index].value_sat
    state = EnumerationState()
    started_at = perf_counter()

    def visit(index: int, selected: list[UTXO], selected_value: int) -> Iterator[list[UTXO]]:
        if state.terminated_reason:
            return
        if state.nodes_explored >= limits.max_nodes:
            state.terminated_reason = "max_search_nodes reached"
            return
        if perf_counter() - started_at >= limits.timeout_seconds:
            state.terminated_reason = "timeout reached"
            return
        state.nodes_explored += 1
        if selected:
            feasible, _, _, _ = evaluate_selection(selected, payment_amount_sat, fee_rate_sat_vb, recipient_script_type)
            if feasible:
                yield selected.copy()
                return
        if index >= len(sorted_utxos) or len(selected) >= limits.max_set_size:
            return
        if selected_value + suffix_values[index] < payment_amount_sat:
            return
        selected.append(sorted_utxos[index])
        yield from visit(index + 1, selected, selected_value + sorted_utxos[index].value_sat)
        selected.pop()
        yield from visit(index + 1, selected, selected_value)

    def capped() -> Iterator[list[UTXO]]:
        for candidate_number, candidate in enumerate(visit(0, [], 0), start=1):
            if candidate_number > limits.max_candidates:
                state.terminated_reason = "max_candidates reached"
                break
            yield candidate

    return capped(), state
