from fastapi.testclient import TestClient

from app.main import app


def test_health_endpoint_reports_safe_simulation_mode() -> None:
    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["mode"] in {"synthetic/replayed simulation only", "synthetic simulation + live testnet"}
    assert "mainnet keys and addresses are refused" in payload["safety_notice"]


def test_recommendation_api_generates_ranked_strategies_for_a_persisted_scenario() -> None:
    with TestClient(app) as client:
        scenario = client.post("/api/scenarios/generate", json={"random_seed": 314}).json()
        response = client.post(
            "/api/strategies/recommend",
            json={
                "scenario_id": scenario["scenario_id"],
                "payment": {
                    "amount_sat": 100_000,
                    "urgency": "normal",
                    "target_confirmation_blocks": 3,
                    "preferred_mode": "auto",
                    "optimization_profile": "balanced",
                },
            },
        )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["recommended_strategy"]["rank"] == 1
    assert payload["all_strategies"]
    assert "simulated" in payload["explanation"].lower()


def test_trained_model_can_be_selected_by_recommendation_api() -> None:
    with TestClient(app) as client:
        trained = client.post(
            "/api/ml/train",
            json={"synthetic_dataset_size": 200, "model_names": ["logistic_regression"], "random_seed": 99},
        )
        assert trained.status_code == 201, trained.text
        model_id = trained.json()["models"][0]["model_id"]
        scenario = client.post("/api/scenarios/generate", json={"random_seed": 99}).json()
        response = client.post(
            "/api/strategies/recommend",
            json={
                "scenario_id": scenario["scenario_id"],
                "ml_model_id": model_id,
                "payment": {
                    "amount_sat": 100_000,
                    "urgency": "normal",
                    "target_confirmation_blocks": 3,
                    "preferred_mode": "lightning",
                    "optimization_profile": "reliability_optimized",
                },
            },
        )

    assert response.status_code == 200, response.text
    assert response.json()["all_strategies"]
