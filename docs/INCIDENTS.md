# Lab incident log

Real problems found while building and breaking this lab, how I found them and what I changed. Lab environment: single-node k3s v1.31.4 (Docker Desktop, Windows), Helm 3.16, Prometheus 3.1.

## 1. PDB blocked node drains right after install
- **Symptom:** after the first install the Deployment had 1 pod, and the PodDisruptionBudget (`minAvailable: 1`) showed `ALLOWED DISRUPTIONS 0`, so a node drain would have hung.
- **Cause:** with the HPA enabled the chart omitted `replicas`, so Kubernetes defaulted to 1 until the HPA scaled to `minReplicas` (~30 s later).
- **Fix:** on first install the chart sets `replicas: minReplicas` (detected with Helm `lookup`); on upgrades the field stays omitted so Helm never fights the HPA. Verified: fresh install → 2/2 pods, 1 allowed disruption.

## 2. Restart alert fired on every normal rollout
- **Symptom:** `K8sLabFrequentRestarts` went to *pending* right after a healthy deploy.
- **Cause:** the rule used "uptime < 120 s", which is also true for every freshly rolled-out pod.
- **Fix:** count real restarts instead: `changes(process_start_time_seconds[15m]) >= 2`, plus kube-state-metrics rules (incident 4).

## 3. Bad release: OOMKilled → CrashLoopBackOff
- **Trigger (deliberate):** release with `resources.limits.memory=8Mi`.
- **Symptom:** the new pod crash-looped (`Last State: Terminated, Reason: OOMKilled`); `helm upgrade --wait` timed out.
- **Impact:** none for users. `maxUnavailable: 0` kept both old pods serving (20/20 health checks OK during the incident).
- **Detection:** `K8sLabTargetDown` (critical) was delivered to the alert receiver.
- **Recovery:** `helm rollback k8slab <rev> --wait`.
- **Gap found:** the app-level restart rule never fired, because a container killed at start never serves `/metrics`. → incident 4.

## 4. kube-state-metrics alerts silently matched nothing
- **Symptom:** after adding kube-state-metrics and alerts on `kube_pod_container_status_restarts_total{namespace="k8slab"}`, the repeated OOM incident still only produced `TargetDown`.
- **Diagnosis:** querying Prometheus showed the series labelled `namespace="monitoring"` and `pod="kube-state-metrics-…"`. The generic pod-scrape job overwrote the metric's own `namespace`/`pod` labels with the scraped pod's labels (the originals were renamed to `exported_*`).
- **Fix:** a dedicated scrape job for kube-state-metrics with `honor_labels: true`, excluded from the generic job.
- **Verified:** the same bad release now fires `K8sLabOOMKilled`, `K8sLabCrashLooping`, `K8sLabTargetDown` and (after 5 min) `K8sLabRolloutStuck`, all delivered by Alertmanager.

## 5. Alert text bugs caught before production
- `mul 0.05 100` in Helm truncates to integers → summary said "above 0 %". Fixed with `mulf`.
- A follow-up edit put double quotes inside a double-quoted YAML string; `promtool check rules` in CI rejected it before it reached Prometheus. That's why promtool is a CI step.

## 6. Image scan gate failed: fixable HIGH CVEs
- **Symptom:** Trivy (HIGH/CRITICAL, fixable only) failed the build.
- **Cause:** (a) pip/setuptools and their vendored urllib3 in the base image, unused by a stdlib-only app; (b) Debian packages (glibc, OpenSSL, zstd) with fixes released after the base image was built.
- **Fix:** remove pip/setuptools from the image; `apt-get upgrade` at build time; weekly scheduled CI rebuild. Result: 0 fixable HIGH/CRITICAL.
