# A 15-minute walkthrough, with questions and answers

This page follows the project from one prediction to a full release. Everything on the public page can
be tried now. The team tools (Grafana, Argo CD, MLflow, Jaeger) need a login, so this page shows them
as screenshots.

| Minutes | Part |
| --- | --- |
| 0 to 2 | [1. Make a prediction](#1-make-a-prediction) |
| 2 to 4 | [2. Follow the request](#2-follow-the-request) |
| 4 to 7 | [3. Release a code change](#3-release-a-code-change) |
| 7 to 9 | [4. Replace the model](#4-replace-the-model) |
| 9 to 11 | [5. Watch it, and break it](#5-watch-it-and-break-it) |
| 11 to 13 | [6. What is closed](#6-what-is-closed) |
| 13 to 15 | [7. What I would improve](#7-what-i-would-improve) |
| After | [Questions and answers](#questions-and-answers) |

## 1. Make a prediction

Open https://nqi.ziadco.com and try these two sessions:

| Region | Operator | Latency | Throughput | Expected |
| --- | --- | --- | --- | --- |
| Cairo | Operator A | 40 ms | 60 Mbps | Low risk, about 0.04 |
| Upper Egypt | Operator A | 150 ms | 5 Mbps | High risk, about 0.86 |

The scores can move a little after a retraining. The answer also shows the model version, so it is
always clear which model answered.

## 2. Follow the request

![Architecture](architecture.png)

1. The browser reaches Cloudflare, which handles HTTPS.
2. A tunnel brings the request to the cluster. The tunnel is opened from inside, so the router has no
   open port.
3. Nginx passes only the page and `/predict`. Everything else gets a 404.
4. One of two API pods answers. The model is already in its memory.

Jaeger shows the same request from the inside. It took 6.3 ms, and 4.6 ms of it was the model:

![One prediction in Jaeger](screenshots/jaeger-trace.png)

**Look at:** [`deploy/nqi/nginx.yml`](../deploy/nqi/nginx.yml), [`app/main.py`](../app/main.py)

## 3. Release a code change

1. A pull request runs the tests, the code style check, a search for secrets and the image scan.
2. After the merge, only the image that changed is built, scanned and pushed.
3. The pipeline writes the new image tag into Git. It has no login to the cluster.
4. Argo CD sees the change in Git and updates the cluster. New pods must be ready before old ones stop.

Measured once with a new page title: merged at 16:58, live at 17:04.

![The pipeline](screenshots/pipeline.png)

![Argo CD](screenshots/argocd-tree.png)

**Look at:** [`.github/workflows/ci.yml`](../.github/workflows/ci.yml), [`deploy/apps/`](../deploy/apps)

## 4. Replace the model

Code and model change separately. The model is not inside the image. The API asks MLflow for the version
with the label `champion` when it starts. So there are three ways a change reaches the users:

| What starts it | Image | Git | Model | API pods |
| --- | --- | --- | --- | --- |
| **API code changes** | API image built and scanned | New image tag | Stays the same | New pods with the new code |
| **Training code changes** | Training image built and scanned | New job name, which contains the tag | Train and compare | Restart, load the champion |
| **New data, every Sunday** | Same image | No commit | Train and compare | Restart only if the new model won |

The first two start with a merge. The third needs nobody.

Every Sunday a job trains on new data and compares the new model with the champion on the same test data.
The label moves only if the new model is better by at least 0.005 (ROC AUC, where 0.5 is guessing and 1 is
perfect). Then the job restarts the API.

| Test | Old model | New model | Result |
| --- | --- | --- | --- |
| Normal data | 0.804 | 0.803 | Nothing changed |
| One operator suddenly drops many sessions | 0.732 | 0.854 | The new model took over |

The registry after that test. Version 6 has the label:

![The model registry in MLflow](screenshots/mlflow-registry.png)

Every training run with its scores:

![Runs in MLflow](screenshots/mlflow-runs.png)

**Look at:** [`ml/train.py`](../ml/train.py), [`deploy/nqi/retrain.yml`](../deploy/nqi/retrain.yml)

## 5. Watch it, and break it

The dashboard shows request rate, errors and response time. Three alerts go to my phone: the API is down,
more than 5% of requests fail, or answers are slow.

I sent 4,800 predictions in 4 minutes and deleted two API pods in the middle. **No request failed.**

![Grafana under load](screenshots/grafana-under-load.png)

In another test I switched the API off by hand at 19:43. The alert reached my phone at 19:45, Argo CD brought
both pods back at 19:47, and the "solved" message came at 19:50. For this test I paused Argo CD first,
because it would have repaired the API before the alert.

![The alert in Telegram](screenshots/telegram-alert.png)

**Look at:** [`deploy/nqi/alerts.yml`](../deploy/nqi/alerts.yml), [`scripts/load_test.py`](../scripts/load_test.py),
and the [runbook](RUNBOOK.md) for what to do when an alert fires

## 6. What is closed

- The team tools need a login at Cloudflare. The server's firewall allows only SSH from the home network.
- No secret is in Git. The pipeline searches the whole history on every run.
- The app's containers run without root. The retraining job may change only the API.
- One visitor cannot flood the API. With 100 requests per second, more than half were refused with a 429.

**Try it:** https://nqi.ziadco.com/docs gives a 404 on purpose.

## 7. What I would improve

1. **Back up MLflow**, then move it to PostgreSQL and S3. A lost disk loses the models today.
2. **More than one server.** The app survives losing a pod, not losing the machine.
3. **A warning from outside.** If the server is off, no alert can be sent.
4. **Infrastructure in its own repository**, with a pipeline that shows the plan and waits for approval.

The full list is in the [README](../README.md#what-i-would-improve).

## Questions and answers

### Architecture

**Why both Terraform and Ansible?**
Terraform creates things from outside: the server, the tunnel, the addresses. Ansible sets up the inside of
the server. Each thing has one owner, so two tools never overwrite each other.

**Why does the pipeline not deploy directly?**
It would need a login to the cluster and a way into the home network. Now it only writes to Git, and Argo CD
pulls from inside.

**Why do the team tools not go through Nginx?**
Nginx is for users. If it breaks, the tools are still reachable, which is when they are needed most.

### Model

**Why is the model not inside the image?**
A better model should not need a new API release, and a code change should not need a new model.

**What happens if MLflow is down?**
Running API pods keep answering, because the model is in their memory. A new pod cannot start until MLflow is
back.

**How do you go back to an older model?**
Move the label `champion` back in MLflow and restart the API. The runbook has the steps.

**Why not KServe?**
KServe is a platform for serving models. For one very small model, FastAPI is simpler. With many models or
GPUs, I would use it.

### Kubernetes and delivery

**Why does MLflow have only one pod?**
It keeps its records in one file (SQLite) on one disk. A second pod would add risk, not safety. More pods need
PostgreSQL and S3 first.

**How do you roll back a release?**
Revert the commit in Git. Every image tag is a Git commit, and Argo CD brings the old version back.

**What if the image scan finds a problem?**
The build stops. It happened at the first scan: five problems were inside `pip`, which the running image does
not need, so I removed it. One was a false alarm, with one written exception for that file.

### Monitoring and security

**Why both Prometheus and Jaeger?**
Prometheus shows that requests are slow. Jaeger shows why one request was slow.

**Does the dashboard show what the user feels?**
No. It shows the time inside the API, about 20 ms under load. Measured from outside, half of the answers came
within 127 ms.

**Where are the secrets?**
In a file encrypted with Ansible Vault, outside Git. Ansible puts them into the cluster, where they are
encrypted in its database.

**Was a full rebuild from zero tested?**
Not for the final version. Each layer was built from zero with its tool.
