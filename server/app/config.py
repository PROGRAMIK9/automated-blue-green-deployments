"""Server settings. Values match infra/ansible/group_vars/all.yml."""

from pathlib import Path

KUBE_CONTEXT = "kind-bluegreen"
NAMESPACE = "bluegreen"
LIVE_URL = "http://127.0.0.1:30080/"
ANSIBLE_DIR: Path = Path(__file__).resolve().parents[2] / "infra" / "ansible"
LOAD_RATE = 20
VERSIONS = ["v1", "v2", "v3"]
ANN = "bluegreen.rvce"
