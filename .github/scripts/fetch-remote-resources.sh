#!/usr/bin/env bash
# Usage: GH_TOKEN=... fetch-remote-resources.sh <checkout>...
#
# For CI only (flux-local.yaml). A kustomization.yaml that lists a
# https://raw.githubusercontent.com/<owner>/<repo>/<ref>/<path> resource
# makes every `kustomize build` download it anonymously, and that host turns
# away GitHub's shared runners often enough to fail a required check: 4 of
# 300 Flux Local runs in late 2026-12, all on the Dragonfly CRD, and the
# retry minutes later failed too.
#
# This downloads each such file once through api.github.com, with the job's
# token and retries, and points the checked-out kustomization at the local
# copy. Nothing is committed: Git keeps the URL, so the cluster and Renovate
# see no difference. A file that cannot be fetched is left as it was, for
# kustomize to try.
set -euo pipefail

for root in "$@"; do
  while IFS= read -r file; do
    while IFS= read -r url; do
      if [[ ! $url =~ ^https://raw\.githubusercontent\.com/([^/]+)/([^/]+)/([^/]+)/(.+)$ ]]; then
        continue
      fi
      owner=${BASH_REMATCH[1]}
      repo=${BASH_REMATCH[2]}
      ref=${BASH_REMATCH[3]}
      path=${BASH_REMATCH[4]}
      name="remote-$(printf '%s' "$url" | sha256sum | cut -c1-12).yaml"
      dest="$(dirname "$file")/${name}"
      if curl -fsSL --retry 5 --retry-all-errors --retry-delay 5 --max-time 60 \
          -H "Authorization: Bearer ${GH_TOKEN}" \
          -H "Accept: application/vnd.github.raw+json" \
          -o "$dest" \
          "https://api.github.com/repos/${owner}/${repo}/contents/${path}?ref=${ref}"; then
        sed -i -E "s#^(\s*-\s+)${url}\s*\$#\1./${name}#" "$file"
        echo "Fetched ${url} -> ${dest}"
      else
        rm -f "$dest"
        echo "::warning::Could not prefetch ${url}; kustomize will fetch it itself"
      fi
    done < <(sed -nE 's#^\s*-\s+(https://raw\.githubusercontent\.com/\S+)\s*$#\1#p' "$file")
  done < <(grep -rlE '^\s*-\s+https://raw\.githubusercontent\.com/' "$root/kubernetes" --include=kustomization.yaml || true)
done
