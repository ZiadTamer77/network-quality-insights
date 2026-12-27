# Network Quality Insights

Predicts whether a mobile network session will drop, and runs that prediction as a small,
monitored service.

**Live:** https://nqi.ziadco.com

![Architecture](docs/architecture.png)

New here? Start with the [15-minute walkthrough](docs/WALKTHROUGH.md). If something breaks, see the
[runbook](docs/RUNBOOK.md).

## What is in here

| Asked for | How it is done | Where |
| --- | --- | --- |
| Data and model | 50,000 fake sessions, logistic regression | `ml/` |
| MLflow registry | The label `champion` marks the version the API uses | `deploy/nqi/mlflow.yml` |
| API | FastAPI: `/predict`, `/stats`, `/health`, `/metrics` | `app/` |
| Container | Two-stage build, runs without root | `Dockerfile` |
| CI/CD | Test, secret scan, build, image scan, push, deploy | `.github/workflows/ci.yml` |
| Kubernetes | 2 API pods, health checks, limits, no secrets in Git | `deploy/nqi/` |
| Nginx and form | Only the page and `/predict` are public | `deploy/nqi/nginx.yml` |
| Monitoring | Prometheus and Grafana, 3 alerts to Telegram | `deploy/apps/monitoring.yml` |
| Tracing | OpenTelemetry, shown in Jaeger | `deploy/jaeger/` |

Extra: Terraform, Ansible, Argo CD, automatic retraining with its own limited account (RBAC), and a
load test.

## Three things can change, and each has its own path

| What starts it | Image | Git | Model | API pods |
| --- | --- | --- | --- | --- |
| **API code changes:** I merge a pull request | Build and scan only the API image | New image tag, written by the pipeline | The model stays | New pods with the new code |
| **Training code changes:** I merge a pull request | Build and scan only the training image | New job name, it contains the image tag | Train and compare with the champion | Restart, they load the champion |
| **New data:** every Sunday at 03:00 | Same image | No commit | Train and compare with the champion | Restart only if the new model won |

Tested: an API change was live 6 minutes after the merge. In every path, new pods must be ready before old
ones stop. The pipeline has no login to the cluster. It only writes to Git, and Argo CD updates the cluster
from there. Changes made by hand in the cluster are undone.

**A new model goes live only if it is better.** Both models answer the same test, and the new one needs a ROC
AUC (0.5 is guessing, 1 is perfect) at least 0.005 higher. When one operator suddenly dropped far more
sessions, the old model scored 0.732 and the new one 0.854, so the new one took over. With normal data the
scores were 0.804 and 0.803, so nothing changed.

## Security

- No port is open to the internet. The tunnel client connects out to Cloudflare.
- Grafana, Argo CD, MLflow, Jaeger and the full API need a login at Cloudflare.
- The server's firewall allows only SSH, and only from the home network.
- `http` is redirected to `https`. Too many requests from one visitor get a 429.
- Passwords are in an encrypted Ansible Vault file outside Git, and encrypted in the cluster.
- All containers of the app run without root.

## Tested under failure

4,800 predictions in 4 minutes, while two API pods were deleted: **0 failed**. Half of the answers came
within 127 ms, and 95% within 180 ms. Try it with:

```bash
python scripts/load_test.py https://nqi.ziadco.com --seconds 60 --rate 10
```

In a second test I switched the API off by hand at 19:43. The alert reached my phone at 19:45, Argo CD brought
both pods back at 19:47, and the "solved" message came at 19:50.

## Screenshots

**MLflow registry: six versions, and version 6 is the champion**
![MLflow registry](docs/screenshots/mlflow-registry.png)

**MLflow: every training run, its scores and its model version**
![MLflow runs](docs/screenshots/mlflow-runs.png)

**MLflow: the run that produced version 6. It scored 0.854, the old champion 0.732 on the same data**
![MLflow run](docs/screenshots/mlflow-run-v6.png)

**Grafana under load**
![Grafana](docs/screenshots/grafana-under-load.png)

**An alert in Telegram, and the message when it was solved**
![Telegram alert](docs/screenshots/telegram-alert.png)

**Jaeger: one prediction. The request took 6.3 ms, and 4.6 ms of it was the model**
![Jaeger](docs/screenshots/jaeger-trace.png)

**The pipeline**
![Pipeline](docs/screenshots/pipeline.png)

**Argo CD: everything it runs for the app**
![Argo CD](docs/screenshots/argocd-tree.png)

## Run it locally

Python 3.13, in Git Bash on Windows. Use three terminals, and activate the venv in each one.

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

