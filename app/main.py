"""Prediction API. Loads the model from the MLflow registry when it starts."""

import os
from contextlib import asynccontextmanager
from pathlib import Path

import mlflow
import pandas as pd
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from mlflow import MlflowClient
from opentelemetry import trace
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field

MODEL_NAME = os.getenv("MODEL_NAME", "network-quality")
MODEL_ALIAS = os.getenv("MODEL_ALIAS", "champion")
tracer = trace.get_tracer("nqi")
PAGE = Path(__file__).parent / "static" / "index.html"


class Session(BaseModel):
    """What /predict accepts. FastAPI rejects anything else with a 422."""

    region: str
    operator: str
    latency_ms: float = Field(ge=0)
    throughput: float = Field(ge=0)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Runs once, before the first request. If MLflow is unreachable the app
    # fails to start, so Kubernetes never sends traffic to a pod with no model.
    # First ask which version is "champion" now, then load exactly that version.
    version = MlflowClient().get_model_version_by_alias(MODEL_NAME, MODEL_ALIAS).version
    uri = f"models:/{MODEL_NAME}/{version}"
    app.state.version = str(version)
    app.state.model = mlflow.sklearn.load_model(uri)
    app.state.stats = mlflow.models.get_model_info(uri).metadata["stats"]
    yield


app = FastAPI(title="Network Quality Insights", lifespan=lifespan)
Instrumentator(excluded_handlers=["/health", "/metrics"]).instrument(app).expose(
    app, include_in_schema=False
)


@app.get("/", include_in_schema=False)
def page():
    return FileResponse(PAGE)


@app.get("/health")
def health(request: Request):
    return {"status": "ok", "model_version": request.app.state.version}


@app.get("/stats")
def stats(request: Request):
    return request.app.state.stats


@app.post("/predict")
def predict(session: Session, request: Request):
    row = pd.DataFrame([session.model_dump()])
    with tracer.start_as_current_span("model-prediction") as span:
        probability = float(request.app.state.model.predict_proba(row)[0, 1])
        span.set_attribute("model.version", request.app.state.version)
    return {
        "dropped": probability >= 0.5,
        "risk_score": round(probability, 3),
        "model_version": request.app.state.version,
    }
