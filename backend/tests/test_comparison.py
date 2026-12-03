from fastapi.testclient import TestClient

from app.core.schemas import ScenarioGenerationRequest
from app.main import app
from app.services.traditional_comparison import TRADITIONAL_STRATEGY_NAME, compare
from app.simulation.scenario_generator import generate_scenario


def test_traditional_baseline_is_onchain_fixed_fee_and_scored_in_shared_pool() -> None:
    scenario = generate_scenario(ScenarioGenerationRequest(preset="high_congestion_high_liquidity", random_seed=7))
    result = compare(scenario.payment_request, scenario, static_fee_rate_sat_vb=10.0)

    assert result.traditional.name == TRADITIONAL_STRATEGY_NAME
    assert result.traditional.payment_rail == "onchain"
    assert result.traditional.fee_rate_sat_vb == 10.0
    assert result.platform is not None
    assert result.traditional_pool_rank is not None
    assert 1 <= result.traditional_pool_rank <= result.pool_size
    assert result.deltas["success_gain_pp"] == round(
        (result.platform.success_probability - result.traditional.success_probability) * 100, 2
    )
    # Both scores must come from the same normalized pool to be comparable.
    assert result.platform_pool_score is not None
    assert result.traditional.final_score is not None
    assert 0 <= result.platform_pool_score <= 1


def test_comparison_api_and_benchmark_endpoints() -> None:
    with TestClient(app) as client:
        scenario = client.post("/api/scenarios/generate", json={"random_seed": 99}).json()
        single = client.post("/api/comparison/run", json={"scenario_id": scenario["scenario_id"]})
        benchmark = client.post(
            "/api/comparison/benchmark",
            json={"seeds": [1, 2], "presets": ["small_payment", "urgent_payment"]},
        )
        missing = client.post("/api/comparison/run", json={"scenario_id": "nope"})
        bad_preset = client.post("/api/comparison/benchmark", json={"presets": ["nope"]})

    assert single.status_code == 200, single.text
    assert single.json()["traditional"]["payment_rail"] == "onchain"
    assert benchmark.status_code == 200, benchmark.text
    body = benchmark.json()
    assert len(body["rows"]) == 4
    assert 0 <= body["summary"]["overall_score_win_rate"] <= 1
    assert missing.status_code == 404
    assert bad_preset.status_code == 422
