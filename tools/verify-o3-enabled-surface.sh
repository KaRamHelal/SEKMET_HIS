#!/usr/bin/env bash
# Prove every O3 microfrontend enabled by the source assembly is served at runtime.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
_cfg_val() {
  local key="$1" fallback="$2" val="" f
  for f in "$ROOT/deploy/golden.env" "${SRX_PRIMARY_ROOT:-$ROOT}/deploy/site.env"; do
    [ -f "$f" ] || continue
    local found
    found="$(sed -n "s/^${key}=//p" "$f" | tail -n1)"
    [ -z "$found" ] || val="$found"
  done
  printf '%s' "${val:-$fallback}"
}
BASE_URL="${O3_SPA_URL:-$(_cfg_val SERVER_SCHEME https)://$(_cfg_val O3_HOSTNAME sekmet-clinical.example.org)}"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

curl -fsS "$BASE_URL/importmap.json" -o "$tmp/importmap.json"
curl -fsS "$BASE_URL/routes.registry.json" -o "$tmp/routes.json"
jq empty "$tmp/importmap.json" "$tmp/routes.json"

expected="$(jq '.frontendModules | length' "$ROOT/platform/openmrs-distro-referenceapplication/frontend/spa-assemble-config.json")"
actual="$(jq '.imports | length' "$tmp/importmap.json")"
[ "$actual" = "$expected" ] || {
  echo "O3_ENABLED_SURFACE=FAIL source=$expected runtime=$actual" >&2
  exit 1
}

failed=0
while IFS=$'\t' read -r module asset; do
  case "$asset" in
    ./*) url="$BASE_URL/${asset#./}" ;;
    /*) url="${BASE_URL%/}$asset" ;;
    http://*|https://*) url="$asset" ;;
    *) echo "O3_MODULE=FAIL module=$module invalid-url=$asset" >&2; failed=1; continue ;;
  esac
  if curl -fsS --max-time 30 -o /dev/null "$url"; then
    echo "O3_MODULE=PASS module=$module"
  else
    echo "O3_MODULE=FAIL module=$module url=$url" >&2
    failed=1
  fi
done < <(jq -r '.imports | to_entries[] | [.key,.value] | @tsv' "$tmp/importmap.json")

[ "$failed" -eq 0 ] || exit 1
echo "O3_ENABLED_SURFACE=PASS modules=$actual"
