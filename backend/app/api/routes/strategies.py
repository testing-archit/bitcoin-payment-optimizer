"""Integrated payment-recommendation endpoint over a persisted synthetic scenario."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.schemas import RecommendationRequest, RecommendationResponse
from app.database.models import MLModelMetadataRecord, PaymentStrategyResultRecord
from app.database.repository import ScenarioRepository
from app.database.session import get_db
from app.services.payment_optimizer import PaymentOptimizer

router = APIRouter(prefix="/strategies", tags=["strategies"])


@router.post("/recommend", response_model=RecommendationResponse)
def recommend_strategy(
    request: RecommendationRequest,
    database: Session = Depends(get_db),
) -> RecommendationResponse:
    """Rank complete safe simulated strategies and persist the recommendation payload."""
    scenario = ScenarioRepository(database).get(request.scenario_id)
    if scenario is None:
        raise HTTPException(status_code=404, detail="Scenario not found")
    model_path: Path | None = None
    if request.ml_model_id:
        model = database.get(MLModelMetadataRecord, request.ml_model_id)
        if model is None:
            raise HTTPException(status_code=404, detail="ML model metadata not found")
        model_path = Path(model.artifact_path)
    try:
        result = PaymentOptimizer().recommend(
            request.payment,
            scenario,
            custom_weights=request.custom_weights,
            model_artifact_path=model_path,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    for strategy in result.all_strategies:
        database.add(
            PaymentStrategyResultRecord(
                scenario_id=scenario.scenario_id,
                strategy_id=strategy.strategy_id,
                rank=strategy.rank,
                is_recommended=(
                    result.recommended_strategy is not None
                    and strategy.strategy_id == result.recommended_strategy.strategy_id
                ),
                payload_json=strategy.model_dump_json(),
            )
        )
    database.commit()
    return RecommendationResponse(
        recommended_strategy=result.recommended_strategy,
        runner_up_strategies=result.runner_up_strategies,
        pareto_frontier=result.pareto_frontier,
        rejected_strategies=result.rejected_strategies,
        all_strategies=result.all_strategies,
        explanation=result.explanation,
        weights=result.weights,
        scenario_summary={
            "scenario_id": scenario.scenario_id,
            "preset": scenario.preset,
            "random_seed": scenario.random_seed,
            "wallet_utxo_count": len(scenario.wallet_utxos),
            "congestion_level": scenario.mempool_state.congestion_level,
            "lightning_node_count": len(scenario.lightning_graph.nodes),
            "data_label": "Simulated input assumptions",
        },
    )
