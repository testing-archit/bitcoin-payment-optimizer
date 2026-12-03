"""Small persistence boundary that serializes Pydantic scenario payloads."""

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.schemas import Scenario
from app.database.models import ScenarioRecord


class ScenarioRepository:
    """Persist and retrieve deterministic scenario records."""

    def __init__(self, database: Session) -> None:
        self.database = database

    def save(self, scenario: Scenario) -> ScenarioRecord:
        record = ScenarioRecord(
            scenario_id=scenario.scenario_id,
            name=scenario.name,
            preset=scenario.preset,
            random_seed=scenario.random_seed,
            payload_json=scenario.model_dump_json(),
            created_at=scenario.created_at,
        )
        self.database.add(record)
        self.database.commit()
        self.database.refresh(record)
        return record

    def list(self) -> list[ScenarioRecord]:
        return list(
            self.database.scalars(select(ScenarioRecord).order_by(ScenarioRecord.created_at.desc()))
        )

    def get(self, scenario_id: str) -> Scenario | None:
        record = self.database.get(ScenarioRecord, scenario_id)
        return Scenario.model_validate(json.loads(record.payload_json)) if record else None
