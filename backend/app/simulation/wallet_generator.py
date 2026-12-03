"""Synthetic UTXO wallet generation with reproducible allocation and privacy metadata."""

from dataclasses import dataclass

import numpy as np

from app.core.schemas import UTXO


@dataclass(frozen=True)
class WalletGenerationConfig:
    """Parameters controlling a synthetic wallet state."""

    number_of_utxos: int
    total_balance_sat: int
    privacy_cluster_count: int = 4
    value_distribution: str = "lognormal"


def generate_wallet(config: WalletGenerationConfig, rng: np.random.Generator) -> list[UTXO]:
    """Generate a UTXO set whose integer values sum exactly to the configured balance.

    The values and metadata are deliberately plausible rather than chain-derived. Passing a
    caller-owned seeded generator keeps all randomness local and reproducible.
    """
    if config.number_of_utxos <= 0 or config.total_balance_sat <= 0:
        return []

    count = min(config.number_of_utxos, config.total_balance_sat)
    if config.value_distribution == "uniform":
        weights = rng.uniform(0.5, 1.5, count)
    else:
        weights = rng.lognormal(mean=0.0, sigma=1.0, size=count)
    raw_values = np.maximum(1, np.floor(weights / weights.sum() * config.total_balance_sat).astype(int))
    difference = config.total_balance_sat - int(raw_values.sum())
    for index in range(abs(difference)):
        bucket = index % count
        raw_values[bucket] += 1 if difference > 0 else -1

    script_types = np.array(["p2wpkh", "p2tr", "p2pkh"])
    cluster_count = max(1, min(config.privacy_cluster_count, count))
    return [
        UTXO(
            txid=f"{int(rng.integers(0, 2**63 - 1)):016x}{index:048x}",
            output_index=int(rng.integers(0, 3)),
            value_sat=int(value),
            confirmations=int(rng.integers(1, 2_000)),
            script_type=str(rng.choice(script_types, p=[0.70, 0.20, 0.10])),
            cluster_id=f"cluster-{int(rng.integers(1, cluster_count + 1))}",
            age_blocks=int(rng.integers(1, 20_000)),
            privacy_score=round(float(rng.uniform(0.35, 0.98)), 3),
            spendable=bool(rng.random() > 0.04),
        )
        for index, value in enumerate(raw_values)
    ]
