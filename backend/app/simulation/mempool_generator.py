"""Controlled, deterministic mempool and fee-distribution simulation."""

from datetime import UTC, datetime, timedelta

import numpy as np

from app.core.schemas import CongestionLevel, MempoolState


CONGESTION_PARAMETERS: dict[CongestionLevel, dict[str, float]] = {
    CongestionLevel.LOW: {"backlog": 300_000, "low": 1.5, "medium": 3.0, "high": 6.0},
    CongestionLevel.MEDIUM: {"backlog": 1_200_000, "low": 4.0, "medium": 8.0, "high": 18.0},
    CongestionLevel.HIGH: {"backlog": 4_000_000, "low": 12.0, "medium": 24.0, "high": 55.0},
}


def generate_mempool_state(
    congestion_level: CongestionLevel,
    rng: np.random.Generator,
    random_seed: int,
) -> MempoolState:
    """Create a simulated fee market with a seed-derived timestamp.

    Fee samples follow a log-normal distribution around the preset's medium priority rate.
    This is an experimental assumption rather than a claim about the real Bitcoin mempool.
    """
    parameters = CONGESTION_PARAMETERS[congestion_level]
    backlog = max(0, int(rng.normal(parameters["backlog"], parameters["backlog"] * 0.12)))
    medium_rate = max(1.0, float(rng.normal(parameters["medium"], parameters["medium"] * 0.08)))
    distribution = np.clip(rng.lognormal(np.log(medium_rate), 0.45, size=100), 1, None)
    timestamp = datetime(2025, 1, 1, tzinfo=UTC) + timedelta(seconds=random_seed)
    return MempoolState(
        backlog_vbytes=backlog,
        congestion_level=congestion_level,
        low_priority_fee_rate=round(max(1.0, parameters["low"] * float(rng.uniform(0.9, 1.1))), 2),
        medium_priority_fee_rate=round(medium_rate, 2),
        high_priority_fee_rate=round(
            max(medium_rate + 1, parameters["high"] * float(rng.uniform(0.9, 1.1))), 2
        ),
        fee_rate_distribution=[round(float(rate), 2) for rate in distribution],
        timestamp=timestamp,
        historical_congestion_trend=[round(float(value), 3) for value in rng.uniform(0, 1, 12)],
    )
