<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://shieldcn.dev/header/graph.svg?title=Blue-Green+Live&subtitle=Automated+blue-green+deployment+on+Kubernetes%2C+driven+by+Ansible&logo=kubernetes&align=left&mode=dark" />
    <img alt="Blue-Green Live: automated blue-green deployment on Kubernetes, driven by Ansible" src="https://shieldcn.dev/header/graph.svg?title=Blue-Green+Live&subtitle=Automated+blue-green+deployment+on+Kubernetes%2C+driven+by+Ansible&logo=kubernetes&align=left&mode=light" />
  </picture>
</p>

<p align="center">
  <a href="https://kind.sigs.k8s.io/"><img alt="Kubernetes (kind)" src="https://shieldcn.dev/badge/Kubernetes-kind-gray.svg?logo=kubernetes&variant=secondary&mode=dark" /></a>
  <a href="https://docs.ansible.com/"><img alt="Ansible automation" src="https://shieldcn.dev/badge/Ansible-automation-gray.svg?logo=ansible&variant=secondary&mode=dark" /></a>
  <a href="https://www.docker.com/"><img alt="Docker: 3 images" src="https://shieldcn.dev/badge/Docker-3_images-gray.svg?logo=docker&variant=secondary&mode=dark" /></a>
  <a href="https://fastapi.tiangolo.com/"><img alt="FastAPI control panel" src="https://shieldcn.dev/badge/FastAPI-control_panel-gray.svg?logo=fastapi&variant=secondary&mode=dark" /></a>
  <a href="https://threejs.org/"><img alt="Three.js live 3D view" src="https://shieldcn.dev/badge/Three.js-live_3D_view-gray.svg?logo=threedotjs&variant=secondary&mode=dark" /></a>
  <a href="#tests"><img alt="Tests: 101 passing" src="https://shieldcn.dev/badge/tests-101_passing-22c55e.svg?logo=pytest&variant=secondary&statusDot=true&mode=dark" /></a>
</p>

<p align="center">
  <b>Two identical environments. One switch. Automation that only flips it when it is safe.</b>
</p>

---

## What it does

Releasing a new version normally means downtime, and if the release is broken, going back is slow. **Blue-green deployment** fixes both problems. You keep two identical environments, **Blue** and **Green**. Users only ever reach one of them. The new version goes into the other one, gets tested there, and then all traffic switches across in one step. The old version keeps running, so rolling back is just as instant.

This project builds that system end to end, on one machine:

