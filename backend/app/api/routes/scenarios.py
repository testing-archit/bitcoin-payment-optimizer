"""Persisted deterministic-scenario endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.schemas import Scenario, ScenarioGenerationRequest
from app.database.repository import ScenarioRepository
from app.database.session import get_db
from app.simulation.scenario_generator import PRESETS, generate_scenario

router = APIRouter(prefix="/scenarios", tags=["scenarios"])


@router.post("/generate", response_model=Scenario, status_code=status.HTTP_201_CREATED)
def generate_and_store_scenario(
    request: ScenarioGenerationRequest,
    database: Session = Depends(get_db),
) -> Scenario:
    """Generate and save a reproducible synthetic scenario; no external network is queried."""
    try:
        scenario = generate_scenario(request)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    ScenarioRepository(database).save(scenario)
    return scenario


@router.get("", response_model=list[Scenario])
def list_scenarios(database: Session = Depends(get_db)) -> list[Scenario]:
    """Return all stored scenarios, newest first."""
    repository = ScenarioRepository(database)
    return [
        Scenario.model_validate_json(record.payload_json)
        for record in repository.list()
    ]


@router.get("/presets", response_model=list[str])
def list_presets() -> list[str]:
    """Expose supported repeatable scenario presets for dashboard controls."""
    return sorted(PRESETS)


@router.get("/{scenario_id}", response_model=Scenario)
def get_scenario(scenario_id: str, database: Session = Depends(get_db)) -> Scenario:
    """Load a previously generated synthetic scenario by its opaque identifier."""
    scenario = ScenarioRepository(database).get(scenario_id)
    if scenario is None:
        raise HTTPException(status_code=404, detail="Scenario not found")
    return scenario
