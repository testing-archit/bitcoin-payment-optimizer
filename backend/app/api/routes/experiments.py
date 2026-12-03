"""Local experiment execution, retrieval, and actual-results export endpoints."""

import csv
import io
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.schemas import ExperimentDetail, ExperimentRequest, ExperimentRunResponse, ExperimentSummary
from app.database.models import AlgorithmResultRecord, ExperimentRecord, ExperimentRunRecord
from app.database.session import get_db
from app.services.experiment_runner import ExperimentRunner

router = APIRouter(prefix="/experiments", tags=["experiments"])


def _summary(record: ExperimentRecord) -> ExperimentSummary:
    return ExperimentSummary(
        experiment_id=record.experiment_id,
        experiment_type=record.experiment_type,
        status=record.status,
        parameters=json.loads(record.parameters_json),
        aggregate_metrics=json.loads(record.aggregate_metrics_json) if record.aggregate_metrics_json else None,
        created_at=record.created_at,
        completed_at=record.completed_at,
    )


def _detail(record: ExperimentRecord, database: Session) -> ExperimentDetail:
    runs = list(
        database.scalars(
            select(ExperimentRunRecord)
            .where(ExperimentRunRecord.experiment_id == record.experiment_id)
            .order_by(ExperimentRunRecord.created_at)
        )
    )
    serialized_runs = []
    for run in runs:
        results = list(
            database.scalars(
                select(AlgorithmResultRecord)
                .where(AlgorithmResultRecord.run_id == run.run_id)
                .order_by(AlgorithmResultRecord.created_at)
            )
        )
        serialized_runs.append(
            {
                "run_id": run.run_id,
                "random_seed": run.random_seed,
                "scenario_id": run.scenario_id,
                "status": run.status,
                "runtime_ms": run.runtime_ms,
                "metrics": json.loads(run.metrics_json),
                "algorithm_results": [
                    {
                        "algorithm_name": result.algorithm_name,
                        "feasible": result.feasible,
                        "metrics": json.loads(result.metrics_json),
                        "warnings": json.loads(result.warnings_json),
                    }
                    for result in results
                ],
            }
        )
    return ExperimentDetail(**_summary(record).model_dump(), runs=serialized_runs)


@router.post("/run", response_model=ExperimentRunResponse)
def run_experiment(request: ExperimentRequest, database: Session = Depends(get_db)) -> ExperimentRunResponse:
    """Synchronously run bounded fair comparisons using all algorithms on each same-seed scenario."""
    try:
        record = ExperimentRunner(database).run(request)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return ExperimentRunResponse(experiment=_detail(record, database))


@router.get("", response_model=list[ExperimentSummary])
def list_experiments(database: Session = Depends(get_db)) -> list[ExperimentSummary]:
    records = database.scalars(select(ExperimentRecord).order_by(ExperimentRecord.created_at.desc()))
    return [_summary(record) for record in records]


@router.get("/{experiment_id}", response_model=ExperimentDetail)
def get_experiment(experiment_id: str, database: Session = Depends(get_db)) -> ExperimentDetail:
    record = database.get(ExperimentRecord, experiment_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Experiment not found")
    return _detail(record, database)


@router.get("/{experiment_id}/export")
def export_experiment(
    experiment_id: str,
    format: str = "json",
    database: Session = Depends(get_db),
) -> Response:
    """Export recorded results only; no placeholder statistics are synthesized for export."""
    record = database.get(ExperimentRecord, experiment_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Experiment not found")
    detail = _detail(record, database).model_dump(mode="json")
    if format == "json":
        return Response(
            content=json.dumps(detail, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{experiment_id}.json"'},
        )
    if format == "csv":
        buffer = io.StringIO()
        rows = []
        for run in detail["runs"]:
            for result in run["algorithm_results"]:
                rows.append(
                    {
                        "experiment_id": experiment_id,
                        "seed": run["random_seed"],
                        "scenario_id": run["scenario_id"],
                        "algorithm_name": result["algorithm_name"],
                        "feasible": result["feasible"],
                        **result["metrics"],
                    }
                )
        field_names = sorted({field for row in rows for field in row})
        writer = csv.DictWriter(buffer, fieldnames=field_names)
        writer.writeheader()
        writer.writerows(rows)
        return Response(
            content=buffer.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{experiment_id}.csv"'},
        )
    raise HTTPException(status_code=422, detail="format must be json or csv")