- **Docker** packages a small web app as three versions (`v1`, `v2`, `v3`). Each version can be told to fail on purpose.
- **Kubernetes** (a 3-node [kind](https://kind.sigs.k8s.io/) cluster) runs the two slots, `app-blue` and `app-green`, with 3 pods each.
- **Ansible** makes every decision. It deploys to the idle slot, waits for readiness, runs a smoke test, flips the switch, watches real traffic, and **rolls back automatically** if errors appear.
- A **FastAPI control panel** sends 20 real requests per second, watches the cluster live, and runs the playbooks.
- A **React + Three.js dashboard** shows every real request travelling to the pod that answered it, and the switch happening.

The switch itself is one line: the selector of the Service `app-live`.

```yaml
spec:
  selector:
    app: bluegreen
    slot: blue    # ← change to "green" and every new connection goes to Green
```

## The eight scenarios

| # | Scenario | What happens |
|---|---|---|
| 1 | Release a good version | Traffic moves to the new slot. The old one stays warm. **0 failed requests** during the switch (1,010 measured). |
| 2a | New version crashes on start | Ansible spots `CrashLoopBackOff` and stops in about 10 s. Traffic never moves. |
| 2b | Image doesn't exist (`v404`) | Ansible spots `ErrImageNeverPull` and stops in about 4 s. Traffic never moves. |
| 3 | Healthy-looking, but wrong answers | Readiness passes, but the smoke test fails (0/10). Traffic never moves. |
| 4 | Fails only under real traffic | Switch, then 62.5% errors, then an **automatic rollback** to the previous slot. |
| 5 | Manual rollback | One step back to the previous version, which is still running. |
| 6 | A live pod is killed | Kubernetes replaces it in about 2 s, with no failed requests. |
| 7 | Reverse direction | Everything works the same whether Blue or Green is live. |
| 8 | Nothing healthy to go back to | Rollback **refuses** to send users to an empty slot, and the dashboard shows an outage. |

## How it works

```mermaid
flowchart LR
    B["Browser<br/>dashboard :5173"] <-->|WebSocket + HTTP| S["Control-panel server<br/>FastAPI :8000"]
    S -->|runs playbooks| A["Ansible"]
    S -->|watches pods| K["Kubernetes API"]
    A -->|deploys, switches| K
    S -->|20 real requests/s| L["app-live<br/>:30080"]
    A -.->|smoke test| P["app-preview<br/>:30081"]
    L ==>|selector slot: blue| BL["Blue slot<br/>app-blue · 3 pods"]
    P -->|idle slot| GR["Green slot<br/>app-green · 3 pods"]
```

A release (`infra/ansible/playbooks/release.yml`), shown when Blue is live:

```mermaid
flowchart TD
    R["Read live state<br/>target = idle slot"] --> D["Deploy new version to idle slot"]
    D --> Q1{"All 3 pods ready?"}
    Q1 -- no --> X["Stop: scale idle slot to 0<br/>traffic never moved"]
    Q1 -- yes --> Q2{"Smoke test 10/10?"}
    Q2 -- no --> X
    Q2 -- yes --> SW["Switch app-live to the new slot"]
    SW --> W["Watch 40 real requests"]
    W --> Q3{"More than 10% failed?"}
    Q3 -- no --> OK["Done: old slot kept warm"]
    Q3 -- yes --> RB["Roll back automatically<br/>(only if the old slot has ready pods)"]
```

## Quick start

You need **Docker** (usable without `sudo`), **kind**, **kubectl**, **uv** and **bun**. uv provides Python, Ansible and the Kubernetes library for each part, so there's nothing else to install.

```bash
# 1. Cluster + images + Blue v1 live (about 1 minute)
cd infra/ansible
uv sync
uv run ansible-galaxy collection install -r requirements.yml -p collections
uv run ansible-playbook playbooks/setup.yml

# 2. Control-panel server (new terminal)
cd server && uv sync
uv run uvicorn app.api:app --host 127.0.0.1 --port 8000

# 3. Dashboard (new terminal)
cd client && bun install && bun run dev
```

Open **http://localhost:5173**. You should see Blue v1 carrying traffic at 20 requests per second, with 100% succeeding.

<details>
<summary><b>A good order for a live demo</b></summary>

1. **Reset to Blue v1**: the starting point.
2. **Release v2 → Green**: watch the smoke test in the log, then the beam swinging across.
3. **Kill a pod in Green**: self-healing, with no failed requests.
4. **Roll back → Blue v1**: the instant way back.
5. **Release… (crashes on start)**, **(bad image)**, **(fails smoke test)**: each one is stopped before users see it.
6. **Release… (fails after switch)**: the automatic rollback.
7. **Reset**, then **Release…, free Blue (fails after switch)**: the outage, and why the old version is kept warm.

</details>

<details>
<summary><b>Run every scenario from a terminal (no dashboard)</b></summary>

From `infra/ansible/`:

```bash
uv run ansible-playbook playbooks/reset.yml
uv run ansible-playbook playbooks/release.yml -e version=v2                                        # 1
uv run ansible-playbook playbooks/release.yml -e '{"version":"v3","fault_crash_on_start":true}'   # 2a
uv run ansible-playbook playbooks/release.yml -e version=v404                                      # 2b
uv run ansible-playbook playbooks/release.yml -e '{"version":"v3","fault_smoke_fail":true}'       # 3
uv run ansible-playbook playbooks/release.yml -e '{"version":"v3","fault_fail_after_requests":5}' # 4
uv run ansible-playbook playbooks/rollback.yml                                                     # 5
uv run ansible-playbook playbooks/chaos_kill_pod.yml                                               # 6
uv run ansible-playbook playbooks/release.yml \
  -e '{"version":"v2","fault_fail_after_requests":5,"keep_previous":false}'                        # 8
uv run ansible-playbook playbooks/status.yml
```

</details>

## Project structure

| Folder | What it is |
|---|---|
| [`infra/app/`](infra/app) | The sample app: version, slot and pod in every answer, plus three fault switches. It becomes Docker images `v1`, `v2` and `v3`. |
| [`infra/kind/`](infra/kind) | The kind cluster: 1 control plane, 2 workers, and ports 30080 and 30081 forwarded to your machine |
| [`infra/ansible/`](infra/ansible) | All the automation: 7 playbooks, 10 roles, templates, and a tested Python filter plugin for the decisions |
| [`infra/scripts/e2e.sh`](infra/scripts/e2e.sh) | End-to-end test of every scenario on the real cluster |
| [`server/`](server) | Control panel: real traffic, a live cluster watcher, the Ansible runner, and the REST and WebSocket API |
| [`client/`](client) | Dashboard: route lamps, scenario buttons, the live Ansible log, traffic meters, and the 3D traffic view |

## Tests

| Suite | Command | Result |
|---|---|---|
| Sample app | `cd infra/app && uv run pytest` | 12 passed |
| Ansible decision logic | `cd infra/ansible && uv run pytest` | 12 passed |
| Server | `cd server && uv run pytest` | 59 passed |
| Dashboard | `cd client && bun run test` | 18 passed |
| **Whole system** | `bash infra/scripts/e2e.sh` | **38 checks, every scenario, both directions (about 6 min)** |

The end-to-end script runs on the real cluster. After every step it checks three things: the Service selector, the release annotations, and real responses from the app.

## The guide

A full plain-language guide (Typst, with architecture diagrams) explains every file, every scenario, setup, testing and the design decisions. It lives in `docs/guide/` on the author's machine and is **not tracked in Git**. Build it with:

```bash
typst compile docs/guide/main.typ docs/guide/blue-green-guide.pdf
```

---

<p align="center">
  RVCE · Semester 3 · DevOps Experiential Learning project
</p>
