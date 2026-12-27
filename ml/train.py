"""Train the drop predictor, log the run to MLflow and register the model.

MLflow server address comes from the MLFLOW_TRACKING_URI environment variable.
"""

import argparse
from pathlib import Path

import mlflow
import pandas as pd
from mlflow import MlflowClient
from mlflow.exceptions import MlflowException
from mlflow.models import infer_signature
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

MODEL_NAME = "network-quality"
MIN_GAIN = 0.005  # a new model must be clearly better, not just lucky
ALIAS = "champion"  # the API always loads the version that carries this label
TEXT_COLUMNS = ["region", "operator"]
NUMBER_COLUMNS = ["latency_ms", "throughput"]
FEATURES = TEXT_COLUMNS + NUMBER_COLUMNS


def build_model(alpha: float) -> Pipeline:
    # Preparation and model live in ONE object. The API can then send raw
    # values and they are prepared exactly as they were during training.
    prepare = ColumnTransformer(
        [
            ("text", OneHotEncoder(handle_unknown="ignore"), TEXT_COLUMNS),
            ("numbers", StandardScaler(), NUMBER_COLUMNS),
        ]
    )
    # Drops are the minority. "balanced" stops the model from scoring well by
    # always answering "not dropped".
    # alpha: higher keeps the model simpler, lower follows the training data closer.
    classifier = LogisticRegression(alpha=alpha, class_weight="balanced", max_iter=500)
    return Pipeline([("prepare", prepare), ("classifier", classifier)])


def summarise(df: pd.DataFrame) -> dict:
    """Numbers for the /stats endpoint."""

    def per(column: str) -> dict:
        table = df.groupby(column).agg(
            sessions=("dropped", "size"),
            drop_rate=("dropped", "mean"),
            avg_latency_ms=("latency_ms", "mean"),
            avg_throughput=("throughput", "mean"),
        )
        return table.round(3).to_dict(orient="index")

    return {
        "sessions": len(df),
        "drop_rate": round(float(df["dropped"].mean()), 3),
        "by_region": per("region"),
        "by_operator": per("operator"),
    }


def champion_score(x_test: pd.DataFrame, y_test: pd.Series) -> float | None:
    """How good is today's champion on the new data? None if there is no champion yet."""
    try:
        version = MlflowClient().get_model_version_by_alias(MODEL_NAME, ALIAS).version
    except MlflowException as error:
        if error.error_code in ("RESOURCE_DOES_NOT_EXIST", "INVALID_PARAMETER_VALUE"):
            return None
        raise  # MLflow has a problem: stop, do not promote by accident
    champion = mlflow.sklearn.load_model(f"models:/{MODEL_NAME}/{version}")
    return roc_auc_score(y_test, champion.predict_proba(x_test)[:, 1])


def main(data_path: str, alpha: float, promoted_file: Path | None = None) -> None:
    df = pd.read_csv(data_path)
    # Keep 20% aside: the model is judged on rows it has never seen.
    x_train, x_test, y_train, y_test = train_test_split(
        df[FEATURES],
        df["dropped"],
        test_size=0.2,
        random_state=42,
        stratify=df["dropped"],
    )

    mlflow.set_experiment(MODEL_NAME)
    with mlflow.start_run():
        model = build_model(alpha).fit(x_train, y_train)
        predicted = model.predict(x_test)
        probability = model.predict_proba(x_test)[:, 1]
        metrics = {
            "accuracy": accuracy_score(y_test, predicted),
            "recall": recall_score(y_test, predicted),
            "roc_auc": roc_auc_score(y_test, probability),
        }

        old_score = champion_score(x_test, y_test)
        if old_score is not None:
            metrics["champion_roc_auc"] = old_score

        mlflow.log_params({"model": "logistic_regression", "alpha": alpha, "rows": len(df)})
        mlflow.log_metrics(metrics)
        info = mlflow.sklearn.log_model(
            model,
            name="model",
            registered_model_name=MODEL_NAME,
            signature=infer_signature(x_test, probability),
            # /stats travels with the model version, see app/main.py
            metadata={"stats": summarise(df)},
            serialization_format="cloudpickle",
        )

    version = info.registered_model_version
    print(f"Registered {MODEL_NAME} v{version}:", metrics)
    if old_score is not None and metrics["roc_auc"] < old_score + MIN_GAIN:
        print(f"Not clearly better than the {ALIAS}, so nothing changes")
        return
    MlflowClient().set_registered_model_alias(MODEL_NAME, ALIAS, version)
    print(f"v{version} is the new {ALIAS}")
    if promoted_file:
        promoted_file.write_text(str(version))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="data/sessions.csv")
    parser.add_argument("--alpha", type=float, default=1.0)
    parser.add_argument("--promoted-file", type=Path, help="written only if the model wins")
    args = parser.parse_args()
    main(args.data, args.alpha, args.promoted_file)
