#!/usr/bin/env bash
# End-to-end test: runs every blue-green scenario against the real kind cluster, in both
# directions, and checks the result of each one.
#
# Usage (from anywhere):  bash infra/scripts/e2e.sh
# Needs: the cluster from `setup.yml`, kubectl, curl, uv. Takes about 8-10 minutes.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ANSIBLE_DIR="$REPO_ROOT/infra/ansible"
CTX="kind-bluegreen"
NS="bluegreen"
LIVE_URL="http://127.0.0.1:30080/"
ANN="bluegreen.rvce"
LOG_DIR="$(mktemp -d -t bluegreen-e2e.XXXXXX)"
STEP_NO=0
START=$(date +%s)

k() { kubectl --context "$CTX" -n "$NS" "$@"; }

say() { printf '\n\033[1m[%02d] %s\033[0m\n' "$STEP_NO" "$*"; }
ok() { printf '  \033[32m✓\033[0m %s\n' "$*"; }
die() {
  printf '  \033[31m✗ %s\033[0m\n' "$*"
  echo "  logs: $LOG_DIR"
  echo "E2E FAILED"
  exit 1
}

# Run a playbook and print its STEP/REASON lines. Sets LAST_LOG and LAST_RC.
run_playbook() {
  local playbook="$1" vars="${2:-}"
  STEP_NO=$((STEP_NO + 1))
  LAST_LOG="$LOG_DIR/$(printf '%02d' "$STEP_NO")-$playbook.log"
  local args=(uv run ansible-playbook "playbooks/$playbook.yml")
  [ -n "$vars" ] && args+=(-e "$vars")
  say "$playbook ${vars}"
  set +e
  (cd "$ANSIBLE_DIR" && "${args[@]}") >"$LAST_LOG" 2>&1
  LAST_RC=$?
  set -e
  grep -oE '(STEP|REASON): [^"]*' "$LAST_LOG" | grep -v '{{' | uniq | sed 's/^/    /' || true
}

# play <playbook> [vars-json]: the playbook must succeed.
play() {
  run_playbook "$@"
  [ "$LAST_RC" -eq 0 ] || die "$1 failed (exit $LAST_RC), expected success"
  ok "$1 succeeded"
}

# play_fail <playbook> <reason-substring> [vars-json]: must fail with that REASON.
play_fail() {
  local playbook="$1" expected="$2" vars="${3:-}"
  run_playbook "$playbook" "$vars"
  [ "$LAST_RC" -ne 0 ] || die "$playbook succeeded, expected failure with '$expected'"
  grep -q "REASON: .*$expected" "$LAST_LOG" || die "$playbook failed without REASON containing '$expected'"
  ok "$playbook failed as expected ($expected)"
}

# assert_live <slot> <version>: Service selector, annotations and real traffic all agree.
assert_live() {
  local slot="$1" version="$2"
  local selector live_slot live_version
  selector=$(k get svc app-live -o jsonpath='{.spec.selector.slot}')
  live_slot=$(k get svc app-live -o jsonpath="{.metadata.annotations.${ANN//./\\.}/live-slot}")
  live_version=$(k get svc app-live -o jsonpath="{.metadata.annotations.${ANN//./\\.}/live-version}")
  [ "$selector" = "$slot" ] || die "app-live selector is '$selector', expected '$slot'"
  [ "$live_slot" = "$slot" ] && [ "$live_version" = "$version" ] ||
    die "annotations say $live_slot $live_version, expected $slot $version"
  local i body
  for i in 1 2 3 4 5; do
    body=$(curl -s --max-time 2 "$LIVE_URL") || die "no response from $LIVE_URL"
    echo "$body" | grep -q "\"slot\":\"$slot\"" && echo "$body" | grep -q "\"version\":\"$version\"" ||
      die "request $i answered by: $body"
  done
  ok "live = $slot $version (selector, annotations, 5/5 real requests)"
}

# assert_selector <slot>: only the selector (used when the live version is broken).
assert_selector() {
  local selector
  selector=$(k get svc app-live -o jsonpath='{.spec.selector.slot}')
  [ "$selector" = "$1" ] || die "app-live selector is '$selector', expected '$1'"
  ok "app-live selector = $1"
}

# assert_replicas <slot> <n>: desired replicas of app-<slot>.
assert_replicas() {
  local got
  got=$(k get deploy "app-$1" -o jsonpath='{.spec.replicas}')
  [ "$got" = "$2" ] || die "app-$1 has $got replicas, expected $2"
  ok "app-$1 replicas = $2"
}

# wait_ready <slot> <n> <timeout-s>
wait_ready() {
  local slot="$1" want="$2" timeout="$3" t=0 ready
  while [ "$t" -lt "$timeout" ]; do
    ready=$(k get deploy "app-$slot" -o jsonpath='{.status.readyReplicas}')
    [ "${ready:-0}" = "$want" ] && { ok "app-$slot back to $want/$want ready after ${t}s"; return; }
    sleep 1
    t=$((t + 1))
  done
  die "app-$slot not $want/$want ready after ${timeout}s"
}

echo "Blue-green end-to-end test  (logs: $LOG_DIR)"
k get svc app-live >/dev/null 2>&1 || die "cluster not set up: run infra/ansible playbooks/setup.yml first"

# Baseline and the rollback guard.
play reset
assert_live blue v1
play_fail rollback "nothing to roll back to"
assert_live blue v1

# Scenario 1: happy path (blue -> green), old slot kept warm.
play release '{"version":"v2"}'
assert_live green v2
assert_replicas blue 3

# Scenario 6: kill a live pod, Kubernetes replaces it.
play chaos_kill_pod
wait_ready green 3 30
assert_live green v2

# Scenario 5: manual rollback, and back again.
play rollback
assert_live blue v1
play rollback
assert_live green v2

# Scenario 7: reverse direction (green -> blue).
play release '{"version":"v3"}'
assert_live blue v3

# Scenarios 2a, 2b, 3: failures before the switch (release targets green; traffic must not move).
play_fail release "CrashLoopBackOff" '{"version":"v1","fault_crash_on_start":true}'
assert_live blue v3
assert_replicas green 0
play_fail release "ErrImageNeverPull" '{"version":"v404"}'
assert_live blue v3
play_fail release "smoke test failed" '{"version":"v1","fault_smoke_fail":true}'
assert_live blue v3

# Scenario 4: failure after the switch -> automatic rollback (blue -> green -> blue).
play_fail release "post-switch errors" '{"version":"v1","fault_fail_after_requests":5}'
assert_live blue v3
assert_replicas green 0

# Scenario 4, reverse direction (green live, release goes to blue).
play reset
play release '{"version":"v2"}'
assert_live green v2
play_fail release "post-switch errors" '{"version":"v3","fault_fail_after_requests":5}'
assert_live green v2
assert_replicas blue 0

# Scenario 8: old slot freed right after the switch, new version fails -> no healthy fallback.
play reset
play_fail release "no healthy fallback" '{"version":"v2","fault_fail_after_requests":5,"keep_previous":false}'
assert_selector green
assert_replicas blue 0

# Back to baseline.
play reset
assert_live blue v1

echo
echo "All scenarios passed in $(( $(date +%s) - START ))s  (logs: $LOG_DIR)"
echo "E2E PASSED"
