#!/usr/bin/env bash
# Refresh the dashboards here from the running Ray head. Ray's web UI embeds
# Grafana panels by dashboard uid and panel id, and both change between Ray
# releases, so run this after a Ray upgrade has rolled out and commit the diff:
#   KUBECONFIG=<repo>/kubeconfig ./update.sh
# A dashboard that Ray adds must also be listed in kustomization.yaml.
set -euo pipefail
cd "$(dirname "$0")"

pod=$(kubectl get pod -n datasci -l ray.io/cluster=ray-kuberay,ray.io/node-type=head \
  --field-selector=status.phase=Running -o name | head -n 1)
[ -n "$pod" ] || { echo "no running Ray head pod" >&2; exit 1; }

src=/tmp/ray/session_latest/metrics/grafana/dashboards
for f in $(kubectl exec -n datasci -c ray-head "$pod" -- sh -c "cd $src && ls *.json"); do
  kubectl exec -n datasci -c ray-head "$pod" -- \
    python -c "import json; print(json.dumps(json.load(open('$src/$f')), indent=1))" \
    | tr -d '\r' > "$f.tmp"
  mv "$f.tmp" "$f"
  grep -q "=$f\$" kustomization.yaml || echo "not in kustomization.yaml: $f" >&2
done
