from app.algorithms.optimization.normalization import min_max_normalize
from app.algorithms.optimization.pareto import dominates, mark_pareto_frontier
from app.algorithms.optimization.scorer import score_strategies
from app.core.schemas import PaymentRail, PaymentStrategy
from app.services.payment_optimizer import PaymentOptimizer
from app.simulation.scenario_generator import generate_scenario
from app.core.schemas import PaymentRequest, ScenarioGenerationRequest


def strategy(name: str, cost: float, failure: float, latency: float, privacy: float) -> PaymentStrategy:
    return PaymentStrategy(
        name=name, payment_rail=PaymentRail.LIGHTNING, estimated_fee_sat=cost,
        estimated_latency=latency, success_probability=1 - failure, failure_risk=failure,
        privacy_risk=privacy, feasible=True,
    )


def test_normalization_handles_equal_values_and_pareto_dominance() -> None:
    better = strategy("better", 1, 0.1, 10, 0.1)
    worse = strategy("worse", 2, 0.2, 20, 0.2)

    assert min_max_normalize([4, 4]) == [0.0, 0.0]
    assert dominates(better, worse)
    frontier, dominated = mark_pareto_frontier([better, worse])
    assert frontier == [better]
    assert dominated == [worse]


def test_score_calculation_uses_custom_weights() -> None:
    low_cost = strategy("low cost", 1, 0.8, 40, 0.6)
    reliable = strategy("reliable", 8, 0.1, 20, 0.2)
    ranked = score_strategies(
        [low_cost, reliable], {"cost": 0.1, "failure": 0.7, "latency": 0.1, "privacy": 0.1}
    )

    assert ranked[0].name == "reliable"
    assert ranked[0].final_score is not None


def test_integrated_optimizer_returns_ranked_candidates_and_explanation() -> None:
    scenario = generate_scenario(ScenarioGenerationRequest(random_seed=42))
    result = PaymentOptimizer().recommend(
        PaymentRequest(amount_sat=100_000, optimization_profile="balanced"), scenario
    )

    assert result.recommended_strategy is not None
    assert result.recommended_strategy.rank == 1
    assert result.pareto_frontier
    assert "simulated" in result.explanation.lower()
