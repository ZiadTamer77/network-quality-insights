# Network Quality Insights

Predicts whether a mobile network session will drop, and runs that prediction as
a small, monitored service.

Status: items 1-3 of the assessment (data, model, MLflow, API) and the predict form are done.

## Run it locally

Python 3.13. The commands below are for Git Bash on Windows. Use three terminals, and
activate the venv in each one.

```bash
py -3.13 -m venv .venv
source .venv/Scripts/activate
python -m pip install -r requirements-dev.txt
```

On Linux, the first two lines are `python3 -m venv .venv` and `source .venv/bin/activate`.

Terminal 1, the MLflow server:

```bash
export MLFLOW_SERVER_ENABLE_JOB_EXECUTION=false
mlflow server --port 5000 --workers 1 \
  --backend-store-uri sqlite:///mlflow.db \
  --artifacts-destination ./mlartifacts
```

Terminal 2, create the data and train:

```bash
export MLFLOW_TRACKING_URI=http://127.0.0.1:5000
python -m ml.generate_data
python -m ml.train
```

Terminal 3, the API:

```bash
export MLFLOW_TRACKING_URI=http://127.0.0.1:5000
uvicorn app.main:app --port 8000
```

- Form: http://127.0.0.1:8000
- API docs: http://127.0.0.1:8000/docs
- MLflow: http://127.0.0.1:5000

Tests and lint: `pytest` and `ruff check .`

## How the pieces connect

1. `ml/generate_data.py` writes 50,000 fake sessions to `data/sessions.csv`.
2. `ml/train.py` trains on 80% of them, tests on the other 20%, and sends the
   settings, scores and model file to MLflow.
3. MLflow stores the model as a numbered version. The script puts the label
   `champion` on the newest one.
4. `app/main.py` starts, asks MLflow which version is `champion`, and loads it.

## Design decisions

- **The API finds the model by label, not by number.** To change the model, move the
  `champion` label and restart the API. Rolling back is moving the label back.
- **Data preparation is saved inside the model.** The API sends raw values and they are
  prepared the same way as in training.
- **No model, no start.** If MLflow is unreachable the API exits, so Kubernetes will not
  send traffic to a pod that cannot answer. A pod that is already running keeps its model
  in memory and is not affected when MLflow goes down.
- **`/stats` describes the training data, and travels with the model version.** Counting
  requests in memory would give a different answer from each replica. Live request numbers
  belong in Prometheus.
- **The API image installs `mlflow-skinny`,** the client only. The full MLflow package is
  needed just for the server and training.
- **MLflow's background jobs are switched off.** We do not use them, and they start several
  extra processes that took about 2 GB of memory in testing.
- **`risk_score` is a score, not a true probability.** Only about 10% of sessions drop, so
  training gives drops extra weight. That raises the scores: 0.5 is the decision line, not
  "a 50% chance".
