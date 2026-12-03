"""Simulated dynamic-fee estimation endpoint."""

from fastapi import APIRouter, HTTPException

from app.algorithms.fees.estimator import estimate_dynamic_fee, estimate_recent_window_fee, static_fee_baseline
from app.core.schemas import (
    FeeEstimateRequest,
    FeeEstimateResponse,
    RecentWindowFeeRequest,
    RecentWindowFeeResponse,
)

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


@router.post("/recent-window", response_model=RecentWindowFeeResponse)
def recent_window_fee(request: RecentWindowFeeRequest) -> RecentWindowFeeResponse:
    """Economy mode: a cost-first estimate from recent block history (PayGraph-RW)."""
    rate = estimate_recent_window_fee(
        request.recent_inclusion_rates, request.target_confirmation_blocks, request.quantile, request.window_blocks
    )
    return RecentWindowFeeResponse(
        recommended_fee_rate_sat_vb=round(rate, 2),
        reasoning=(
            f"The {request.quantile:.0%} quantile, over the last {request.window_blocks} blocks, of the lowest rate "
            f"that confirmed within {request.target_confirmation_blocks} blocks. Cheaper but less reliable than the "
            "dynamic estimate: on replayed mainnet data q=0.9 met a 3-block target 85-92% of the time."
        ),
    )
