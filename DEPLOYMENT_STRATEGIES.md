# Deployment strategies

The learning outcome of this project. Each strategy answers the same question in a different
way: **how do users get moved from the old version to the new one?**

## 1. Recreate

Stop every old pod, then start the new ones.

```
v1 v1 v1  →  (nothing)  →  v2 v2 v2
```

- **Good:** simplest. Two versions never run at the same time, which matters when they
  can't share a database schema.
- **Bad:** downtime on every release. A bad release means another full outage to go back.
- **Kubernetes:** `spec.strategy.type: Recreate` on a Deployment.

## 2. Rolling update

Replace pods a few at a time. Kubernetes uses this by default.

```
v1 v1 v1  →  v2 v1 v1  →  v2 v2 v1  →  v2 v2 v2
```

- **Good:** no downtime, and no extra capacity needed beyond `maxSurge`.
- **Bad:** for a while, users get v1 or v2 at random. Rollback is another rolling update, so
  it is slow. Bad pods take traffic as soon as they pass readiness.
- **Kubernetes:** `spec.strategy.type: RollingUpdate` (`maxSurge`, `maxUnavailable`),
  `kubectl rollout undo`.

## 3. Blue-green (this project)

Run two full environments. Users reach only one. Deploy to the idle one, test it, then
switch all traffic in one step.

```
           ┌── Blue  v1  (live)      ┌── Blue  v1  (kept warm for rollback)
User ── Service                →  User ── Service
           └── Green v2  (tested)    └── Green v2  (live)
```

- **Good:** no downtime. The new version is tested in production conditions before any user
  sees it. Rollback is instant, because the old version is still running.
- **Bad:** double the capacity during a release. Every user switches at once, so a bug that
  only real traffic triggers hits everyone (here, the watch window plus automatic rollback
  limit that). Both versions must work with the same database.
- **Kubernetes:** two Deployments (`app-blue`, `app-green`) and one Service whose
  `selector.slot` picks the live one.

## 4. Canary

Send a small share of traffic (say 5%) to the new version, watch its metrics, then raise
the share step by step.

```
v1 ████████████████████ 95%      →   v1 ██████████ 50%   →   v2 100%
v2 █ 5%                                v2 ██████████ 50%
```

- **Good:** a bad release reaches only a few users. Decisions are based on real traffic.
- **Bad:** needs traffic splitting by weight (an ingress controller, a service mesh, or
  Argo Rollouts / Flagger) and good metrics. The release takes longer.
- **Plain Kubernetes:** only approximate. Run v1 and v2 Deployments behind one Service, and
  the replica ratio sets the traffic ratio (9:1 ≈ 10%).

## 5. A/B testing and shadow (mirroring)

- **A/B:** like canary, but the split is by *who* the user is (a header, a cookie, a region),
  to compare product variants. It is a business experiment, not a safety check.
- **Shadow:** copy live requests to the new version and throw its answers away. Users are
  never affected, but writes and side effects must be handled carefully.

## Comparison

| | Downtime | Extra capacity | Users on the new version during the release | Rollback speed | Complexity |
|---|---|---|---|---|---|
| Recreate | Yes | None | All, after the outage | Slow (another outage) | Lowest |
| Rolling | No | Small (`maxSurge`) | A growing share, mixed with old | Slow (rolls back pod by pod) | Low |
| **Blue-green** | **No** | **2× during the release** | **None until the switch, then all** | **Instant** | Medium |
| Canary | No | Small | A small share that grows | Fast | High |
| Shadow | No | 2× | None | Not needed | High |

## Where each idea appears in this repo

- **Blue-green** is the main design. `roles/switch_traffic` patches `app-live`'s selector.
  `roles/rollback` patches it back.
- **Rolling update** happens *inside* a slot. `deployment.yaml.j2` uses
  `strategy: RollingUpdate`, so when Ansible redeploys the idle slot with a new version, its
  pods are replaced in a rolling way. Users never see this, because the slot is idle.
- **Testing before the switch:** `app-preview` (:30081) is how blue-green tests the new
  version before users see it. The smoke test in `roles/verify_slot` sends 10 requests to it.
- **Something like a canary check:** after the switch, the watch window in `roles/monitor`
  sends 40 real requests and rolls back if more than 10% fail. A canary makes the same
  check, but on a small share of users rather than all of them.
- **Why keep the old slot warm:** scenario 8 (`keep_previous=false`) shows what happens
  without it. Nothing healthy is left to roll back to, so the result is an outage.
