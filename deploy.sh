#!/usr/bin/env bash
# Local deploy: build image, load into k3s, helm upgrade, sync alert rules to Prometheus.
set -euo pipefail
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")"
TAG="${1:-$(grep '^appVersion' chart/Chart.yaml | cut -d'"' -f2)}"
IMG=ghcr.io/ramizaiter1989/k8s-platform-lab
docker build -q -t "$IMG:$TAG" --build-arg APP_VERSION="$TAG" app
docker save "$IMG:$TAG" | docker exec -i k8slab-k3s ctr images import - >/dev/null
./helm.sh upgrade --install k8slab chart -n k8slab --set image.tag="$TAG" --wait --timeout 120s | grep -E "STATUS|REVISION"
kubectl -n k8slab get cm k8slab-k8slab-rules -o jsonpath='{.data.k8slab\.rules\.yaml}' > rules.tmp.yaml
kubectl -n monitoring create configmap k8slab-rules --from-file=k8slab.rules.yaml=rules.tmp.yaml --dry-run=client -o yaml | kubectl apply -f - >/dev/null
kubectl -n monitoring rollout restart deploy/prometheus >/dev/null && kubectl -n monitoring rollout status deploy/prometheus --timeout=120s >/dev/null
echo "deployed $TAG"
