"""Configurable transaction virtual-size approximation for controlled experiments."""

from collections.abc import Iterable
from math import ceil

from app.core.constants import DEFAULT_TRANSACTION_VBYTES, DUST_THRESHOLD_SAT
from app.core.schemas import UTXO


def _input_vbytes(script_type: str) -> int:
    return DEFAULT_TRANSACTION_VBYTES.get(
        f"{script_type}_input", DEFAULT_TRANSACTION_VBYTES["p2wpkh_input"]
    )


def _output_vbytes(script_type: str) -> int:
    return DEFAULT_TRANSACTION_VBYTES.get(
        f"{script_type}_output", DEFAULT_TRANSACTION_VBYTES["p2wpkh_output"]
    )


def estimate_vbytes(
    inputs: Iterable[UTXO],
    output_count: int,
    output_script_type: str = "p2wpkh",
    recipient_script_type: str | None = None,
) -> int:
    """Estimate virtual size using configurable average input/output templates.

    The model deliberately approximates serialization: `11 + Σ(input template) + Σ(output
    template)` vbytes. It is suitable for comparing synthetic algorithms but is not a
    consensus fee calculator.

    `recipient_script_type`, when given, sizes the first (payment) output by the recipient's
    script; the remaining outputs (change) use `output_script_type`. Test-network measurements
    showed that ignoring it underestimates a Taproot payment by 12 vB.
    """
    if output_count < 1:
        raise ValueError("A transaction needs at least one output")
    input_list = list(inputs)
    return (
        DEFAULT_TRANSACTION_VBYTES["overhead"]
        + sum(_input_vbytes(utxo.script_type) for utxo in input_list)
        + output_count * _output_vbytes(output_script_type)
        + (_output_vbytes(recipient_script_type) - _output_vbytes(output_script_type) if recipient_script_type else 0)
    )


def evaluate_selection(
    selected_utxos: list[UTXO],
    payment_amount_sat: int,
    fee_rate_sat_vb: float,
    recipient_script_type: str | None = None,
) -> tuple[bool, int, int, int]:
    """Return feasibility, vbytes, fee, and change after resolving the change-output policy."""
    if not selected_utxos or payment_amount_sat <= 0 or fee_rate_sat_vb <= 0:
        return False, 0, 0, 0
    selected_value = sum(utxo.value_sat for utxo in selected_utxos)
    vbytes = estimate_vbytes(selected_utxos, output_count=2, recipient_script_type=recipient_script_type)
    fee = ceil(vbytes * fee_rate_sat_vb)
    change = selected_value - payment_amount_sat - fee
    if change < DUST_THRESHOLD_SAT:
        # A changeless (exact-match) transaction is smaller: it can be feasible even when the
        # value does not cover the two-output fee. Excess above its fee is paid to miners.
        vbytes = estimate_vbytes(selected_utxos, output_count=1, recipient_script_type=recipient_script_type)
        fee = ceil(vbytes * fee_rate_sat_vb)
        change = selected_value - payment_amount_sat - fee
        if change < 0:
            return False, vbytes, fee, change
        fee += change
        change = 0
    return True, vbytes, fee, change


def estimate_privacy_risk(selected_utxos: list[UTXO], change_sat: int) -> float:
    """Return a labelled research privacy heuristic in [0, 1], not a privacy guarantee.

    Risk increases with input linkage, distinct clusters, script mixing, and a change output;
    better per-UTXO privacy scores reduce it slightly. This intentionally omits real-world
    address ownership and transaction graph analysis.
    """
    if not selected_utxos:
        return 1.0
    input_component = min(1.0, (len(selected_utxos) - 1) / 5)
    cluster_component = min(1.0, (len({utxo.cluster_id for utxo in selected_utxos}) - 1) / 3)
    script_component = min(1.0, (len({utxo.script_type for utxo in selected_utxos}) - 1) / 2)
    change_component = 1.0 if change_sat >= DUST_THRESHOLD_SAT else 0.0
    quality_component = 1 - sum(utxo.privacy_score for utxo in selected_utxos) / len(selected_utxos)
    return round(
        min(
            1.0,
            max(
                0.0,
                0.28 * input_component
                + 0.28 * cluster_component
                + 0.14 * script_component
                + 0.12 * change_component
                + 0.18 * quality_component,
            ),
        ),
        4,
    )
