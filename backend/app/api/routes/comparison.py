"""Traditional-wallet versus optimizer-platform comparison endpoints."""

from statistics import mean

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.schemas import (
    BenchmarkRequest,
    BenchmarkResponse,
    BenchmarkRow,
    ComparisonRequest,
    ComparisonResponse,
    ScenarioGenerationRequest,
)
from app.database.repository import ScenarioRepository
from app.database.session import get_db
from app.services.traditional_comparison import compare
from app.simulation.scenario_generator import PRESETS, generate_scenario

router = APIRouter(prefix="/comparison", tags=["comparison"])


@router.post("/run", response_model=ComparisonResponse)
def run_comparison(request: ComparisonRequest, database: Session = Depends(get_db)) -> ComparisonResponse:
    """Evaluate the traditional baseline and the platform on one persisted scenario."""
    scenario = ScenarioRepository(database).get(request.scenario_id)
    if scenario is None:
        raise HTTPException(status_code=404, detail="Scenario not found")
    payment = request.payment or scenario.payment_request
    result = compare(payment, scenario, request.static_fee_rate_sat_vb)
    return ComparisonResponse(
        scenario_summary={
            "scenario_id": scenario.scenario_id,
            "name": scenario.name,
            "preset": scenario.preset,
            "random_seed": scenario.random_seed,
            "amount_sat": payment.amount_sat,
            "congestion_level": scenario.mempool_state.congestion_level,
            "medium_fee_rate": scenario.mempool_state.medium_priority_fee_rate,
            "static_fee_rate": request.static_fee_rate_sat_vb,
            "wallet_utxo_count": len(scenario.wallet_utxos),
            "lightning_node_count": len(scenario.lightning_graph.nodes),
        },
        traditional=result.traditional,
        platform=result.platform,
        candidates_evaluated=result.candidates_evaluated,
        traditional_pool_rank=result.traditional_pool_rank,
        pool_size=result.pool_size,
        deltas=result.deltas,
        traditional_runtime_ms=result.traditional_runtime_ms,
        platform_runtime_ms=result.platform_runtime_ms,
        weights=result.weights,
    )


def _platform_wins(result) -> bool:
    """Compare both approaches on the shared-pool scale (lower weighted score wins)."""
    if result.platform is None:
        return False
    if not result.traditional.feasible:
        return True
    platform_score = result.platform_pool_score
    if platform_score is None or result.traditional.final_score is None:
        return False
    return platform_score <= result.traditional.final_score


def _share(values: list[bool]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


@router.post("/benchmark", response_model=BenchmarkResponse)
def run_benchmark(request: BenchmarkRequest) -> BenchmarkResponse:
    """Generate fresh seeded scenarios per preset and compare both approaches on each one."""
    presets = request.presets or sorted(PRESETS)
    unknown = [preset for preset in presets if preset not in PRESETS]
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown presets: {', '.join(unknown)}")
    rows: list[BenchmarkRow] = []
    for preset in presets:
        for seed in request.seeds:
            scenario = generate_scenario(ScenarioGenerationRequest(preset=preset, random_seed=seed))
            result = compare(scenario.payment_request, scenario, request.static_fee_rate_sat_vb)
            t, p = result.traditional, result.platform
            rows.append(
                BenchmarkRow(
                    preset=preset,
                    random_seed=seed,
                    congestion_level=scenario.mempool_state.congestion_level,
                    platform_rail=p.payment_rail if p else None,
                    traditional_fee_sat=t.estimated_fee_sat if t.feasible else None,
                    platform_fee_sat=p.estimated_fee_sat if p else None,
                    traditional_latency_ms=t.estimated_latency if t.feasible else None,
                    platform_latency_ms=p.estimated_latency if p else None,
                    traditional_success=t.success_probability if t.feasible else None,
                    platform_success=p.success_probability if p else None,
                    traditional_privacy_risk=t.privacy_risk if t.feasible else None,
                    platform_privacy_risk=p.privacy_risk if p else None,
                    platform_wins_score=_platform_wins(result),
                )
            )
    paired = [r for r in rows if r.traditional_fee_sat is not None and r.platform_fee_sat is not None]
    summary: dict[str, float] = {"scenarios": len(rows), "paired_scenarios": len(paired)}
    if paired:
        summary.update(
            {
                "mean_traditional_fee_sat": round(mean(r.traditional_fee_sat for r in paired), 2),
                "mean_platform_fee_sat": round(mean(r.platform_fee_sat for r in paired), 2),
                "mean_traditional_latency_ms": round(mean(r.traditional_latency_ms for r in paired), 2),
                "mean_platform_latency_ms": round(mean(r.platform_latency_ms for r in paired), 2),
                "mean_traditional_success": round(mean(r.traditional_success for r in paired), 4),
                "mean_platform_success": round(mean(r.platform_success for r in paired), 4),
                "mean_traditional_privacy_risk": round(mean(r.traditional_privacy_risk for r in paired), 4),
                "mean_platform_privacy_risk": round(mean(r.platform_privacy_risk for r in paired), 4),
                "fee_win_rate": _share([r.platform_fee_sat <= r.traditional_fee_sat for r in paired]),
                "latency_win_rate": _share([r.platform_latency_ms <= r.traditional_latency_ms for r in paired]),
                "success_win_rate": _share([r.platform_success >= r.traditional_success for r in paired]),
                "privacy_win_rate": _share([r.platform_privacy_risk <= r.traditional_privacy_risk for r in paired]),
            }
        )
    summary["overall_score_win_rate"] = _share([r.platform_wins_score for r in rows])
    return BenchmarkResponse(rows=rows, summary=summary)
