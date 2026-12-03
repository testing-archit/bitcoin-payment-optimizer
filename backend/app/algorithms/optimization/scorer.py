"""Scenario-local normalized weighted scoring for feasible payment strategies."""

from app.algorithms.optimization.normalization import min_max_normalize
from app.core.schemas import PaymentStrategy


def score_strategies(
    strategies: list[PaymentStrategy], weights: dict[str, float]
) -> list[PaymentStrategy]:
    """Normalize compatible orientations and assign ascending final weighted ranks."""
    feasible = [strategy for strategy in strategies if strategy.feasible]
    if not feasible:
        return []
    costs = min_max_normalize([float(strategy.estimated_fee_sat) for strategy in feasible])
    failures = min_max_normalize([strategy.failure_risk for strategy in feasible])
    latencies = min_max_normalize([strategy.estimated_latency for strategy in feasible])
    privacy_risks = min_max_normalize([strategy.privacy_risk for strategy in feasible])
    for index, strategy in enumerate(feasible):
        strategy.normalized_cost = costs[index]
        strategy.normalized_failure_risk = failures[index]
        strategy.normalized_latency = latencies[index]
        strategy.normalized_privacy_risk = privacy_risks[index]
        strategy.final_score = round(
            weights["cost"] * costs[index]
            + weights["failure"] * failures[index]
            + weights["latency"] * latencies[index]
            + weights["privacy"] * privacy_risks[index],
            6,
        )
    ranked = sorted(feasible, key=lambda strategy: (strategy.final_score or 0, strategy.name))
    for rank, strategy in enumerate(ranked, start=1):
        strategy.rank = rank
    return ranked
