"""HTTP + WebSocket API for the dashboard.

Run:  uv run uvicorn app.api:app --host 127.0.0.1 --port 8000

  GET  /api/state                 everything the dashboard needs, in one response
  GET  /api/scenarios             the scenario buttons for the current state
  POST /api/scenarios/{id}/run    start a scenario (runs its Ansible playbook)
  POST /api/load                  turn the traffic on/off and set its rate
  WS   /ws                        a snapshot, then live events
"""

import asyncio
import contextlib
from collections.abc import Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel

from app.cluster import ClusterWatcher
from app.config import ANSIBLE_DIR
from app.hub import Hub
from app.loadgen import LoadGenerator
from app.models import ClusterState, RunView, ScenarioView
from app.runner import PlaybookRunner, RunInProgress
from app.scenarios import SCENARIOS, compute_scenarios, resolve_vars

MIN_RATE, MAX_RATE = 1, 100


class LoadSettings(BaseModel):
    enabled: bool
    rate: int


def _default_runner(publish: Callable[[dict], None]) -> PlaybookRunner:
    return PlaybookRunner(ANSIBLE_DIR, publish)


def create_app(
    watcher_factory: Callable = ClusterWatcher,
    loadgen_factory: Callable = LoadGenerator,
    runner_factory: Callable = _default_runner,
) -> FastAPI:
    hub = Hub()
    cluster = {"state": ClusterState(reachable=False, pods=[], live=None, preview=None, replicas={})}
    runner = runner_factory(hub.publish)
    loadgen = loadgen_factory(hub.add_result)

    def scenarios() -> list[ScenarioView]:
        return compute_scenarios(cluster["state"], run_active=runner.active is not None)

    def publish_scenarios() -> None:
        hub.publish({"type": "scenarios", "items": scenarios()})

    def on_cluster_change(state: ClusterState) -> None:
        cluster["state"] = state
        hub.publish({"type": "cluster", "cluster": state})
        publish_scenarios()

    runner.on_change = publish_scenarios
    watcher = watcher_factory(on_cluster_change)

    def load_settings() -> dict:
        return {"enabled": loadgen.enabled, "rate": loadgen.rate}

    def snapshot() -> dict:
        return {
            "cluster": cluster["state"],
            "scenarios": scenarios(),
            "run": runner.active,
            "load": load_settings(),
        }

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        tasks = [
            asyncio.create_task(watcher.run(), name="watcher"),
            asyncio.create_task(loadgen.run(), name="loadgen"),
            asyncio.create_task(hub.flush_loop(), name="flush"),
        ]
        try:
            yield
        finally:
            if hasattr(watcher, "stop"):
                watcher.stop()
            for task in tasks:
                task.cancel()
            for task in tasks:
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task

    app = FastAPI(title="Blue-green control panel", lifespan=lifespan)

    @app.get("/api/state")
    async def get_state():
        return jsonable_encoder(snapshot())

    @app.get("/api/scenarios", response_model=list[ScenarioView])
    async def get_scenarios():
        return scenarios()

    @app.post("/api/scenarios/{scenario_id}/run", status_code=202, response_model=RunView)
    async def run_scenario(scenario_id: str):
        defn = SCENARIOS.get(scenario_id)
        if defn is None:
            raise HTTPException(404, f"unknown scenario '{scenario_id}'")
        if runner.active is not None:
            raise HTTPException(409, f"another run in progress: {runner.active.title}")
        view = next(v for v in scenarios() if v.id == scenario_id)
        if not view.available:
            raise HTTPException(400, view.reason or "not available right now")
        try:
            return await runner.start(defn, resolve_vars(defn, cluster["state"]), title=view.title)
        except RunInProgress as exc:
            raise HTTPException(409, f"another run in progress: {exc}") from exc

    @app.post("/api/load")
    async def set_load(settings: LoadSettings):
        loadgen.enabled = settings.enabled
        loadgen.rate = min(MAX_RATE, max(MIN_RATE, settings.rate))
        return load_settings()

    @app.websocket("/ws")
    async def websocket(ws: WebSocket):
        await ws.accept()
        queue = hub.connect(ws)
        try:
            await ws.send_json(jsonable_encoder({"type": "snapshot", **snapshot()}))
            while True:
                await ws.send_json(await queue.get())
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            hub.disconnect(queue)

    return app


app = create_app()
