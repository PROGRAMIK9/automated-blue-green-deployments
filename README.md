# Automated Blue-Green Deployment and Traffic Management

Two identical environments (Blue and Green) run on Kubernetes. One Service sends all users to one of them. Ansible deploys each new version into the idle environment, checks it, switches traffic in one step, watches it, and rolls back automatically if it fails. A live 3D dashboard shows every real request moving between versions.

**Technologies:** Docker · Kubernetes (kind) · Ansible · Python (FastAPI) · React · TypeScript · Three.js · Tailwind CSS · Git

## Read the guide

**[docs/guide/blue-green-guide.pdf](docs/guide/blue-green-guide.pdf)**: the complete guide (83 pages, plain language). It covers what the project is, every part of the code, all eight scenarios, how to set it up from scratch, testing, troubleshooting, the design decisions, and how to explain it in a viva.

## Quick start

Needs Docker (usable without sudo), kind, kubectl, uv and bun.

```bash
# 1. Cluster + images + Blue v1 live (about 1 minute)
cd infra/ansible
uv sync
uv run ansible-galaxy collection install -r requirements.yml -p collections
uv run ansible-playbook playbooks/setup.yml

# 2. Control-panel server (new terminal)
cd server && uv sync && uv run uvicorn app.api:app --host 127.0.0.1 --port 8000

# 3. Dashboard (new terminal), then open http://localhost:5173
cd client && bun install && bun run dev
```

## Folders

| Folder | What it is |
|---|---|
| `infra/app/` | The sample app (becomes Docker images v1, v2, v3) |
| `infra/kind/` | The 3-node kind cluster |
| `infra/ansible/` | All the automation: setup, release, rollback, chaos |
| `infra/scripts/e2e.sh` | End-to-end test of every scenario on the real cluster |
| `server/` | Control-panel server: real traffic, cluster watcher, Ansible runner |
| `client/` | Dashboard with the live 3D traffic view |
| `docs/guide/` | The guide (Typst source and PDF) |

## Tests

```bash
cd infra/app && uv run pytest        # 12
cd infra/ansible && uv run pytest    # 12
cd server && uv run pytest           # 59
cd client && bun run test            # 18
bash infra/scripts/e2e.sh            # 38 checks on the real cluster
```

Rebuild the guide with `typst compile docs/guide/main.typ docs/guide/blue-green-guide.pdf`.
