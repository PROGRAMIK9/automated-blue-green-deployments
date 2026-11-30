from app.models import ClusterState, PodView, ServiceView

ANN = "bluegreen.rvce"


def make_pod(name, slot, version="v1", phase="ready", node="bluegreen-worker"):
    return PodView(name=name, slot=slot, version=version, node=node, phase=phase, restarts=0)


def make_state(
    live_slot="blue",
    live_version="v1",
    previous_slot="",
    previous_version="",
    pods=None,
    replicas=None,
    reachable=True,
    set_up=True,
):
    if not reachable or not set_up:
        return ClusterState(reachable=reachable, pods=[], live=None, preview=None, replicas={})
    idle = "green" if live_slot == "blue" else "blue"
    if pods is None:
        pods = [make_pod(f"app-{live_slot}-{i}", live_slot, live_version) for i in range(3)]
    if replicas is None:
        replicas = {live_slot: 3, idle: 0}
    live = ServiceView(
        name="app-live",
        slot=live_slot,
        annotations={
            f"{ANN}/live-slot": live_slot,
            f"{ANN}/live-version": live_version,
            f"{ANN}/previous-slot": previous_slot,
            f"{ANN}/previous-version": previous_version,
        },
    )
    preview = ServiceView(name="app-preview", slot=idle, annotations={})
    return ClusterState(reachable=True, pods=pods, live=live, preview=preview, replicas=replicas)
