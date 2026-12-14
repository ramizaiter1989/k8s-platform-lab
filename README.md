# k8s-platform-lab

A small service run the way I would run it in production on Kubernetes: a hardened Helm chart, a CI/CD pipeline with security gates, and Prometheus alerting. Every failure scenario below was reproduced on a real cluster and fixed. Those fixes are in [docs/INCIDENTS.md](docs/INCIDENTS.md).

> Scope: this is a learning and portfolio lab (single-node k3s v1.31 locally, kind in CI), not a production platform. It exists to practise operating Kubernetes properly, not just deploying to it.

## What is in it

| Area | What it does |
|---|---|
| **App** (`app/`) | Python stdlib HTTP service: `/healthz`, `/readyz` (warm-up + drain on SIGTERM), `/metrics` (Prometheus format), `/api/secure` (token from a Kubernetes Secret). Unit tests. |
| **Image** | Non-root UID 10001, Debian security updates applied at build, unused pip/setuptools removed. Trivy gate: **0 fixable HIGH/CRITICAL**. |
| **Helm chart** (`chart/`) | Rolling updates with `maxUnavailable: 0`, startup/liveness/readiness probes, CPU/memory requests and limits, HPA (2–5 pods), PodDisruptionBudget, default-deny NetworkPolicy, read-only root filesystem, dropped capabilities, seccomp `RuntimeDefault`, no service-account token, config checksum → automatic rollout on config change. |
| **Secrets** | Never in git or values. The chart only references an existing Secret (`existingSecret`); created out of band (kubectl / External Secrets / Sealed Secrets). In CI a token is generated per run and masked. |
| **CI/CD** (`.github/workflows/ci.yml`) | unit tests → `helm lint --strict` + kubeconform schema validation + `promtool check rules` → image build + **Trivy scan (fails on fixable HIGH/CRITICAL, SARIF to GitHub Security)** → **e2e on a kind cluster** (`helm install --atomic`, smoke tests, Secret check, zero-downtime rolling upgrade test) → push to GHCR with the short-lived `GITHUB_TOKEN` (no stored registry password). Least-privilege `permissions:` per job, weekly scheduled rebuild for new base-image fixes. |
| **Monitoring** (`monitoring/`) | Prometheus (pod discovery, read-only RBAC), kube-state-metrics, Alertmanager (critical alerts page immediately, warnings grouped), a webhook sink that logs delivered alerts; Telegram receiver prepared (bot token from a Secret file). |

> **CI status:** GitHub Actions runs are currently blocked on this account by a billing hold, so no green badge yet. Every stage was run locally against the same files instead: unit tests, `helm lint --strict`, kubeconform, `promtool`, `actionlint` (0 findings), the Trivy gate, and the install/upgrade/rollback scenarios on a real k3s cluster (results below).

## Alerts

| Alert | Severity | Fires when | Verified in the lab |
|---|---|---|---|
| `K8sLabTargetDown` | critical | a pod can't be scraped for 1 min | ✅ crash-looping release |
| `K8sLabNoReadyPods` | critical | no healthy pod is scraped | rule loaded |
| `K8sLabHighErrorRate` | warning | 5xx rate > 5 % for 2 min | ✅ load test with 33 % errors (~2.5 min to alert) |
| `K8sLabCrashLooping` | critical | ≥ 2 container restarts in 10 min (kube-state-metrics) | ✅ |
| `K8sLabOOMKilled` | warning | last termination reason OOMKilled + recent restart | ✅ |
| `K8sLabRolloutStuck` | warning | updated replicas < desired for 5 min | ✅ |
| `K8sLabFrequentRestarts` | warning | app-level cross-check via `process_start_time_seconds` | rule loaded |

Each alert links to a section of [docs/RUNBOOK.md](docs/RUNBOOK.md).

## Results from the lab (k3s v1.31.4)

- **Zero-downtime rollout:** 442/442 requests returned 200 during a `helm upgrade`.
- **Bad release contained:** a release with an 8 Mi memory limit was OOMKilled and crash-looped. The two old pods kept serving (20/20 health checks OK), four alerts fired, and `helm rollback` restored it.
- **NetworkPolicy:** a pod in another namespace can't reach the app; Prometheus in `monitoring` can.
- **Secret handling:** `/api/secure` returns 401 without a token and 200 with the token from the Secret.

## Run it locally

Needs Docker and kubectl only (k3s and Helm run as containers):

```bash
docker run -d --name k8slab-k3s --privileged -p 16443:6443 rancher/k3s:v1.31.4-k3s1 server --tls-san 127.0.0.1
mkdir -p .kube && docker exec k8slab-k3s cat /etc/rancher/k3s/k3s.yaml | sed 's/:6443/:16443/' > .kube/config
sed 's/:16443/:6443/' .kube/config > .kube/config.incluster
export KUBECONFIG=$PWD/.kube/config
kubectl create ns k8slab && kubectl create ns monitoring
kubectl -n k8slab create secret generic k8slab-api --from-literal=api-token="$(openssl rand -base64 24)"
kubectl apply -f monitoring/
./deploy.sh            # build, load image into k3s, helm upgrade, sync alert rules
```

## Next steps I would take in production

- GitOps (Argo CD / Flux) instead of `helm upgrade` from CI; OIDC from CI to the cluster instead of long-lived kubeconfigs.
- External Secrets Operator with a vault backend.
- kube-prometheus-stack + Grafana dashboards, Loki for logs.
- Distroless base image: 47 HIGH CVEs without an upstream fix remain in Debian slim (none fixable today).
- Image signing (cosign) and admission policy (Kyverno) to allow only signed, non-root images.
