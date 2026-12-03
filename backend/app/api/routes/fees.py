"""Simulated dynamic-fee estimation endpoint."""

from fastapi import APIRouter, HTTPException

from app.algorithms.fees.estimator import estimate_dynamic_fee, static_fee_baseline
from app.core.schemas import FeeEstimateRequest, FeeEstimateResponse

router = APIRouter(prefix="/fees", tags=["fees"])


@router.post("/estimate", response_model=FeeEstimateResponse)
def estimate_fee(request: FeeEstimateRequest) -> FeeEstimateResponse:
    """Estimate fees entirely from supplied synthetic/replayed mempool state."""
    try:
        dynamic = estimate_dynamic_fee(
            request.mempool_state,
            request.transaction_vbytes,
            request.urgency,
            request.target_confirmation_blocks,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    baseline = (
        static_fee_baseline(
            request.mempool_state,
            request.transaction_vbytes,
            request.target_confirmation_blocks,
            request.static_fee_rate_sat_vb,
        )
        if request.include_static_baseline
        else None
    )
    return FeeEstimateResponse(dynamic_estimate=dynamic, static_baseline=baseline)

