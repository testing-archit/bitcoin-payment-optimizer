"""Persisted-model prediction helpers used after graph search generates candidates."""

from pathlib import Path

import joblib
import pandas as pd

from app.ml.features import build_feature_frame


def predict_success_probability(artifact_path: Path, features: dict[str, float]) -> float:
    """Load one local artifact and predict the route success probability in [0, 1]."""
    if not artifact_path.exists():
        raise FileNotFoundError("ML model artifact is unavailable")
    payload = joblib.load(artifact_path)
    frame = build_feature_frame(pd.DataFrame([features]))
    probability = float(payload["pipeline"].predict_proba(frame)[0, 1])
    return min(1.0, max(0.0, probability))
