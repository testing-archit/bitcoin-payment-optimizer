"""UTXO selection comparison endpoints."""

from fastapi import APIRouter

from app.algorithms.utxo.branch_and_bound import branch_and_bound_select
from app.algorithms.utxo.greedy import greedy_select
from app.algorithms.utxo.waste_aware import waste_aware_select
from app.algorithms.utxo.weighted_optimizer import weighted_select
from app.core.schemas import ConsolidationAdviceRequest, UTXOComparisonRequest, UTXOComparisonResponse
from app.services.consolidation import ConsolidationAdvice, advise_consolidation

router = APIRouter(prefix="/utxo", tags=["utxo"])


@router.post("/compare", response_model=UTXOComparisonResponse)
def compare_utxo_algorithms(request: UTXOComparisonRequest) -> UTXOComparisonResponse:
    """Run UTXO algorithms on exactly the same wallet, amount, and simulated fee rate."""
    shared = {
        "utxos": request.utxos,
        "payment_amount_sat": request.payment_amount_sat,
        "fee_rate_sat_vb": request.fee_rate_sat_vb,
        "recipient_script_type": request.recipient_script_type,
    }
    return UTXOComparisonResponse(
        results=[
            greedy_select(**shared, variant=request.greedy_variant),
            branch_and_bound_select(
                **shared,
                max_search_nodes=request.max_search_nodes,
                timeout_seconds=request.timeout_seconds,
                maximum_utxo_set_size=request.maximum_utxo_set_size,
            ),
            weighted_select(
                **shared,
                weights=request.weighted_weights,
                max_search_nodes=request.max_search_nodes,
                timeout_seconds=request.timeout_seconds,
                maximum_utxo_set_size=request.maximum_utxo_set_size,
            ),
            waste_aware_select(**shared, long_term_fee_rate=request.long_term_fee_rate),
        ]
    )


@router.post("/consolidation-advice", response_model=ConsolidationAdvice)
def consolidation_advice(request: ConsolidationAdviceRequest) -> ConsolidationAdvice:
    """Should the wallet sweep its small coins now? Reports the cost now and later either way."""
    return advise_consolidation(
        request.utxos, request.current_fee_rate, request.fee_rate_history,
        min_coins=request.min_coins, keep=request.keep,
    )
