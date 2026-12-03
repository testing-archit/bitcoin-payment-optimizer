"""Synthetic ML dataset, train, metadata, and prediction API."""

import json
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.schemas import (
    MLDatasetRequest,
    MLDatasetResponse,
    MLModelReport,
    MLPredictionRequest,
    MLPredictionResponse,
    MLTrainingRequest,
    MLTrainingResponse,
)
from app.database.models import MLModelMetadataRecord
from app.database.session import get_db
from app.ml.features import FEATURE_NAMES, LABEL_NAME, build_feature_frame
from app.ml.predict import predict_success_probability
from app.ml.train import generate_synthetic_route_dataset, save_dataset, train_models

router = APIRouter(prefix="/ml", tags=["ml"])


def _generated_directory() -> Path:
    return get_settings().data_directory / "generated"


def _models_directory() -> Path:
    return get_settings().data_directory / "models"


def _report(record: MLModelMetadataRecord) -> MLModelReport:
    return MLModelReport(
        model_id=record.model_id,
        model_name=record.model_name,
        artifact_path=record.artifact_path,
        feature_names=json.loads(record.feature_names_json),
        metrics=json.loads(record.metrics_json),
        random_seed=record.random_seed,
    )


@router.post("/generate-dataset", response_model=MLDatasetResponse, status_code=status.HTTP_201_CREATED)
def generate_dataset(request: MLDatasetRequest) -> MLDatasetResponse:
    """Create optionally persisted synthetic route labels for reproducible local training."""
    dataset = generate_synthetic_route_dataset(request.size, request.random_seed)
    path = save_dataset(dataset, _generated_directory(), request.random_seed) if request.save_csv else None
    return MLDatasetResponse(
        rows=len(dataset),
        random_seed=request.random_seed,
        success_rate=round(float(dataset[LABEL_NAME].mean()), 4),
        feature_names=FEATURE_NAMES,
        csv_path=str(path) if path else None,
    )


def _load_dataset(dataset_path: str | None, size: int, random_seed: int) -> pd.DataFrame:
    if dataset_path is None:
        return generate_synthetic_route_dataset(size, random_seed)
    safe_path = _generated_directory() / Path(dataset_path).name
    if not safe_path.exists():
        raise FileNotFoundError("Synthetic dataset file not found")
    dataset = pd.read_csv(safe_path)
    build_feature_frame(dataset)
    if LABEL_NAME not in dataset:
        raise ValueError(f"Dataset must contain {LABEL_NAME}")
    return dataset


@router.post("/train", response_model=MLTrainingResponse, status_code=status.HTTP_201_CREATED)
def train(request: MLTrainingRequest, database: Session = Depends(get_db)) -> MLTrainingResponse:
    """Train selected models with stratified train/validation/test splits and persist artifacts."""
    try:
        dataset = _load_dataset(request.dataset_path, request.synthetic_dataset_size, request.random_seed)
        trained_models = train_models(
            dataset,
            request.model_names,
            request.random_seed,
            _models_directory(),
            request.cross_validation_folds,
        )
    except (ValueError, FileNotFoundError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    reports: list[MLModelReport] = []
    for trained in trained_models:
        record = MLModelMetadataRecord(
            model_id=trained.model_id,
            model_name=trained.model_name,
            artifact_path=str(trained.artifact_path),
            feature_names_json=json.dumps(FEATURE_NAMES),
            metrics_json=json.dumps(trained.metrics),
            random_seed=request.random_seed,
        )
        database.add(record)
        reports.append(
            MLModelReport(
                model_id=trained.model_id,
                model_name=trained.model_name,
                artifact_path=str(trained.artifact_path),
                feature_names=FEATURE_NAMES,
                metrics=trained.metrics,
                random_seed=request.random_seed,
            )
        )
    database.commit()
    selected = max(
        reports,
        key=lambda report: float(report.metrics.get("selection_score", float("-inf"))),
        default=None,
    )
    return MLTrainingResponse(
        models=reports,
        selected_model_id=selected.model_id if selected else None,
        selection_reason=(
            f"Selected {selected.model_name} using validation ROC-AUC, Brier score, and F1; "
            "the reported test metrics remain held out."
            if selected
            else "No model was selected."
        ),
    )


@router.get("/models", response_model=list[MLModelReport])
def list_models(database: Session = Depends(get_db)) -> list[MLModelReport]:
    """List locally persisted model metadata without loading potentially large artifacts."""
    records = database.scalars(
        select(MLModelMetadataRecord).order_by(MLModelMetadataRecord.created_at.desc())
    )
    return [_report(record) for record in records]


@router.post("/predict", response_model=MLPredictionResponse)
def predict(request: MLPredictionRequest, database: Session = Depends(get_db)) -> MLPredictionResponse:
    """Predict one route's success only after a route candidate has already been generated."""
    record = database.get(MLModelMetadataRecord, request.model_id)
    if record is None:
        raise HTTPException(status_code=404, detail="ML model metadata not found")
    try:
        probability = predict_success_probability(Path(record.artifact_path), request.features)
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return MLPredictionResponse(
        model_id=request.model_id,
        predicted_success_probability=round(probability, 4),
    )
