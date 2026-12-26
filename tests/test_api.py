"""API tests. They train a tiny model into a temporary MLflow, so CI needs no server."""

import mlflow
import pytest
from fastapi.testclient import TestClient

from app.main import app
from ml.generate_data import generate
from ml.train import main as train

GOOD = {"region": "Cairo", "operator": "Operator A", "latency_ms": 20, "throughput": 80}
BAD = {"region": "Upper Egypt", "operator": "Operator A", "latency_ms": 250, "throughput": 2}


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    folder = tmp_path_factory.mktemp("mlflow")
    mlflow.set_tracking_uri(f"sqlite:///{folder}/mlflow.db")
    mlflow.create_experiment("network-quality", artifact_location=(folder / "artifacts").as_uri())
    generate(rows=2000, seed=1).to_csv(folder / "sessions.csv", index=False)
    train(str(folder / "sessions.csv"), alpha=1.0)
    with TestClient(app) as test_client:  # "with" makes the startup code run
        yield test_client


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "model_version": "1"}


def test_bad_connection_scores_higher_than_good(client):
    good = client.post("/predict", json=GOOD).json()
    bad = client.post("/predict", json=BAD).json()
    assert good["dropped"] is False
    assert bad["dropped"] is True
    assert bad["risk_score"] > good["risk_score"]


def test_wrong_input_is_rejected(client):
    assert client.post("/predict", json={**GOOD, "latency_ms": "slow"}).status_code == 422


def test_stats(client):
    body = client.get("/stats").json()
    assert body["sessions"] == 2000
    assert "Cairo" in body["by_region"]


def test_page_loads(client):
    assert "Will this session drop?" in client.get("/").text


def test_metrics_count_predictions(client):
    client.post("/predict", json=GOOD)
    assert 'handler="/predict"' in client.get("/metrics").text
