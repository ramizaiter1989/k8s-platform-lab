# Runbook

## TargetDown
A pod can't be scraped. `kubectl -n k8slab get pods`; if it's not Running, see CrashLoop. If it's Running, check the NetworkPolicy (does it still allow the `monitoring` namespace?) and `kubectl -n k8slab logs <pod>`.

## NoReadyPods
The service is down. Check `kubectl -n k8slab get pods,events`; `helm history k8slab -n k8slab`. If a release just happened: `helm rollback k8slab <last-good-revision> -n k8slab --wait`.

## HighErrorRate
More than 5 % 5xx. Check whether it started with a release (`helm history`). Logs: `kubectl -n k8slab logs -l app.kubernetes.io/name=k8slab --since=10m`. Roll back if release-related; otherwise check dependencies.

## CrashLoop
`kubectl -n k8slab describe pod <pod>`: look at `Last State: Terminated, Reason:` and events.
- `OOMKilled` → see below.
- `Error` + exit code → `kubectl logs <pod> --previous`.
- `CreateContainerConfigError` → missing Secret/ConfigMap key (`existingSecret` must exist).

## OOMKilled
The memory limit is below what the process needs. Compare `kubectl top pod` with the limits. Short term: roll back. Fix: raise `resources.limits.memory` in values (baseline in the lab: ~13 Mi used, limit 64 Mi), or find the leak if usage grows over time.

## RolloutStuck
New pods aren't becoming ready, so `maxUnavailable: 0` keeps the old ones serving; users are not affected yet. Find out why the new ReplicaSet fails (see CrashLoop / ImagePullBackOff), then `helm rollback`.
