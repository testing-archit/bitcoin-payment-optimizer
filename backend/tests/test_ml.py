from pathlib import Path

from app.ml.features import FEATURE_NAMES, build_feature_frame
from app.ml.predict import predict_success_probability
from app.ml.train import generate_synthetic_route_dataset, train_models


def test_feature_pipeline_selects_all_route_features() -> None:
    dataset = generate_synthetic_route_dataset(300, 42)

    features = build_feature_frame(dataset)

    assert list(features.columns) == FEATURE_NAMES
    assert len(features) == 300


def test_train_predict_lifecycle_returns_probability_in_unit_interval(tmp_path: Path) -> None:
    dataset = generate_synthetic_route_dataset(400, 3)
    trained = train_models(dataset, ["logistic_regression"], 3, tmp_path)
    probability = predict_success_probability(
        trained[0].artifact_path,
        dataset.iloc[0][FEATURE_NAMES].astype(float).to_dict(),
    )

    assert len(trained) == 1
    assert 0 <= probability <= 1
    assert "roc_auc" in trained[0].metrics
    assert "cross_validation" in trained[0].metrics
    importance = trained[0].metrics["feature_importance"]
    assert len(importance) == len(FEATURE_NAMES)
    assert abs(sum(item["importance"] for item in importance) - 1.0) < 0.001
    assert "selection_score" in trained[0].metrics
    assert 0 <= trained[0].metrics["expected_calibration_error"] <= 1
