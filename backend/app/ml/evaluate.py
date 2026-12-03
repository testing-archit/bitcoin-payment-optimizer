"""Held-out ML evaluation metrics and model-comparison payload construction."""

import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_predict, cross_validate
from sklearn.inspection import permutation_importance

from app.ml.calibration import calibration_curve_data


def expected_calibration_error(labels: np.ndarray, probabilities: np.ndarray, bins: int = 10) -> float:
    """Measure the weighted gap between predicted confidence and observed success frequency."""
    edges = np.linspace(0.0, 1.0, bins + 1)
    total = len(labels)
    error = 0.0
    for lower, upper in zip(edges[:-1], edges[1:], strict=True):
        mask = (probabilities >= lower) & (probabilities <= upper if upper == 1 else probabilities < upper)
        if not np.any(mask):
            continue
        error += float(mask.sum() / max(total, 1)) * abs(
            float(probabilities[mask].mean()) - float(labels[mask].mean())
        )
    return round(error, 4)


def evaluate_probabilities(labels: np.ndarray, probabilities: np.ndarray) -> dict:
    """Measure held-out classifier performance, retaining calibration data for the dashboard."""
    predictions = (probabilities >= 0.5).astype(int)
    return {
        "roc_auc": round(float(roc_auc_score(labels, probabilities)), 4),
        "f1": round(float(f1_score(labels, predictions, zero_division=0)), 4),
        "precision": round(float(precision_score(labels, predictions, zero_division=0)), 4),
        "recall": round(float(recall_score(labels, predictions, zero_division=0)), 4),
        "accuracy": round(float(accuracy_score(labels, predictions)), 4),
        "brier_score": round(float(brier_score_loss(labels, probabilities)), 4),
        "expected_calibration_error": expected_calibration_error(labels, probabilities),
        "confusion_matrix": confusion_matrix(labels, predictions).tolist(),
        "calibration_curve": calibration_curve_data(labels, probabilities),
        "evaluation_split": "held-out synthetic test data",
    }


def cross_validation_metrics(
    estimator: object,
    features: pd.DataFrame,
    labels: pd.Series,
    random_seed: int,
    folds: int = 3,
) -> dict[str, float | int]:
    """Estimate out-of-fold discrimination/calibration without touching the final test split."""
    if folds < 2:
        raise ValueError("cross-validation folds must be at least 2")
    splitter = StratifiedKFold(n_splits=folds, shuffle=True, random_state=random_seed)
    predictions = cross_val_predict(
        estimator,
        features,
        labels,
        cv=splitter,
        method="predict_proba",
    )[:, 1]
    fold_scores = cross_validate(
        estimator,
        features,
        labels,
        cv=splitter,
        scoring={"roc_auc": "roc_auc", "f1": "f1"},
        n_jobs=1,
    )
    return {
        "folds": folds,
        "roc_auc_mean": round(float(np.mean(fold_scores["test_roc_auc"])), 4),
        "roc_auc_std": round(float(np.std(fold_scores["test_roc_auc"])), 4),
        "f1_mean": round(float(np.mean(fold_scores["test_f1"])), 4),
        "f1_std": round(float(np.std(fold_scores["test_f1"])), 4),
        "brier_score": round(float(brier_score_loss(labels, predictions)), 4),
    }


def permutation_feature_importance(
    estimator: object,
    features: pd.DataFrame,
    labels: pd.Series,
    feature_names: list[str],
    random_seed: int,
) -> list[dict[str, float | str]]:
    """Estimate model-agnostic importance on held-out data without exposing the label as input."""
    importance = permutation_importance(
        estimator,
        features,
        labels,
        scoring="roc_auc",
        n_repeats=5,
        random_state=random_seed,
        n_jobs=1,
    ).importances_mean
    positive = np.maximum(importance, 0.0)
    if float(positive.sum()) == 0:
        positive = np.abs(importance)
    total = float(positive.sum())
    normalized = positive / total if total else np.zeros(len(feature_names))
    ranked = sorted(
        (
            {"feature": name, "importance": round(float(score), 6)}
            for name, score in zip(feature_names, normalized, strict=True)
        ),
        key=lambda item: item["importance"],
        reverse=True,
    )
    return ranked


def model_selection_score(metrics: dict) -> float:
    """Balance discrimination, calibration, and threshold performance for model selection."""
    return round(
        0.50 * float(metrics["roc_auc"])
        + 0.30 * (1.0 - float(metrics["brier_score"]))
        + 0.20 * float(metrics["f1"]),
        4,
    )
