from conftest import make_pod, make_state

from app.scenarios import SCENARIOS, compute_scenarios, next_version, resolve_vars


def by_id(views):
    return {v.id: v for v in views}


def test_next_version_rotation():
    assert next_version("v1") == "v2"
    assert next_version("v2") == "v3"
    assert next_version("v3") == "v1"
    assert next_version("") == "v1"


def test_titles_are_concrete():
    views = by_id(compute_scenarios(make_state(live_slot="blue", live_version="v2"), run_active=False))

    release = views["release"]
    assert release.title == "Release v3 → Green"
    assert release.target_slot == "green"
    assert release.version == "v3"
    assert release.available is True


def test_bad_image_title_uses_v404():
    views = by_id(compute_scenarios(make_state(), run_active=False))

    assert views["release-bad-image"].version == "v404"
    assert "v404" in views["release-bad-image"].title


def test_unreachable_cluster_only_setup_available():
    for state in (make_state(reachable=False), make_state(set_up=False)):
        views = compute_scenarios(state, run_active=False)

        available = [v.id for v in views if v.available]
        assert available == ["setup"]
        assert all(v.reason == "cluster not set up" for v in views if v.id != "setup")


def test_setup_unavailable_once_set_up():
    views = by_id(compute_scenarios(make_state(), run_active=False))

    assert views["setup"].available is False
    assert views["setup"].reason == "already set up"


def test_run_active_disables_all():
    views = compute_scenarios(make_state(), run_active=True)

    assert not any(v.available for v in views)
    assert all(v.reason == "another run in progress" for v in views)


def test_rollback_unavailable_without_previous():
    views = by_id(compute_scenarios(make_state(), run_active=False))

    assert views["rollback"].available is False
    assert views["rollback"].reason == "nothing to roll back to"


def test_rollback_available_when_previous_running():
    pods = [make_pod(f"g{i}", "green", "v2") for i in range(3)] + [
        make_pod(f"b{i}", "blue", "v1") for i in range(3)
    ]
    state = make_state(live_slot="green", live_version="v2", previous_slot="blue",
                       previous_version="v1", pods=pods, replicas={"green": 3, "blue": 3})

    rollback = by_id(compute_scenarios(state, run_active=False))["rollback"]

    assert rollback.available is True
    assert rollback.warning is None
    assert rollback.title == "Roll back → Blue v1"
    assert rollback.target_slot == "blue"


def test_rollback_warning_when_previous_not_ready():
    state = make_state(live_slot="green", live_version="v2", previous_slot="blue",
                       previous_version="v1")

    rollback = by_id(compute_scenarios(state, run_active=False))["rollback"]

    assert rollback.available is True
    assert rollback.warning == "will fail: previous version not running"


def test_kill_pod_needs_ready_live_pod():
    crashing = [make_pod(f"b{i}", "blue", phase="crashloop") for i in range(3)]

    views = by_id(compute_scenarios(make_state(pods=crashing), run_active=False))

    assert views["kill-pod"].available is False
    assert views["kill-pod"].reason


def test_releases_need_ready_live_pod():
    views = by_id(compute_scenarios(make_state(pods=[]), run_active=False))

    assert views["release"].available is False
    assert views["release"].reason == "live slot has no ready pods"


def test_decommission_needs_running_standby():
    idle_up = make_state(replicas={"blue": 3, "green": 3})
    idle_down = make_state(replicas={"blue": 3, "green": 0})

    assert by_id(compute_scenarios(idle_up, run_active=False))["decommission"].available is True
    down = by_id(compute_scenarios(idle_down, run_active=False))["decommission"]
    assert down.available is False


def test_resolve_vars_fills_next_version():
    defn = SCENARIOS["release-post-switch-fail"]

    assert resolve_vars(defn, make_state(live_version="v2")) == {
        "version": "v3",
        "fault_fail_after_requests": 5,
    }


def test_resolve_vars_bad_image_keeps_v404():
    assert resolve_vars(SCENARIOS["release-bad-image"], make_state())["version"] == "v404"


def test_resolve_vars_non_release_has_no_version():
    assert resolve_vars(SCENARIOS["rollback"], make_state()) == {}


def test_scenario_order_is_stable():
    ids = [v.id for v in compute_scenarios(make_state(), run_active=False)]

    assert ids == [
        "setup", "reset", "release", "release-crash", "release-bad-image",
        "release-smoke-fail", "release-post-switch-fail", "release-no-fallback",
        "rollback", "kill-pod", "decommission",
    ]
