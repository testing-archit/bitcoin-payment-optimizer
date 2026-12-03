"""Pareto-frontier detection over lower-is-better payment objectives."""

from app.core.schemas import PaymentStrategy


OBJECTIVES = ("estimated_fee_sat", "failure_risk", "estimated_latency", "privacy_risk")


def dominates(candidate_a: PaymentStrategy, candidate_b: PaymentStrategy) -> bool:
    """Return true when A is no worse everywhere and strictly better at least once."""
    values_a = [getattr(candidate_a, name) for name in OBJECTIVES]
    values_b = [getattr(candidate_b, name) for name in OBJECTIVES]
    return all(value_a <= value_b for value_a, value_b in zip(values_a, values_b, strict=True)) and any(
        value_a < value_b for value_a, value_b in zip(values_a, values_b, strict=True)
    )


def mark_pareto_frontier(strategies: list[PaymentStrategy]) -> tuple[list[PaymentStrategy], list[PaymentStrategy]]:
    """Mark feasible strategies in place and return nondominated and dominated candidate sets."""
    feasible = [strategy for strategy in strategies if strategy.feasible]
    frontier: list[PaymentStrategy] = []
    dominated: list[PaymentStrategy] = []
    for strategy in feasible:
        dominator = next((other for other in feasible if other is not strategy and dominates(other, strategy)), None)
        strategy.pareto_optimal = dominator is None
        if dominator is None:
            frontier.append(strategy)
        else:
            strategy.rejection_reasons.append(f"Dominated by {dominator.name} across all objectives")
            dominated.append(strategy)
    return frontier, dominated
