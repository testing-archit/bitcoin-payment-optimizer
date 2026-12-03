"""Synchronous bounded experiment runner for fair local algorithm benchmarking."""

import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from time import perf_counter

import numpy as np
import pandas as pd
from scipy import stats
from sqlalchemy.orm import Session

from app.algorithms.fees.estimator import estimate_dynamic_fee, static_fee_baseline
from app.algorithms.routing.bfs_router import bfs_route
from app.algorithms.routing.dijkstra_router import dijkstra_route
from app.algorithms.routing.k_shortest_router import k_shortest_routes
from app.algorithms.routing.min_cost_flow_router import min_cost_flow_route
from app.algorithms.utxo.branch_and_bound import branch_and_bound_select
from app.algorithms.utxo.greedy import greedy_select
from app.algorithms.utxo.weighted_optimizer import weighted_select
from app.config import get_settings
from app.core.schemas import (
    ExperimentRequest,
    OptimizationProfile,
    PaymentRequest,
    RoutingWeights,
    Urgency,
)
from app.database.models import AlgorithmResultRecord, ExperimentRecord, ExperimentRunRecord
from app.database.repository import ScenarioRepository
from app.services.payment_optimizer import PaymentOptimizer
from app.simulation.scenario_generator import generate_scenario

logger = logging.getLogger(__name__)


@dataclass
class MeasuredResult:
    algorithm_name: str
    feasible: bool
    metrics: dict
    warnings: list[str]


def aggregate_results(results: list[MeasuredResult]) -> dict[str, dict]:
    """Aggregate actual numeric results by algorithm with descriptive statistics and 95% CIs."""
    rows: list[dict] = []
    for result in results:
        row = {"algorithm": result.algorithm_name, "feasible": int(result.feasible)}
        row.update({key: value for key, value in result.metrics.items() if isinstance(value, (int, float))})
        rows.append(row)
    if not rows:
        return {}
    frame = pd.DataFrame(rows)
    aggregates: dict[str, dict] = {}
    for algorithm, group in frame.groupby("algorithm"):
        statistics: dict[str, dict[str, float | int]] = {}
        for column in group.select_dtypes(include="number").columns:
            values = group[column].dropna().astype(float)
            count = len(values)
            if not count:
                continue
            standard_deviation = float(values.std(ddof=1)) if count > 1 else 0.0
            confidence_interval = (
                float(stats.t.ppf(0.975, count - 1) * standard_deviation / np.sqrt(count))
                if count > 1
                else 0.0
            )
            statistics[column] = {
                "count": count,
                "mean": round(float(values.mean()), 6),
                "std": round(standard_deviation, 6),
                "min": round(float(values.min()), 6),
                "max": round(float(values.max()), 6),
                "median": round(float(values.median()), 6),
                "confidence_interval_95": round(confidence_interval, 6),
            }
        aggregates[str(algorithm)] = statistics
    return aggregates


