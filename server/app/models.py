"""Data shapes shared by the server and the client (client/src/net/types.ts mirrors these)."""

from typing import Literal

from pydantic import BaseModel

PodPhase = Literal["pending", "starting", "ready", "crashloop", "imagefail", "terminating"]


class PodView(BaseModel):
    name: str
    slot: str
    version: str
    node: str | None
    phase: PodPhase
    restarts: int


class ServiceView(BaseModel):
    name: str
    slot: str | None
    annotations: dict[str, str]


class ClusterState(BaseModel):
    reachable: bool
    pods: list[PodView]
    live: ServiceView | None
    preview: ServiceView | None
    replicas: dict[str, int]  # desired replicas per slot


class ScenarioView(BaseModel):
    id: str
    title: str
    description: str
    target_slot: str | None
    version: str | None
    available: bool
    reason: str | None
    warning: str | None


class RunView(BaseModel):
    id: str
    scenario_id: str
    title: str
    started_at: float
    finished_at: float | None = None
    ok: bool | None = None
    reason: str | None = None


class RequestResult(BaseModel):
    ts: float
    ok: bool
    status: int | None
    slot: str | None
    version: str | None
    pod: str | None
    latency_ms: float
    error: str | None


class Stats(BaseModel):
    rps: float
    success_pct: float
    by_slot: dict[str, int]  # keys: blue, green, error