Tests and style check: `pytest` and `ruff check .`

## Build the server

Needed: a Proxmox host, a Cloudflare domain, and a Linux machine with Terraform and Ansible. The
domain, the user name and the server address are written for this setup, so change them first.

**1. Terraform** creates the VM, the tunnel, the addresses and the login rules.

```bash
cd infra/terraform
cp terraform.tfvars.example terraform.tfvars     # fill in your values
export PROXMOX_VE_API_TOKEN=... CLOUDFLARE_API_TOKEN=...
terraform init
terraform plan -out=nqi.tfplan
terraform apply nqi.tfplan
```

**2. Ansible** installs the firewall, Kubernetes, Argo CD and the secrets.

```bash
ssh ziad@192.168.100.21 'cloud-init status --wait'   # accept the new server, wait for its first boot
cd ../ansible
cp secrets.example.yml secrets.yml                   # fill in your values
ansible-vault encrypt secrets.yml
ansible-galaxy collection install -r requirements.yml
ansible-playbook site.yml --ask-vault-password
```

**3. Argo CD** installs the rest from this repository: MLflow, the first training, the API, Nginx, the
tunnel client and the monitoring.

## Design decisions

**Code and model change on their own schedule**

| The question | What I chose | Why |
| --- | --- | --- |
| Put the model inside the API image? | No. The API loads it from MLflow when it starts | A better model needs no new API release |
| How does a new training script reach the cluster? | The image tag is part of the job's name | New tag, new job: Argo CD starts the training by itself |
| One image or two? | Two, and only the one that changed is built | The public API carries no training code |
| Serve the model with KServe? | Not here. FastAPI loads it directly | One 2.5 KB model does not need another platform |

**Every part has one owner**

| The question | What I chose | Why |
| --- | --- | --- |
| Who creates what? | Terraform the server, Ansible the cluster, Argo CD everything inside | Two owners overwrite each other. I saw it happen |
| Who installs Argo CD? | Ansible, once, and only if it is missing | Then it manages itself from Git. Ansible can never bring back an old version |
| How do I open the tools from any laptop? | Cloudflare Access: a login with an email code | No VPN, no open port, nothing to install |
| How do I show `/docs` and `/stats`? | A second address, behind the same login | With a login per path, one forgotten path is public |
| Two MLflow pods, like the API? | One. It keeps its data in a file on one disk | A second pod adds risk. The running API works without MLflow |

## What I would improve

**First, the gaps that would hurt most**

| Gap today | What I would do | What it gives |
| --- | --- | --- |
| Models and runs are on one disk, without a backup | A backup every night, then PostgreSQL and S3 | A lost disk does not lose the models |
| Everything runs on one server | Three servers instead of one | The app survives losing a machine, not only a pod |
| If the server is off, no alert can be sent | An outside service that expects a signal | Silence itself becomes the alert |
| The final version was never rebuilt from zero | Destroy it, rebuild it, take the time | A known recovery time, not a guess |
| The training data is made up | Save what really happened to each session | The model learns from the real network |

**Infrastructure in its own repository, with its own pipeline**

1. **Pull request:** Terraform prints its plan: what it would create, change or destroy.
2. **I approve:** the pipeline stops and waits until I have read the plan.
3. **Runner joins:** GitHub's runner enters my home network through Tailscale (a private network), only for
   this run.
4. **Apply:** Terraform changes the server, then Ansible sets it up.

Today I run both by hand from my own server. Three things must be solved first:

- **State:** Terraform's record of what exists is one local file. It moves to shared, encrypted storage with
  a lock.
- **Secrets:** the tokens and the Ansible Vault password must come from GitHub Secrets or a secret store.
- **Strangers:** the repository is public. A pull request from outside must never receive a secret.

**Then, the way it is delivered and run**

| Today | Next step | What it gives |
| --- | --- | --- |
| A mistake in a Kubernetes file shows up after the merge | kubeconform checks the files in the pull request | It is found before Argo CD sees it |
| Always 2 API pods | Kubernetes adds pods when the CPU is busy (HPA) | Busy hours do not slow the users down |
| A new version goes to every user at once | A small share of users first, then all | A bad version hurts few people |
| Secrets are in a file that I encrypt by hand | OpenBao, with External Secrets | One safe place, and a log of who read what |
| API and training share one repository | One repository for each | Two teams can release on their own |
| The first user gets a slow answer | A test prediction when a pod starts | 6 ms from the first request, not 40 ms |
| My username is written into the code | A variable in Terraform and Ansible | Anyone can use it without editing code |
