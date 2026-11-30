from datetime import datetime, timezone

from kubernetes.client import (
    V1Container,
    V1ContainerState,
    V1ContainerStateRunning,
    V1ContainerStateWaiting,
    V1ContainerStatus,
    V1ObjectMeta,
    V1Pod,
    V1PodSpec,
    V1PodStatus,
    V1Service,
    V1ServiceSpec,
)

from app.cluster import pod_phase, pod_view, service_view


def container_status(ready=False, waiting=None, running=False, restarts=0):
    state = V1ContainerState(
        waiting=V1ContainerStateWaiting(reason=waiting) if waiting else None,
        running=V1ContainerStateRunning() if running else None,
    )
    return V1ContainerStatus(
        name="app", image="bluegreen-app:v1", image_id="", ready=ready,
        restart_count=restarts, state=state,
    )


def make_v1pod(statuses=None, deleting=False, labels=None, node="bluegreen-worker", name="app-blue-x"):
    return V1Pod(
        metadata=V1ObjectMeta(
            name=name,
            labels=labels or {"app": "bluegreen", "slot": "blue", "version": "v1"},
            deletion_timestamp=datetime.now(timezone.utc) if deleting else None,
        ),
        spec=V1PodSpec(containers=[V1Container(name="app")], node_name=node),
        status=V1PodStatus(phase="Running", container_statuses=statuses),
    )


def test_pending_when_no_container_status():
    assert pod_phase(make_v1pod(statuses=None)) == "pending"


def test_imagefail_err_image_never_pull():
    pod = make_v1pod([container_status(waiting="ErrImageNeverPull")])

    assert pod_phase(pod) == "imagefail"


def test_crashloop_by_reason():
    pod = make_v1pod([container_status(waiting="CrashLoopBackOff", restarts=2)])

    assert pod_phase(pod) == "crashloop"


def test_crashloop_by_restarts_not_ready():
    pod = make_v1pod([container_status(running=True, restarts=1)])

    assert pod_phase(pod) == "crashloop"


def test_ready():
    pod = make_v1pod([container_status(ready=True, running=True)])

    assert pod_phase(pod) == "ready"


def test_starting_running_not_ready():
    pod = make_v1pod([container_status(running=True)])

    assert pod_phase(pod) == "starting"


def test_pending_when_container_creating():
    pod = make_v1pod([container_status(waiting="ContainerCreating")])

    assert pod_phase(pod) == "pending"


def test_terminating_wins():
    pod = make_v1pod([container_status(ready=True, running=True)], deleting=True)

    assert pod_phase(pod) == "terminating"


def test_pod_view_reads_labels_and_node():
    pod = make_v1pod(
        [container_status(ready=True, running=True, restarts=2)],
        labels={"app": "bluegreen", "slot": "green", "version": "v2"},
        node="bluegreen-worker2",
        name="app-green-abc",
    )

    view = pod_view(pod)

    assert view.name == "app-green-abc"
    assert view.slot == "green"
    assert view.version == "v2"
    assert view.node == "bluegreen-worker2"
    assert view.phase == "ready"
    assert view.restarts == 2


def test_service_view_reads_selector_slot_and_annotations():
    svc = V1Service(
        metadata=V1ObjectMeta(name="app-live", annotations={"bluegreen.rvce/live-slot": "green"}),
        spec=V1ServiceSpec(selector={"app": "bluegreen", "slot": "green"}),
    )

    view = service_view(svc)

    assert view.name == "app-live"
    assert view.slot == "green"
    assert view.annotations == {"bluegreen.rvce/live-slot": "green"}


def test_service_view_without_annotations():
    svc = V1Service(metadata=V1ObjectMeta(name="app-preview"), spec=V1ServiceSpec(selector=None))

    view = service_view(svc)

    assert view.slot is None
    assert view.annotations == {}
