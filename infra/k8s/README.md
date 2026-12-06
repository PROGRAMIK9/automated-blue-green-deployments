# Plain Kubernetes manifests

The same objects the Ansible playbooks create, written out as static YAML, so the
blue-green setup can be read, and run, with nothing but `kubectl`.

| File | What it is |
|---|---|
| `namespace.yaml` | The `bluegreen` namespace |
| `blue-deployment.yaml` | `app-blue`: 3 pods of `bluegreen-app:v1` |
| `green-deployment.yaml` | `app-green`: 3 pods of `bluegreen-app:v2` |
| `services.yaml` | `app-live` (:30080, the switch) and `app-preview` (:30081, the idle slot) |
| `kustomization.yaml` | Applies all of the above with `kubectl apply -k` |

They are rendered from `infra/ansible/templates/*.j2`. The deployments and services
match those templates exactly. The one difference: here Green runs v2 with 3 replicas,
so you can see both versions running side by side. In the Ansible baseline, Green is at 0.

## Blue-green by hand

Needs the kind cluster and the images. `playbooks/setup.yml` creates both.

```bash
kubectl config use-context kind-bluegreen
kubectl apply -k infra/k8s
kubectl -n bluegreen rollout status deploy/app-blue
kubectl -n bluegreen rollout status deploy/app-green

curl -s 127.0.0.1:30080/   # live:    {"version":"v1","slot":"blue",...}
curl -s 127.0.0.1:30081/   # preview: {"version":"v2","slot":"green",...}

# The switch: change one label in app-live's selector.
kubectl -n bluegreen patch svc app-live -p '{"spec":{"selector":{"slot":"green"}}}'
curl -s 127.0.0.1:30080/   # now {"version":"v2","slot":"green",...}

# Roll back: the same patch, the other way.
kubectl -n bluegreen patch svc app-live -p '{"spec":{"selector":{"slot":"blue"}}}'
```

The patch above changes only the selector. Ansible's `switch_traffic` role also updates
the release annotations, which the rollback and the dashboard read. For a switch that
records the release, use the playbook:

```bash
cd infra/ansible
uv run ansible-playbook playbooks/switch.yml                     # flip to the idle slot
uv run ansible-playbook playbooks/switch.yml -e switch_to=blue   # or name it
```
