from app.core.schemas import ScenarioGenerationRequest
from app.simulation.scenario_generator import generate_scenario


def test_same_seed_produces_the_same_scenario_state() -> None:
    request = ScenarioGenerationRequest(random_seed=42)

    first = generate_scenario(request)
    second = generate_scenario(request)

    assert first.model_dump(exclude={"scenario_id", "created_at"}) == second.model_dump(
        exclude={"scenario_id", "created_at"}
    )


def test_different_seeds_produce_distinct_wallet_and_graph_data() -> None:
    first = generate_scenario(ScenarioGenerationRequest(random_seed=42))
    second = generate_scenario(ScenarioGenerationRequest(random_seed=43))

    assert first.wallet_utxos != second.wallet_utxos
    assert first.lightning_graph.channels != second.lightning_graph.channels


def test_scenario_api_persists_and_reloads_generated_scenario() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        created = client.post("/api/scenarios/generate", json={"random_seed": 7})
        assert created.status_code == 201
        scenario_id = created.json()["scenario_id"]
        loaded = client.get(f"/api/scenarios/{scenario_id}")

    assert loaded.status_code == 200
    assert loaded.json()["random_seed"] == 7
