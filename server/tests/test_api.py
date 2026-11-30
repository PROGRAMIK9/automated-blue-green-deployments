import asyncio

import pytest
from conftest import make_state
from fastapi.testclient import TestClient

from app.api import create_app
from app.models import ClusterState, RunView
from app.runner import RunInProgress


class FakeWatcher:
    def __init__(self, state: ClusterState, on_change):
        self.state = state
        self.on_change = on_change

    async def run(self):
        self.on_change(self.state)
        await asyncio.Event().wait()


class FakeLoad:
    def __init__(self, publish_result):
        self.enabled = False
        self.rate = 20

    async def run(self):
        await asyncio.Event().wait()


class FakeRunner:
    def __init__(self, publish):
        self.publish = publish
        self.calls = []
        self.active = None
        self.on_change = None

    async def start(self, defn, extra_vars, title=None):
        if self.active is not None:
            raise RunInProgress(self.active.title)
        self.calls.append((defn.id, extra_vars, title))
        self.active = RunView(id="r1", scenario_id=defn.id, title=title or defn.label, started_at=1.0)
        return self.active


def make_client(state: ClusterState):
    runners = []

    def runner_factory(publish):
        runner = FakeRunner(publish)
        runners.append(runner)
        return runner

    app = create_app(
        watcher_factory=lambda on_change: FakeWatcher(state, on_change),
        loadgen_factory=FakeLoad,
        runner_factory=runner_factory,
    )
    return app, runners


@pytest.fixture
def blue_v1():
    app, runners = make_client(make_state(live_slot="blue", live_version="v1"))
    with TestClient(app) as client:
        yield client, runners[0]


def test_state_endpoint_when_unreachable():
    app, _ = make_client(make_state(reachable=False))
    with TestClient(app) as client:
        body = client.get("/api/state").json()

    assert body["cluster"]["reachable"] is False
    assert [s["id"] for s in body["scenarios"] if s["available"]] == ["setup"]
    assert body["run"] is None
    assert body["load"] == {"enabled": False, "rate": 20}


def test_state_endpoint_with_cluster(blue_v1):
    client, _ = blue_v1

    body = client.get("/api/state").json()

    assert body["cluster"]["live"]["slot"] == "blue"
    release = next(s for s in body["scenarios"] if s["id"] == "release")
    assert release["title"] == "Release v2 → Green"


def test_scenarios_endpoint(blue_v1):
    client, _ = blue_v1

    ids = [s["id"] for s in client.get("/api/scenarios").json()]

    assert ids[0] == "setup" and "rollback" in ids


def test_run_endpoint_starts_release_with_next_version(blue_v1):
    client, runner = blue_v1

    response = client.post("/api/scenarios/release/run")

    assert response.status_code == 202
    assert response.json()["scenario_id"] == "release"
    assert runner.calls == [("release", {"version": "v2"}, "Release v2 → Green")]


def test_run_endpoint_conflict(blue_v1):
    client, _ = blue_v1

    assert client.post("/api/scenarios/release/run").status_code == 202
    response = client.post("/api/scenarios/kill-pod/run")

    assert response.status_code == 409


def test_run_unknown_404(blue_v1):
    client, _ = blue_v1

    assert client.post("/api/scenarios/nope/run").status_code == 404


def test_run_unavailable_400(blue_v1):
    client, runner = blue_v1

    response = client.post("/api/scenarios/rollback/run")

    assert response.status_code == 400
    assert response.json()["detail"] == "nothing to roll back to"
    assert runner.calls == []


def test_ws_sends_snapshot_first(blue_v1):
    client, _ = blue_v1

    with client.websocket_connect("/ws") as ws:
        first = ws.receive_json()

    assert first["type"] == "snapshot"
    assert first["cluster"]["live"]["slot"] == "blue"
    assert any(s["id"] == "release" for s in first["scenarios"])
    assert first["run"] is None
    assert first["load"] == {"enabled": False, "rate": 20}


def test_ws_receives_published_events(blue_v1):
    client, runner = blue_v1

    with client.websocket_connect("/ws") as ws:
        ws.receive_json()  # snapshot
        runner.publish({"type": "run_step", "kind": "step", "text": "hello"})
        event = ws.receive_json()

    assert event == {"type": "run_step", "kind": "step", "text": "hello"}


def test_load_endpoint_clamps_rate(blue_v1):
    client, _ = blue_v1

    high = client.post("/api/load", json={"enabled": True, "rate": 500}).json()
    low = client.post("/api/load", json={"enabled": True, "rate": 0}).json()

    assert high == {"enabled": True, "rate": 100}
    assert low == {"enabled": True, "rate": 1}
    assert client.get("/api/state").json()["load"] == {"enabled": True, "rate": 1}
