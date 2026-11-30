"""Ansible filters for the blue-green playbooks.

These decisions are easier to read (and test) in Python than in Jinja:

- rollout_status: has the new version finished rolling out, or has it failed?
- smoke_summary:  how many smoke-test requests got 200 from the expected version?
- error_ratio:    what share of watch-window requests failed?
- ready_pod_names: which pods are Ready and not terminating?

The pod dicts are what `kubernetes.core.k8s_info` returns (camelCase keys).
"""

# Container "waiting" reasons that mean the new version will never become ready.
FATAL_WAITING_REASONS = {
    "CrashLoopBackOff",
    "ErrImageNeverPull",
    "ErrImagePull",
    "ImagePullBackOff",
    "InvalidImageName",
    "CreateContainerConfigError",
}


def _is_ready(pod: dict) -> bool:
    for condition in pod.get("status", {}).get("conditions") or []:
        if condition.get("type") == "Ready":
            return condition.get("status") == "True"
    return False


def _fatal_reason(pod: dict) -> str | None:
    for status in pod.get("status", {}).get("containerStatuses") or []:
        reason = ((status.get("state") or {}).get("waiting") or {}).get("reason")
        if reason in FATAL_WAITING_REASONS:
            return reason
    return None


def rollout_status(pods: list, version: str, replicas: int) -> dict:
    """Summarise a slot's rollout towards `version`.

    Returns {"state": "ready" | "progressing" | "failed", "reason": str, "ready": int}.
    Ready means: exactly `replicas` live pods, all of the new version, all Ready.
    Terminating pods are ignored.
    """
    replicas = int(replicas)
    active = [p for p in pods if not p.get("metadata", {}).get("deletionTimestamp")]
    new = [p for p in active if p.get("metadata", {}).get("labels", {}).get("version") == version]
    old = [p for p in active if p not in new]
    ready = sum(1 for p in new if _is_ready(p))

    for p in new:
        reason = _fatal_reason(p)
        if reason:
            name = p.get("metadata", {}).get("name", "?")
            return {
                "state": "failed",
                "reason": f"{version} never became ready ({reason} on {name})",
                "ready": ready,
            }

    if len(new) == replicas and not old and ready == replicas:
        return {"state": "ready", "reason": "", "ready": ready}
    return {"state": "progressing", "reason": f"{ready}/{replicas} ready", "ready": ready}


def ready_pod_names(pods: list) -> list:
    """Names of pods that are Ready and not terminating."""
    return [
        p.get("metadata", {}).get("name")
        for p in pods
        if not p.get("metadata", {}).get("deletionTimestamp") and _is_ready(p)
    ]


def smoke_summary(results: list, version: str) -> dict:
    """Count smoke-test responses that are 200 and come from the expected version."""
    ok = sum(
        1
        for r in results
        if r.get("status") == 200 and (r.get("json") or {}).get("version") == version
    )
    return {"ok": ok, "total": len(results)}


def error_ratio(results: list) -> float:
    """Share of requests that did not return 200 (connection errors count as failures)."""
    if not results:
        return 0.0
    failed = sum(1 for r in results if r.get("status") != 200)
    return round(failed / len(results), 4)


class FilterModule:
    def filters(self):
        return {
            "rollout_status": rollout_status,
            "ready_pod_names": ready_pod_names,
            "smoke_summary": smoke_summary,
            "error_ratio": error_ratio,
        }
