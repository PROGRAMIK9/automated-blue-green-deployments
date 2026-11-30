"""Read the cluster: turn Kubernetes objects into small views, and watch for changes.

ClusterWatcher keeps one ClusterState up to date. It runs one background (daemon) thread per
resource kind (pods, services, deployments). Each thread lists the kind, then watches it,
and calls `on_change` with a fresh ClusterState after every event. If the API cannot
be reached (for example, kind isn't running yet), the state becomes `reachable=False`
and the thread retries every 3 seconds.
"""

import asyncio
import logging
import threading
import time
from collections.abc import Callable

from kubernetes import client, config, watch
from kubernetes.client import V1Deployment, V1Pod, V1Service

from app.config import KUBE_CONTEXT, NAMESPACE
from app.models import ClusterState, PodPhase, PodView, ServiceView

log = logging.getLogger(__name__)

IMAGE_FAIL_REASONS = {
    "ErrImageNeverPull",
    "ErrImagePull",
    "ImagePullBackOff",
    "InvalidImageName",
}
RETRY_S = 3
WATCH_TIMEOUT_S = 60


def pod_phase(pod: V1Pod) -> PodPhase:
    """Simplified phase used by the dashboard. The first matching rule wins."""
    if pod.metadata.deletion_timestamp is not None:
        return "terminating"
    statuses = (pod.status.container_statuses if pod.status else None) or []
    if not statuses:
        return "pending"
    waiting = [s.state.waiting.reason for s in statuses if s.state and s.state.waiting]
    if any(reason in IMAGE_FAIL_REASONS for reason in waiting):
        return "imagefail"
    all_ready = all(s.ready for s in statuses)
    if "CrashLoopBackOff" in waiting or (not all_ready and any(s.restart_count > 0 for s in statuses)):
        return "crashloop"
    if all_ready:
        return "ready"
    if any(s.state and s.state.running for s in statuses):
        return "starting"
    return "pending"


def pod_view(pod: V1Pod) -> PodView:
    labels = pod.metadata.labels or {}
    statuses = (pod.status.container_statuses if pod.status else None) or []
    return PodView(
        name=pod.metadata.name,
        slot=labels.get("slot", "unknown"),
        version=labels.get("version", "unknown"),
        node=pod.spec.node_name if pod.spec else None,
        phase=pod_phase(pod),
        restarts=sum(s.restart_count for s in statuses),
    )


def service_view(svc: V1Service) -> ServiceView:
    selector = (svc.spec.selector if svc.spec else None) or {}
    return ServiceView(
        name=svc.metadata.name,
        slot=selector.get("slot"),
        annotations=dict(svc.metadata.annotations or {}),
    )


class ClusterWatcher:
    """Keeps a live ClusterState for namespace `bluegreen` and reports every change."""

    def __init__(self, on_change: Callable[[ClusterState], None]):
        self._on_change = on_change
        self._lock = threading.Lock()
        self._pods: dict[str, PodView] = {}
        self._services: dict[str, ServiceView] = {}
        self._replicas: dict[str, int] = {}
        self._healthy = {"pods": False, "services": False, "deployments": False}
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop = threading.Event()

    def snapshot(self) -> ClusterState:
        with self._lock:
            reachable = all(self._healthy.values())
            return ClusterState(
                reachable=reachable,
                pods=sorted(self._pods.values(), key=lambda p: p.name) if reachable else [],
                live=self._services.get("app-live") if reachable else None,
                preview=self._services.get("app-preview") if reachable else None,
                replicas=dict(self._replicas) if reachable else {},
            )

    def _notify(self) -> None:
        state = self.snapshot()
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._on_change, state)

    async def run(self) -> None:
        """Start one daemon thread per kind and wait until cancelled or stopped.

        Daemon threads, not asyncio.to_thread: a watch call blocks for up to
        WATCH_TIMEOUT_S, and executor threads would hold up server shutdown.
        """
        self._loop = asyncio.get_running_loop()
        self._notify()  # start as "unreachable" until the first list succeeds
        for kind in ("pods", "services", "deployments"):
            threading.Thread(target=self._watch_kind, args=(kind,), name=f"watch-{kind}", daemon=True).start()
        try:
            while not self._stop.is_set():
                await asyncio.sleep(0.5)
        finally:
            self._stop.set()

    def stop(self) -> None:
        self._stop.set()

    # --- background threads -------------------------------------------------

    def _api(self):
        api_client = config.new_client_from_config(context=KUBE_CONTEXT)
        return client.CoreV1Api(api_client), client.AppsV1Api(api_client)

    def _list_fn(self, kind: str, core: client.CoreV1Api, apps: client.AppsV1Api):
        return {
            "pods": core.list_namespaced_pod,
            "services": core.list_namespaced_service,
            "deployments": apps.list_namespaced_deployment,
        }[kind]

    def _apply(self, kind: str, event_type: str, obj) -> None:
        name = obj.metadata.name
        with self._lock:
            if kind == "pods":
                if event_type == "DELETED":
                    self._pods.pop(name, None)
                else:
                    self._pods[name] = pod_view(obj)
            elif kind == "services":
                if event_type == "DELETED":
                    self._services.pop(name, None)
                else:
                    self._services[name] = service_view(obj)
            else:
                slot = (obj.metadata.labels or {}).get("slot")
                if slot:
                    if event_type == "DELETED":
                        self._replicas.pop(slot, None)
                    else:
                        self._replicas[slot] = _desired_replicas(obj)

    def _replace_all(self, kind: str, items) -> None:
        with self._lock:
            if kind == "pods":
                self._pods = {i.metadata.name: pod_view(i) for i in items}
            elif kind == "services":
                self._services = {i.metadata.name: service_view(i) for i in items}
            else:
                self._replicas = {
                    (i.metadata.labels or {}).get("slot"): _desired_replicas(i)
                    for i in items
                    if (i.metadata.labels or {}).get("slot")
                }
            self._healthy[kind] = True

    def _mark_unhealthy(self, kind: str) -> None:
        with self._lock:
            was_healthy = self._healthy[kind]
            self._healthy[kind] = False
        if was_healthy:
            self._notify()

    def _watch_kind(self, kind: str) -> None:
        while not self._stop.is_set():
            listed = False
            try:
                core, apps = self._api()
                list_fn = self._list_fn(kind, core, apps)
                listing = list_fn(NAMESPACE, label_selector="app=bluegreen")
                self._replace_all(kind, listing.items)
                listed = True
                self._notify()
                stream = watch.Watch().stream(
                    list_fn,
                    NAMESPACE,
                    label_selector="app=bluegreen",
                    resource_version=listing.metadata.resource_version,
                    timeout_seconds=WATCH_TIMEOUT_S,
                )
                for event in stream:
                    if self._stop.is_set():
                        return
                    self._apply(kind, event["type"], event["object"])
                    self._notify()
            except Exception as exc:  # API down, kubeconfig missing, watch expired, ...
                log.info("watch %s: %s", kind, exc)
                if listed:
                    time.sleep(0.5)  # the watch broke after a good list: re-list soon
                    continue
                self._mark_unhealthy(kind)
                time.sleep(RETRY_S)


def _desired_replicas(deployment: V1Deployment) -> int:
    return int((deployment.spec.replicas if deployment.spec else 0) or 0)
