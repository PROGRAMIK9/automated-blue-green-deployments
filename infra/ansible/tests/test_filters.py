from bluegreen import error_ratio, ready_pod_names, rollout_status, smoke_summary


def pod(version="v2", ready=True, waiting=None, deleting=False, name="p"):
    status = {"conditions": [{"type": "Ready", "status": "True" if ready else "False"}]}
    if waiting:
        status["containerStatuses"] = [{"state": {"waiting": {"reason": waiting}}}]
    metadata = {"name": name, "labels": {"version": version}}
    if deleting:
        metadata["deletionTimestamp"] = "2026-11-30T00:00:00Z"
    return {"metadata": metadata, "status": status}


def test_rollout_ready_when_all_new_pods_ready():
    pods = [pod(name=f"p{i}") for i in range(3)]

    assert rollout_status(pods, "v2", 3) == {"state": "ready", "reason": "", "ready": 3}


def test_rollout_progressing_while_old_pods_remain():
    pods = [pod(name=f"p{i}") for i in range(3)] + [pod(version="v1", name="old")]

    assert rollout_status(pods, "v2", 3)["state"] == "progressing"


def test_rollout_ignores_terminating_pods():
    pods = [pod(name=f"p{i}") for i in range(3)] + [pod(version="v1", deleting=True)]

    assert rollout_status(pods, "v2", 3)["state"] == "ready"


def test_rollout_progressing_when_not_enough_ready():
    pods = [pod(name="a"), pod(name="b", ready=False), pod(name="c", ready=False)]

    result = rollout_status(pods, "v2", 3)

    assert result["state"] == "progressing"
    assert result["ready"] == 1


def test_rollout_failed_on_crashloop():
    pods = [pod(name="a", ready=False, waiting="CrashLoopBackOff"), pod(name="b", ready=False)]

    result = rollout_status(pods, "v2", 3)

    assert result["state"] == "failed"
    assert "CrashLoopBackOff" in result["reason"]


def test_rollout_failed_on_image_never_pull():
    pods = [pod(version="v404", ready=False, waiting="ErrImageNeverPull")]

    result = rollout_status(pods, "v404", 3)

    assert result["state"] == "failed"
    assert "ErrImageNeverPull" in result["reason"]


def test_rollout_ignores_bad_reason_on_old_version_pods():
    pods = [pod(name=f"p{i}") for i in range(3)]
    pods.append(pod(version="v1", ready=False, waiting="CrashLoopBackOff", deleting=True))

    assert rollout_status(pods, "v2", 3)["state"] == "ready"


def test_rollout_progressing_with_no_pods_yet():
    assert rollout_status([], "v2", 3)["state"] == "progressing"


def uri(status, version=None):
    result = {"status": status}
    if version is not None:
        result["json"] = {"version": version}
    return result


def test_smoke_summary_counts_ok_with_matching_version():
    results = [uri(200, "v2"), uri(200, "v1"), uri(500, "v2"), uri(-1)]

    assert smoke_summary(results, "v2") == {"ok": 1, "total": 4}


def test_error_ratio():
    results = [uri(200)] * 6 + [uri(500)] * 3 + [uri(-1)]

    assert error_ratio(results) == 0.4


def test_error_ratio_empty_is_zero():
    assert error_ratio([]) == 0.0


def test_ready_pod_names_with_real_condition_fields():
    real = pod(name="a")
    real["status"]["conditions"] = [
        {"type": "PodScheduled", "status": "True", "lastTransitionTime": "t"},
        {"type": "Ready", "status": "True", "lastTransitionTime": "t", "lastProbeTime": None},
    ]
    pods = [real, pod(name="b", ready=False), pod(name="c", deleting=True)]

    assert ready_pod_names(pods) == ["a"]
