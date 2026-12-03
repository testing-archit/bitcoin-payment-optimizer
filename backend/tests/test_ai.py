from fastapi.testclient import TestClient

from app.api.routes import ai
from app.config import Settings
from app.core.schemas import ScenarioGenerationRequest
from app.main import app
from app.services.ai_context import build_scenario_context, render_context
from app.simulation.scenario_generator import generate_scenario


def _without_key(monkeypatch) -> None:
    monkeypatch.setattr(ai, "get_settings", lambda: Settings(gemini_api_key=None))


def test_ai_endpoints_report_disabled_without_a_key(monkeypatch) -> None:
    _without_key(monkeypatch)
    with TestClient(app) as client:
        status = client.get("/api/ai/status").json()
        chat = client.post("/api/ai/chat", json={"messages": [{"role": "user", "content": "hi"}]})
        spoken = client.post("/api/ai/speak", json={"text": "hi"})
        with client.websocket_connect("/api/ai/live") as socket:
            live = socket.receive_json()

    assert status["enabled"] is False
    assert chat.status_code == 503
    assert spoken.status_code == 503
    assert live["type"] == "error"


def test_chat_rejects_unknown_scenario_before_calling_gemini(monkeypatch) -> None:
    monkeypatch.setattr(ai, "get_settings", lambda: Settings(gemini_api_key="test-key"))
    with TestClient(app) as client:
        response = client.post("/api/ai/chat", json={"scenario_id": "missing", "messages": [{"role": "user", "content": "hi"}]})
    assert response.status_code == 404


def test_context_is_grounded_in_measured_comparison() -> None:
    scenario = generate_scenario(ScenarioGenerationRequest(preset="urgent_payment", random_seed=3))
    context = build_scenario_context(scenario, 10.0)
    rendered = render_context(context)

    assert context["comparison"]["traditional"]["rail"] == "onchain"
    assert context["comparison"]["traditional"]["fee_rate_sat_vb"] == 10.0
    assert context["scenario"]["payment_amount_sat"] == scenario.payment_request.amount_sat
    assert "SIMULATOR CONTEXT" in rendered and len(rendered) <= 12_100
