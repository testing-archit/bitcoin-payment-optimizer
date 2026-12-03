from fastapi.testclient import TestClient

from app.main import app


def test_routing_experiment_runs_same_seed_scenarios_and_exports_results() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/api/experiments/run",
            json={"experiment_type": "routing", "seeds": [21, 22], "routing_k": 2},
        )
        assert response.status_code == 200, response.text
        payload = response.json()["experiment"]
        assert payload["status"] == "completed"
        assert len(payload["runs"]) == 2
        experiment_id = payload["experiment_id"]
        exported = client.get(f"/api/experiments/{experiment_id}/export?format=csv")

    assert exported.status_code == 200
    assert "algorithm_name" in exported.text
    assert "bfs" in exported.text