class ExperimentRunner:
    """Execute all selected algorithms on one generated scenario before advancing seed."""

    def __init__(self, database: Session) -> None:
        self.database = database
        self.settings = get_settings()

    def run(self, request: ExperimentRequest) -> ExperimentRecord:
        total_runs = len(request.seeds) * request.repetitions
        if total_runs > self.settings.max_experiment_runs:
            raise ValueError(
                f"Requested {total_runs} runs exceeds local safeguard of {self.settings.max_experiment_runs}"
            )
        experiment = ExperimentRecord(
            experiment_type=request.experiment_type,
            status="running",
            parameters_json=request.model_dump_json(),
        )
        self.database.add(experiment)
        self.database.flush()
        logger.info(
            "experiment_started id=%s type=%s runs=%s",
            experiment.experiment_id,
            request.experiment_type,
            total_runs,
        )
        all_results: list[MeasuredResult] = []
        try:
            for repetition in range(request.repetitions):
                for index, seed in enumerate(request.seeds):
                    scenario_request = self._scenario_request(request, seed, index)
                    scenario = generate_scenario(scenario_request)
                    ScenarioRepository(self.database).save(scenario)
                    started_at = perf_counter()
                    measured = self._run_algorithms(request, scenario)
                    logger.info(
                        "experiment_run experiment_id=%s scenario_id=%s seed=%s algorithms=%s",
                        experiment.experiment_id,
                        scenario.scenario_id,
                        seed,
                        len(measured),
                    )
                    runtime_ms = (perf_counter() - started_at) * 1_000
                    run = ExperimentRunRecord(
                        experiment_id=experiment.experiment_id,
                        random_seed=seed,
                        scenario_id=scenario.scenario_id,
                        status="completed",
                        runtime_ms=runtime_ms,
                        metrics_json=json.dumps(
                            {
                                "repetition": repetition + 1,
                                "scenario_id": scenario.scenario_id,
                                "result_count": len(measured),
                            }
                        ),
                    )
                    self.database.add(run)
                    self.database.flush()
                    for result in measured:
                        self.database.add(
                            AlgorithmResultRecord(
                                run_id=run.run_id,
                                algorithm_name=result.algorithm_name,
                                feasible=result.feasible,
                                metrics_json=json.dumps(result.metrics),
                                warnings_json=json.dumps(result.warnings),
                            )
                        )
                    all_results.extend(measured)
            experiment.status = "completed"
            experiment.aggregate_metrics_json = json.dumps(aggregate_results(all_results))
            experiment.completed_at = datetime.now(UTC)
            self.database.commit()
            self.database.refresh(experiment)
            return experiment
        except Exception:
            logger.exception("experiment_failed id=%s", experiment.experiment_id)
            experiment.status = "failed"
            experiment.completed_at = datetime.now(UTC)
            self.database.commit()
            raise

    @staticmethod
    def _scenario_request(request: ExperimentRequest, seed: int, index: int):
        changes: dict = {"random_seed": seed}
        if request.payment_amount_range:
            lower, upper = request.payment_amount_range
            changes["payment_amount_sat"] = int(np.random.default_rng(seed).integers(lower, upper + 1))
        if request.congestion_levels:
            changes["congestion_level"] = request.congestion_levels[index % len(request.congestion_levels)]
        if request.graph_sizes:
            changes["lightning_node_count"] = request.graph_sizes[index % len(request.graph_sizes)]
        if request.liquidity_levels:
            changes["liquidity_level"] = request.liquidity_levels[index % len(request.liquidity_levels)]
        return request.scenario.model_copy(update=changes)

    def _run_algorithms(self, request: ExperimentRequest, scenario) -> list[MeasuredResult]:
        if request.experiment_type == "utxo":
            return self._utxo_results(scenario)
        if request.experiment_type == "routing":
            return self._routing_results(scenario, request.routing_k)
        if request.experiment_type == "fee":
            return self._fee_results(scenario, request.static_fee_rate_sat_vb)
        if request.experiment_type == "strategy":
            return self._strategy_results(scenario, request)
        return self._ablation_results(scenario)

    @staticmethod
    def _utxo_results(scenario) -> list[MeasuredResult]:
        payment = scenario.payment_request
        estimate = estimate_dynamic_fee(scenario.mempool_state, 141, payment.urgency, payment.target_confirmation_blocks)
        shared = (scenario.wallet_utxos, payment.amount_sat or 0, estimate.recommended_fee_rate_sat_vb)
        selections = [
            greedy_select(*shared),
            branch_and_bound_select(*shared),
            weighted_select(*shared),
        ]
        return [
            MeasuredResult(
                result.algorithm,
                result.feasible,
                {
                    "selected_input_count": len(result.selected_utxos),
                    "selected_value_sat": result.total_selected_value_sat,
                    "transaction_vbytes": result.estimated_vbytes,
                    "fee_sat": result.estimated_fee_sat,
                    "change_sat": result.change_sat,
                    "privacy_risk": result.privacy_risk,
                    "execution_time_ms": result.runtime_ms,
                    "nodes_explored": result.nodes_explored,
                },
                [result.termination_reason] if result.termination_reason else [],
            )
            for result in selections
        ]

    @staticmethod
    def _routing_results(scenario, routing_k: int) -> list[MeasuredResult]:
        payment = scenario.payment_request
        amount = payment.amount_sat or 0
        weights = RoutingWeights()
        candidates = [
            bfs_route(scenario.lightning_graph, amount, weights),
            dijkstra_route(scenario.lightning_graph, amount, weights),
            min_cost_flow_route(scenario.lightning_graph, amount, weights),
            *k_shortest_routes(scenario.lightning_graph, amount, weights, k=routing_k),
        ]
        return [
            MeasuredResult(
                candidate.algorithm,
                candidate.feasible,
                {
                    "hop_count": candidate.hop_count,
                    "routing_fee_sat": candidate.routing_fee_sat,
                    "predicted_success_probability": candidate.predicted_success_probability,
                    "latency_ms": candidate.latency_ms,
                    "path_score": candidate.total_route_score,
                    "execution_time_ms": candidate.runtime_ms,
                },
                [candidate.rejection_reason] if candidate.rejection_reason else [],
            )
            for candidate in candidates
        ]

    @staticmethod
    def _fee_results(scenario, static_fee_rate: float) -> list[MeasuredResult]:
        payment = scenario.payment_request
        dynamic = estimate_dynamic_fee(scenario.mempool_state, 141, payment.urgency, payment.target_confirmation_blocks)
        static = static_fee_baseline(
            scenario.mempool_state, 141, payment.target_confirmation_blocks, static_fee_rate
        )
        return [
            MeasuredResult(
                "dynamic_fee_estimator",
                True,
                {
                    "fee_rate_sat_vb": dynamic.recommended_fee_rate_sat_vb,
                    "estimated_fee_sat": dynamic.estimated_fee_sat,
                    "expected_confirmation_blocks": dynamic.estimated_confirmation_blocks,
                    "probability_meeting_target": dynamic.probability_meeting_target,
                },
                [],
            ),
            MeasuredResult(
                "static_fee_baseline",
                True,
                {
                    "fee_rate_sat_vb": static.recommended_fee_rate_sat_vb,
                    "estimated_fee_sat": static.estimated_fee_sat,
                    "expected_confirmation_blocks": static.estimated_confirmation_blocks,
                    "probability_meeting_target": static.probability_meeting_target,
                },
                [],
            ),
        ]

    @staticmethod
    def _strategy_results(scenario, request: ExperimentRequest) -> list[MeasuredResult]:
        profile = request.optimization_profiles[0] if request.optimization_profiles else OptimizationProfile.BALANCED
        urgency = request.urgency_levels[0] if request.urgency_levels else Urgency.NORMAL
        payment = scenario.payment_request.model_copy(update={"optimization_profile": profile, "urgency": urgency})
        output = PaymentOptimizer().recommend(payment, scenario)
        return [
            MeasuredResult(
                strategy.name,
                strategy.feasible,
                {
                    "payment_rail": strategy.payment_rail.value,
                    "total_cost_sat": strategy.estimated_fee_sat,
                    "normalized_cost": strategy.normalized_cost or 0,
                    "latency_ms": strategy.estimated_latency,
                    "failure_risk": strategy.failure_risk,
                    "privacy_risk": strategy.privacy_risk,
                    "final_score": strategy.final_score or 0,
                    "rank": strategy.rank or 0,
                },
                strategy.rejection_reasons,
            )
            for strategy in output.all_strategies
        ]

    @staticmethod
    def _ablation_results(scenario) -> list[MeasuredResult]:
        payment = scenario.payment_request
        configurations = {
            "full_system": None,
            "no_privacy_objective": {"cost": 1 / 3, "failure": 1 / 3, "latency": 1 / 3, "privacy": 0.0},
            "cost_only_baseline": {"cost": 1.0, "failure": 0.0, "latency": 0.0, "privacy": 0.0},
        }
        results: list[MeasuredResult] = []
        for name, weights in configurations.items():
            output = PaymentOptimizer().recommend(payment, scenario, custom_weights=weights)
            winner = output.recommended_strategy
            results.append(
                MeasuredResult(
                    name,
                    winner is not None,
                    {
                        "winner_cost_sat": winner.estimated_fee_sat if winner else 0,
                        "winner_latency_ms": winner.estimated_latency if winner else 0,
                        "winner_failure_risk": winner.failure_risk if winner else 1,
                        "winner_privacy_risk": winner.privacy_risk if winner else 1,
                        "winner_score": winner.final_score if winner and winner.final_score else 0,
                    },
                    [] if winner else [output.explanation],
                )
            )
        return results
