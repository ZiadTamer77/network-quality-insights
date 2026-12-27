"""Retraining: a new model takes over only if it is clearly better."""

import mlflow
from mlflow import MlflowClient

from ml.generate_data import generate
from ml.train import main as train


def champion() -> str:
    return str(MlflowClient().get_model_version_by_alias("network-quality", "champion").version)


def test_only_a_better_model_takes_over(tmp_path):
    mlflow.set_tracking_uri(f"sqlite:///{tmp_path}/mlflow.db")
    mlflow.create_experiment("network-quality", artifact_location=(tmp_path / "artifacts").as_uri())
    data, promoted = tmp_path / "sessions.csv", tmp_path / "promoted"

    generate(rows=5000, seed=1).to_csv(data, index=False)
    train(str(data), alpha=1.0)
    assert champion() == "1"  # the first model has no rival

    generate(rows=5000, seed=2).to_csv(data, index=False)
    train(str(data), alpha=1.0, promoted_file=promoted)
    assert champion() == "1"  # same kind of data, no real improvement
    assert not promoted.exists()

    generate(rows=5000, seed=3, broken_operator="Operator C").to_csv(data, index=False)
    train(str(data), alpha=1.0, promoted_file=promoted)
    assert champion() == "3"  # the world changed, the new model knows it
    assert promoted.read_text() == "3"
