"""Hidden synthetic process for creating controlled Lightning outcome labels."""

import math

import numpy as np


def synthetic_route_success_probability(
    *,
    payment_amount_sat: int,
    minimum_liquidity_sat: int,
    hop_count: int,
    mean_channel_success_rate: float,
    total_latency_ms: float,
    rng: np.random.Generator,
) -> float:
    """Return a latent simulated outcome probability for labeled-data generation only.

    This function is intentionally isolated from model features/training code. It uses noise
    and nonlinear interactions to create a controllable source of labels, not a real-world
    Lightning reliability claim.
    """
    liquidity_ratio = minimum_liquidity_sat / max(payment_amount_sat, 1)
    latent_score = (
        1.25 * math.log1p(max(liquidity_ratio - 0.5, 0))
        + 3.2 * (mean_channel_success_rate - 0.5)
        - 0.38 * hop_count
        - 0.0018 * total_latency_ms
        + float(rng.normal(0, 0.35))
    )
    return float(np.clip(1 / (1 + math.exp(-latent_score)), 0.01, 0.99))
