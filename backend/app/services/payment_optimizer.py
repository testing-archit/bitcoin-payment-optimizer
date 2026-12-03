"""Central service for integrated strategy generation, Pareto analysis, ranking, and explanation."""

from dataclasses import dataclass
from pathlib import Path

from app.algorithms.optimization.pareto import mark_pareto_frontier
from app.algorithms.optimization.scorer import score_strategies
from app.core.constants import OPTIMIZATION_WEIGHTS
from app.core.schemas import OptimizationProfile, PaymentRequest, PaymentStrategy, Scenario
from app.services.strategy_generator import generate_strategies


@dataclass
class OptimizationResult:
    recommended_strategy: PaymentStrategy | None
    runner_up_strategies: list[PaymentStrategy]
    pareto_frontier: list[PaymentStrategy]
    rejected_strategies: list[PaymentStrategy]
    all_strategies: list[PaymentStrategy]
    explanation: str
    weights: dict[str, float]


class PaymentOptimizer:
    """Coordinate all safe simulation algorithms; this service has no real-payment capabilities."""

    def recommend(
        self,
        payment: PaymentRequest,
        scenario: Scenario,
        *,
        custom_weights: dict[str, float] | None = None,
        model_artifact_path: Path | None = None,
    ) -> OptimizationResult:
        weights = self._weights(payment, custom_weights)
        strategies = generate_strategies(payment, scenario, model_artifact_path)
        feasible = score_strategies(strategies, weights)
        pareto_frontier, _ = mark_pareto_frontier(feasible)
        rejected = [strategy for strategy in strategies if not strategy.feasible]
        if not feasible:
            return OptimizationResult(
                recommended_strategy=None,
                runner_up_strategies=[],
                pareto_frontier=[],
                rejected_strategies=rejected,
                all_strategies=strategies,
                explanation=(
                    "No feasible simulated payment strategy was generated. Inspect rejection reasons "
                    "such as insufficient UTXO balance or Lightning liquidity."
                ),
                weights=weights,
            )
        winner = feasible[0]
        explanation = (
            f"{winner.name} was recommended under the {payment.optimization_profile.value} profile "
            f"because it has the lowest scenario-normalized weighted score ({winner.final_score:.4f}). "
            "Cost, latency, reliability, and privacy values are simulated estimates; any ML value is a "
            "prediction rather than a certainty."
        )
        return OptimizationResult(
            recommended_strategy=winner,
            runner_up_strategies=feasible[1:4],
            pareto_frontier=pareto_frontier,
            rejected_strategies=rejected,
            all_strategies=strategies,
            explanation=explanation,
            weights=weights,
        )

    @staticmethod
    def _weights(payment: PaymentRequest, custom_weights: dict[str, float] | None) -> dict[str, float]:
        supplied = custom_weights or payment.custom_weights
        if supplied is not None:
            return supplied
        if payment.optimization_profile == OptimizationProfile.CUSTOM:
            if supplied is None:
                raise ValueError("Custom optimization profile requires custom_weights")
        return OPTIMIZATION_WEIGHTS[payment.optimization_profile.value]
