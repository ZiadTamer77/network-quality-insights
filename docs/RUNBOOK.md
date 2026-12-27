# Runbook

How to deploy, and what to do when something is wrong. Commands run on the server: `ssh ziad@192.168.100.21`

## Where to look

| Question | Tool |
| --- | --- |
| Is it up, slow or failing? | Grafana: https://nqi-grafana.ziadco.com |
| Why was one request slow? | Jaeger: https://nqi-jaeger.ziadco.com |
| Is the cluster the same as Git? | Argo CD: https://nqi-argocd.ziadco.com |
| Which model is live? | MLflow: https://nqi-mlflow.ziadco.com, label `champion` |

First check, always:

```bash
kubectl get applications -n argocd      # all should be Synced and Healthy
kubectl get pods -n nqi                 # all should be Running, training jobs Completed
```

## Deploy

**A change in the app, the training or `deploy/`.** Merging is the deployment. Nobody runs `kubectl apply`.

```bash
git switch main && git pull
git switch -c my-change
# edit the files
git add -A
git commit -m "What changed"
git push -u origin my-change
```

1. Open a pull request on GitHub and wait for the green checks.
2. Merge it. What happens next depends on the folder:

| Changed | What happens by itself |
| --- | --- |
| `app/` or `Dockerfile` | New API image, new tag in Git, Argo CD replaces the API pods |
| `ml/` or `Dockerfile.training` | New training image, a training job runs once, then the API pods are replaced |
| `deploy/` | No image is built. Argo CD applies the files |

It takes about 6 minutes for a new image, and about 3 minutes for `deploy/`.

3. Check that it is live:

```bash
kubectl get applications -n argocd                    # Synced and Healthy
kubectl rollout status deployment/api -n nqi          # "successfully rolled out"
kubectl get deployment api -n nqi -o wide             # the image tag is the merged commit
```

Then make one prediction on https://nqi.ziadco.com and look at the errors in Grafana for a few minutes.
Something is wrong? See "Roll back" below.

**A change in `infra/`.** This is not automatic yet. After the merge, on the machine with Terraform and
Ansible (`server1`):

```bash
cd ~/network-quality-insights && git pull

# Terraform: VM, tunnel, addresses, logins
cd infra/terraform
source .env
terraform plan -out=nqi.tfplan        # read it: is anything destroyed?
terraform apply nqi.tfplan

# Ansible: firewall, Kubernetes, secrets
cd ../ansible
ansible-playbook site.yml --ask-vault-password
```

**A new server from zero:** see "Build the server" in the [README](../README.md).

## Alerts from Telegram

**ApiDown: no API pod answers.** Users cannot get predictions.

1. `kubectl get pods -n nqi`
2. `ImagePullBackOff`: the image cannot be downloaded. See the reason with
   `kubectl describe pod <pod> -n nqi`, and check the internet connection.
3. `CrashLoopBackOff`: read `kubectl logs <pod> -n nqi --previous`. The API does not start without
   MLflow or without a model, so check the `mlflow` pod first.
4. No API pods at all: open `nqi` in Argo CD and look for a sync error.
5. It started right after a release: roll back, see below.

**HighErrorRate: more than 5% of the requests fail.**

1. `kubectl logs -n nqi -l app=api --tail=100`
2. In Jaeger, open a request with an error.
3. It started right after a release or a new model: roll back, see below.

**SlowResponses: 5% of the requests take longer than 0.5 seconds.**

1. In Grafana, compare with "Requests per second". More traffic means the pods are busy.
2. In Jaeger, open a slow request. If `model-prediction` is short, the time was spent waiting.
3. More traffic: raise `replicas` in `deploy/nqi/api.yml` with a pull request. Do not use
   `kubectl scale`, because Argo CD undoes it.

## Page not reachable, but no alert

1. `kubectl get pods -n nqi`: check `nginx` and `cloudflared`.
2. `kubectl logs -n nqi -l app=cloudflared --tail=50`: is the tunnel connected?
3. The server does not answer SSH: check the VM `nqi` in Proxmox, then the internet connection.

If the whole server is off, no alert arrives, because the monitoring runs on it.

## Roll back

**A bad API release:** revert the commit `Deploy <number>` on a branch and merge it with a pull request.
Argo CD brings back the old image.

```bash
git switch main && git pull
git switch -c rollback
git log --oneline -5                    # find the commit "Deploy ..."
git revert <commit>
git push -u origin rollback
```

**A bad model:** in MLflow, open the model `network-quality`, move the label `champion` to the older
version, then restart the API:

```bash
kubectl rollout restart deployment/api -n nqi
```

## Retraining

It runs every Sunday at 03:00. To run it now:

```bash
kubectl create job retrain-now --from=cronjob/retrain -n nqi
kubectl logs -n nqi job/retrain-now -c train -f
kubectl delete job retrain-now -n nqi   # clean up afterwards
```

"Not clearly better than the champion" is a normal result. The old model stays.

## Change a password or token

On the machine with Ansible:

```bash
cd infra/ansible
ansible-vault edit secrets.yml
ansible-playbook site.yml --ask-vault-password
```

Then restart the pod that uses it, because running pods may keep the old value.

## Known limits

MLflow's data has no backup. If its disk is lost, delete the newest `train-...` job. Argo CD creates it
again, and it trains a new first model.
