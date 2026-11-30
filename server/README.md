# Server: blue-green control panel

A FastAPI server that sits between the dashboard and the cluster:

- it sends real HTTP traffic to the live Service (`127.0.0.1:30080`);
- it watches pods, Services and Deployments in the `bluegreen` namespace;
- it runs one Ansible playbook at a time when a scenario button is pressed, and streams its output.

The server never decides anything about a deployment. Ansible does that.

## Layout

| File | What it does |
|---|---|
| `app/config.py` | Settings (cluster context, namespace, URLs, paths) |
| `app/models.py` | Data shapes sent to the browser |
| `app/cluster.py` | Turns Kubernetes objects into simple views; `ClusterWatcher` keeps them live |
| `app/scenarios.py` | The scenario buttons: what each runs and whether it can run now |
| `app/runner.py` | Runs a playbook and streams its `STEP:` / `REASON:` lines |

## Commands

```bash
uv sync             # install dependencies
uv run pytest -q    # run the tests
```

Running the server itself comes in the next part (`app/api.py`).
