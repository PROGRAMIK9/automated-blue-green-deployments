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
| `app/loadgen.py` | Sends real requests to `:30080` (a new connection each time, so switches show) |
| `app/hub.py` | Sends events to every connected browser; batches requests every 0.1 s, stats every 1 s |
| `app/api.py` | The HTTP and WebSocket API |

## Commands

```bash
uv sync             # install dependencies
uv run pytest -q    # run the tests
```

## Run

The cluster must exist first (see `infra/ansible`, `playbooks/setup.yml`). Then:

```bash
uv run uvicorn app.api:app --host 127.0.0.1 --port 8000
```

| Endpoint | What it does |
|---|---|
| `GET /api/state` | Cluster, scenario buttons, current run, traffic settings |
| `GET /api/scenarios` | The scenario buttons for the current state |
| `POST /api/scenarios/{id}/run` | Start a scenario. `202` started, `400` not available now, `404` unknown, `409` another run in progress |
| `POST /api/load` | `{"enabled": true, "rate": 20}`: turn traffic on or off and set requests per second (1–100) |
| `WS /ws` | A `snapshot` first, then live events: `cluster`, `scenarios`, `requests`, `stats`, `run_started`, `run_step`, `run_log`, `run_finished` |

Try it without the dashboard:

```bash
curl -s 127.0.0.1:8000/api/state | python -m json.tool | head -30
curl -s -X POST 127.0.0.1:8000/api/scenarios/release/run
```
