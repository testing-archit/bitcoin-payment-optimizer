"""Synthetic labeled data generation and reproducible train/validation/test model training."""

from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.ml.evaluate import (
    cross_validation_metrics,
    evaluate_probabilities,
    model_selection_score,
    permutation_feature_importance,
)
from app.ml.features import FEATURE_NAMES, LABEL_NAME, build_feature_frame
from app.simulation.failure_generator import synthetic_route_success_probability


def generate_synthetic_route_dataset(size: int, random_seed: int) -> pd.DataFrame:
    """Generate synthetic labeled routes from a hidden noisy simulation process.

    Feature rows are generated independently of model training. Labels use the isolated
    `failure_generator` process and are never added as a model feature, preventing explicit
    label leakage while still enabling controlled experiments.
    """
    if size < 100:
        raise ValueError("Synthetic dataset size must be at least 100")
    rng = np.random.default_rng(random_seed)
    payment = np.clip(rng.lognormal(np.log(150_000), 1.15, size), 1_000, 5_000_000).astype(int)
    hops = rng.integers(1, 8, size)
    liquidity_ratio = np.clip(rng.lognormal(0.5, 0.75, size), 0.2, 12)
    minimum_liquidity = (payment * liquidity_ratio).astype(int)
    mean_liquidity = (minimum_liquidity * rng.uniform(1.05, 4.0, size)).astype(int)
    mean_success = np.clip(rng.normal(0.88, 0.10, size), 0.25, 0.995)
    total_latency = rng.gamma(shape=hops * 1.8, scale=28.0)
    fee = (hops * (rng.uniform(0.1, 2.0, size) + payment * rng.uniform(50, 1_000, size) / 1_000_000)).round(4)
    frame = pd.DataFrame(
        {
            "payment_amount_sat": payment,
            "hop_count": hops,
            "total_routing_fee_sat": fee,
            "mean_channel_liquidity_sat": mean_liquidity,
            "minimum_channel_liquidity_sat": minimum_liquidity,
            "liquidity_to_payment_ratio": minimum_liquidity / payment,
            "average_node_degree": rng.uniform(2, 18, size),
            "average_node_centrality": rng.uniform(0.01, 0.65, size),
            "average_channel_age_days": rng.uniform(7, 2_500, size),
            "minimum_channel_age_days": rng.uniform(1, 1_000, size),
            "previous_failure_rate": 1 - mean_success,
            "mean_channel_success_rate": mean_success,
            "total_latency_ms": total_latency,
            "congestion_indicator": rng.integers(0, 3, size),
        }
    )
    frame[LABEL_NAME] = [
        int(
            rng.random()
            < synthetic_route_success_probability(
                payment_amount_sat=int(row.payment_amount_sat),
                minimum_liquidity_sat=int(row.minimum_channel_liquidity_sat),
                hop_count=int(row.hop_count),
                mean_channel_success_rate=float(row.mean_channel_success_rate),
                total_latency_ms=float(row.total_latency_ms),
                rng=rng,
            )
        )
        for row in frame.itertuples(index=False)
    ]
    return frame


def save_dataset(dataset: pd.DataFrame, output_directory: Path, random_seed: int) -> Path:
    """Persist a synthetic dataset as clearly named local CSV research input."""
    output_directory.mkdir(parents=True, exist_ok=True)
    path = output_directory / f"synthetic_routes_seed_{random_seed}_{uuid4().hex[:8]}.csv"
    dataset.to_csv(path, index=False)
    return path


def _estimator(model_name: str, random_seed: int):
    if model_name == "logistic_regression":
        return Pipeline(
            [("scaler", StandardScaler()), ("classifier", LogisticRegression(max_iter=1_000, random_state=random_seed))]
        ), "Logistic Regression"
    if model_name == "random_forest":
        return RandomForestClassifier(
            n_estimators=180, min_samples_leaf=3, random_state=random_seed, n_jobs=-1
        ), "Random Forest"
    if model_name == "boosted":
        try:
            from xgboost import XGBClassifier

            return XGBClassifier(
                n_estimators=150,
                max_depth=4,
                learning_rate=0.06,
                random_state=random_seed,
                eval_metric="logloss",
            ), "XGBoost"
        except (ImportError, OSError):
            return HistGradientBoostingClassifier(random_state=random_seed), "HistGradientBoosting (XGBoost fallback)"
    raise ValueError(f"Unsupported model: {model_name}")


@dataclass
class TrainedModel:
    model_id: str
    model_name: str
    pipeline: object
    metrics: dict
    artifact_path: Path


def train_models(
    dataset: pd.DataFrame,
    model_names: list[str],
    random_seed: int,
    models_directory: Path,
    cross_validation_folds: int = 3,
) -> list[TrainedModel]:
    """Fit requested models and report metrics only from a stratified held-out test split."""
    features = build_feature_frame(dataset)
    if LABEL_NAME not in dataset:
        raise ValueError(f"Dataset must contain {LABEL_NAME}")
    labels = dataset[LABEL_NAME].astype(int)
    if labels.nunique() < 2:
        raise ValueError("Synthetic dataset needs both success and failure labels")
    if labels.value_counts().min() < cross_validation_folds:
        raise ValueError("Each label needs at least as many rows as cross-validation folds")
    train_validation_x, test_x, train_validation_y, test_y = train_test_split(
        features, labels, test_size=0.2, random_state=random_seed, stratify=labels
    )
    train_x, validation_x, train_y, validation_y = train_test_split(
        train_validation_x,
        train_validation_y,
        test_size=0.25,
        random_state=random_seed,
        stratify=train_validation_y,
    )
    models_directory.mkdir(parents=True, exist_ok=True)
    trained: list[TrainedModel] = []
    for requested_name in model_names:
        estimator, display_name = _estimator(requested_name, random_seed)
        cv_metrics = cross_validation_metrics(
            estimator,
            train_validation_x,
            train_validation_y,
            random_seed,
            cross_validation_folds,
        )
        estimator.fit(train_x, train_y)
        validation_probability = estimator.predict_proba(validation_x)[:, 1]
        test_probability = estimator.predict_proba(test_x)[:, 1]
        metrics = evaluate_probabilities(test_y.to_numpy(), test_probability)
        validation_metrics = evaluate_probabilities(validation_y.to_numpy(), validation_probability)
        metrics["validation_metrics"] = {
            "roc_auc": validation_metrics["roc_auc"],
            "f1": validation_metrics["f1"],
            "brier_score": validation_metrics["brier_score"],
        }
        metrics["dataset_split"] = {
            "train": len(train_x),
            "validation": len(validation_x),
            "test": len(test_x),
        }
        metrics["cross_validation"] = cv_metrics
        metrics["feature_importance"] = permutation_feature_importance(
            estimator,
            test_x,
            test_y,
            FEATURE_NAMES,
            random_seed,
        )
        metrics["selection_score"] = model_selection_score(validation_metrics)
        model_id = str(uuid4())
        artifact_path = models_directory / f"{requested_name}_{model_id}.joblib"
        joblib.dump(
            {
                "pipeline": estimator,
                "feature_names": FEATURE_NAMES,
                "model_name": display_name,
                "random_seed": random_seed,
            },
            artifact_path,
        )
        trained.append(TrainedModel(model_id, display_name, estimator, metrics, artifact_path))
    return trained
