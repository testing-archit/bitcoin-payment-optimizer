from app.algorithms.fees.size_model import evaluate_selection
from app.algorithms.utxo.branch_and_bound import branch_and_bound_select
from app.algorithms.utxo.greedy import greedy_select
from app.algorithms.utxo.weighted_optimizer import weighted_select
from app.core.schemas import UTXO, UTXOSelectionWeights


def utxo(value_sat: int, index: int, *, spendable: bool = True) -> UTXO:
    return UTXO(
        txid=f"tx-{index}", output_index=0, value_sat=value_sat, confirmations=10,
        script_type="p2wpkh", cluster_id=f"cluster-{index}", age_blocks=100,
        privacy_score=0.8, spendable=spendable,
    )


def test_exact_match_utxo_is_selected_with_fee_accounting() -> None:
    candidate = utxo(100_150, 1)
    result = greedy_select([candidate], payment_amount_sat=100_000, fee_rate_sat_vb=1)

    assert result.feasible
    assert result.selected_utxos == [candidate]
    assert result.total_selected_value_sat >= result.payment_amount_sat + result.estimated_fee_sat


def test_insufficient_funds_returns_a_meaningful_infeasible_result() -> None:
    result = branch_and_bound_select([utxo(50_000, 1)], 100_000, 2)

    assert not result.feasible
    assert "Insufficient" in (result.termination_reason or "")


def test_single_large_utxo_and_multiple_utxos_are_both_supported() -> None:
    single = greedy_select([utxo(300_000, 1)], 100_000, 2)
    multiple = branch_and_bound_select([utxo(60_000, 1), utxo(70_000, 2)], 100_000, 2)

    assert single.feasible and len(single.selected_utxos) == 1
    assert multiple.feasible and len(multiple.selected_utxos) == 2


def test_branch_and_bound_and_greedy_return_valid_fee_covered_outputs() -> None:
    outputs = [utxo(120_000, 1), utxo(80_000, 2), utxo(50_000, 3)]
    greedy = greedy_select(outputs, 160_000, 2)
    branch_and_bound = branch_and_bound_select(outputs, 160_000, 2)

    assert greedy.feasible and branch_and_bound.feasible
    assert branch_and_bound.change_sat <= greedy.change_sat
    assert evaluate_selection(
        branch_and_bound.selected_utxos, 160_000, 2
    )[0]


def test_weighted_optimizer_returns_normalized_objective_score() -> None:
    result = weighted_select(
        [utxo(120_000, 1), utxo(80_000, 2), utxo(50_000, 3)],
        100_000,
        2,
        UTXOSelectionWeights(),
    )

    assert result.feasible
    assert result.objective_score is not None


def test_changeless_selection_is_feasible_when_only_the_one_output_fee_is_covered() -> None:
    # 1-in-1-out = 110 vB, 1-in-2-out = 141 vB. At 10 sat/vB the value covers the payment plus the
    # 1,100 sat changeless fee but not the 1,410 sat two-output fee: it must still be feasible.
    feasible, vbytes, fee, change = evaluate_selection([utxo(101_200, 1)], 100_000, 10)

    assert feasible
    assert vbytes == 110
    assert change == 0
    assert fee == 1_200  # the 100 sat above the 1,100 sat fee goes to miners, not to a dust change output


def test_recipient_script_type_sizes_the_payment_output():
    from app.algorithms.fees.size_model import estimate_vbytes

    coin = [utxo(100_000, 1)]
    assert estimate_vbytes(coin, 2) == 141
    # Measured on Mutinynet: a 1-in-2-out P2WPKH spend paying a Taproot address is 153 vB.
    assert estimate_vbytes(coin, 2, recipient_script_type="p2tr") == 153
    assert estimate_vbytes(coin, 2, recipient_script_type="p2pkh") == 144
    assert estimate_vbytes(coin, 2, recipient_script_type="p2sh") == 142
