"""The scenario buttons: what each one runs, and whether it can run right now.

Buttons act on the current cluster state (spec §4). `compute_scenarios` turns the live
ClusterState into one ScenarioView per button, with a concrete title such as
"Release v3 → Green" and, when a button can't run, a one-line reason.
"""

from dataclasses import dataclass, field
from typing import Literal

from app.config import ANN, VERSIONS
from app.models import ClusterState, ScenarioView

Kind = Literal["setup", "reset", "release", "rollback", "chaos", "decommission"]

NOT_SET_UP = "cluster not set up"
BUSY = "another run in progress"
NO_READY_LIVE = "live slot has no ready pods"


@dataclass(frozen=True)
class ScenarioDef:
    id: str
    label: str  # short name, used when the cluster state can't fill in the title
    title: str  # template: {version}, {target}, {live}, {idle}, {previous}
    description: str
    playbook: str
    kind: Kind
    extra_vars: dict = field(default_factory=dict)


_DEFS = [
    ScenarioDef("setup", "Set up cluster", "Set up cluster", "Create the kind cluster, build v1–v3, make Blue v1 live.",
                "setup.yml", "setup"),
    ScenarioDef("reset", "Reset", "Reset to Blue v1", "Back to the start: Blue v1 live, Green scaled to 0.",
                "reset.yml", "reset"),
    ScenarioDef("release", "Release", "Release {version} → {target}",
                "Happy path: deploy, check readiness and smoke test, switch, watch. "
                "The old version stays warm for rollback.",
                "release.yml", "release"),
    ScenarioDef("release-crash", "Release (crashes on start)", "Release {version} → {target} (crashes on start)",
                "The new version exits on start. Ansible stops before the switch; traffic never moves.",
                "release.yml", "release", {"fault_crash_on_start": True}),
    ScenarioDef("release-bad-image", "Release (bad image)", "Release {version} → {target} (bad image)",
                "The image tag doesn't exist. Ansible stops before the switch; traffic never moves.",
                "release.yml", "release", {"version": "v404"}),
    ScenarioDef("release-smoke-fail", "Release (fails smoke test)", "Release {version} → {target} (fails smoke test)",
                "Pods look healthy but return errors. The smoke test catches it before the switch.",
                "release.yml", "release", {"fault_smoke_fail": True}),
    ScenarioDef("release-post-switch-fail", "Release (fails after switch)", "Release {version} → {target} (fails after switch)",
                "Passes every check, then fails under real traffic. Ansible rolls back automatically.",
                "release.yml", "release", {"fault_fail_after_requests": 5}),
    ScenarioDef("release-no-fallback", "Release, free old slot (fails after switch)", "Release {version} → {target}, free {live} (fails after switch)",
                "Frees the old slot right after the switch, then fails. Nothing healthy to roll back to: outage.",
                "release.yml", "release", {"fault_fail_after_requests": 5, "keep_previous": False}),
    ScenarioDef("rollback", "Roll back", "Roll back → {previous}",
                "Send traffic back to the previous release, if it is still running.",
                "rollback.yml", "rollback"),
    ScenarioDef("kill-pod", "Kill a pod", "Kill a pod in {live}",
                "Delete one live pod. Kubernetes replaces it while traffic keeps flowing.",
                "chaos_kill_pod.yml", "chaos"),
    ScenarioDef("decommission", "Free standby slot", "Free standby slot {idle}",
                "Scale the idle slot to 0. The old release can no longer be rolled back to.",
                "decommission.yml", "decommission"),
]

SCENARIOS: dict[str, ScenarioDef] = {d.id: d for d in _DEFS}


def next_version(live_version: str) -> str:
    if live_version in VERSIONS:
        return VERSIONS[(VERSIONS.index(live_version) + 1) % len(VERSIONS)]
    return VERSIONS[0]


def _is_set_up(state: ClusterState) -> bool:
    return state.reachable and state.live is not None and state.live.slot is not None


def _live(state: ClusterState) -> tuple[str, str]:
    slot = state.live.slot
    return slot, state.live.annotations.get(f"{ANN}/live-version", "")


def _previous(state: ClusterState) -> tuple[str, str]:
    ann = state.live.annotations
    return ann.get(f"{ANN}/previous-slot", ""), ann.get(f"{ANN}/previous-version", "")


def _ready_count(state: ClusterState, slot: str) -> int:
    return sum(1 for p in state.pods if p.slot == slot and p.phase == "ready")


def resolve_vars(defn: ScenarioDef, state: ClusterState) -> dict:
    """Extra vars for the playbook. Releases get `version` = next after live, unless fixed."""
    extra = dict(defn.extra_vars)
    if defn.kind == "release" and "version" not in extra:
        extra = {"version": next_version(_live(state)[1]), **extra}
    return extra


def _view(defn: ScenarioDef, **kw) -> ScenarioView:
    base = dict(title=defn.label, target_slot=None, version=None,
                available=False, reason=None, warning=None)
    base.update(kw)
    return ScenarioView(id=defn.id, description=defn.description, **base)


def compute_scenarios(state: ClusterState, run_active: bool) -> list[ScenarioView]:
    views = [_compute_one(d, state) for d in _DEFS]
    if run_active:
        views = [v.model_copy(update={"available": False, "reason": BUSY}) for v in views]
    return views


def _compute_one(defn: ScenarioDef, state: ClusterState) -> ScenarioView:
    if not _is_set_up(state):
        if defn.kind == "setup":
            return _view(defn, title=defn.title, available=True)
        return _view(defn, reason=NOT_SET_UP)

    live_slot, live_version = _live(state)
    idle_slot = "green" if live_slot == "blue" else "blue"
    prev_slot, prev_version = _previous(state)
    live_ready = _ready_count(state, live_slot)
    names = {
        "live": live_slot.capitalize(),
        "idle": idle_slot.capitalize(),
        "target": idle_slot.capitalize(),
        "previous": f"{prev_slot.capitalize()} {prev_version}".strip(),
    }

    if defn.kind == "setup":
        return _view(defn, title=defn.title, reason="already set up")
    if defn.kind == "reset":
        return _view(defn, title=defn.title, available=True)
    if defn.kind == "release":
        version = resolve_vars(defn, state)["version"]
        title = defn.title.format(version=version, **names)
        if live_ready == 0:
            return _view(defn, title=title, target_slot=idle_slot, version=version, reason=NO_READY_LIVE)
        return _view(defn, title=title, target_slot=idle_slot, version=version, available=True)
    if defn.kind == "rollback":
        if not prev_slot:
            return _view(defn, reason="nothing to roll back to")
        title = defn.title.format(**names)
        warning = None if _ready_count(state, prev_slot) > 0 else "will fail: previous version not running"
        return _view(defn, title=title, target_slot=prev_slot, version=prev_version or None,
                     available=True, warning=warning)
    if defn.kind == "chaos":
        title = defn.title.format(**names)
        if live_ready == 0:
            return _view(defn, title=title, target_slot=live_slot, reason=NO_READY_LIVE)
        return _view(defn, title=title, target_slot=live_slot, available=True)
    # decommission
    title = defn.title.format(**names)
    if state.replicas.get(idle_slot, 0) == 0:
        return _view(defn, title=title, target_slot=idle_slot, reason=f"{idle_slot} already at 0")
    return _view(defn, title=title, target_slot=idle_slot, available=True)
