from app.algorithms.fees.estimator import confirmation_probability, estimate_dynamic_fee
from app.core.schemas import CongestionLevel
from app.simulation.mempool_generator import generate_mempool_state
import numpy as np
from math import ceil


def test_dynamic_estimator_returns_fee_accounting_and_probability() -> None:
    state = generate_mempool_state(CongestionLevel.MEDIUM, np.random.default_rng(42), 42)
    result = estimate_dynamic_fee(state, 141, "normal", 3)

    assert result.estimated_fee_sat == ceil(result.recommended_fee_rate_sat_vb * 141)
    assert 0 <= result.probability_meeting_target <= 1
    assert result.model_label.startswith("Simulated")


def test_higher_fee_has_at_least_as_good_confirmation_probability() -> None:
    state = generate_mempool_state(CongestionLevel.HIGH, np.random.default_rng(1), 1)
    low = confirmation_probability(
        fee_rate_sat_vb=state.low_priority_fee_rate,
        mempool_state=state,
        transaction_vbytes=200,
        target_confirmation_blocks=2,
    )
    high = confirmation_probability(
        fee_rate_sat_vb=state.high_priority_fee_rate,
        mempool_state=state,
        transaction_vbytes=200,
        target_confirmation_blocks=2,
    )

    assert high >= low
