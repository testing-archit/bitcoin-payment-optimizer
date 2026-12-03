"""Probability calibration data utilities for reliability-model inspection."""

import numpy as np
from sklearn.calibration import calibration_curve


def calibration_curve_data(labels: np.ndarray, probabilities: np.ndarray, bins: int = 10) -> list[dict[str, float]]:
    """Return plotting-ready observed versus predicted probabilities on held-out data."""
    observed, predicted = calibration_curve(labels, probabilities, n_bins=bins, strategy="quantile")
    return [
        {"mean_predicted_probability": round(float(pred), 4), "observed_success_rate": round(float(obs), 4)}
        for pred, obs in zip(predicted, observed, strict=True)
    ]
