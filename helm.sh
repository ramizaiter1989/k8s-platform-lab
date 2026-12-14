#!/usr/bin/env bash
# Run Helm from its official image inside the k3s container's network namespace (no local Helm install needed).
export MSYS_NO_PATHCONV=1
ROOT="$(cd "$(dirname "$0")" && (pwd -W 2>/dev/null || pwd))"
exec docker run --rm -v "$ROOT:/w" -w /w \
  -e KUBECONFIG=/w/.kube/config.incluster --network container:k8slab-k3s alpine/helm:3.16.4 "$@"
