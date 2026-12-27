"""Restart the API pods after a new model won, so they load it.

Runs inside the cluster. It writes the model version into the Deployment's pod
template. The template changes, so Kubernetes replaces the pods one by one.
"""

import sys
from pathlib import Path

import requests

ACCOUNT = Path("/var/run/secrets/kubernetes.io/serviceaccount")  # Kubernetes puts it there
URL = "https://kubernetes.default.svc/apis/apps/v1/namespaces/nqi/deployments/api"


def main(promoted_file: Path) -> None:
    if not promoted_file.exists():
        print("The champion did not change, no restart")
        return
    version = promoted_file.read_text()
    annotations = {"model-version": version}
    answer = requests.patch(
        URL,
        json={"spec": {"template": {"metadata": {"annotations": annotations}}}},
        headers={
            "Authorization": f"Bearer {(ACCOUNT / 'token').read_text()}",
            "Content-Type": "application/merge-patch+json",
        },
        verify=ACCOUNT / "ca.crt",
        timeout=10,
    )
    answer.raise_for_status()
    print(f"API pods restart with model v{version}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
