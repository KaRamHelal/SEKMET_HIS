#!/usr/bin/env bash
# Materialize only Yarn dependency metadata as a content-addressed BuildKit
# context. Source/rebranding edits therefore do not invalidate `yarn install`.
set -euo pipefail

REPO_ROOT="${1:-$(cd "$(dirname "$0")/.." && pwd)}"
CACHE_ROOT="${SRX_BUILD_CACHE_ROOT:-/var/tmp/srx-his-build-cache-${UID}}/frontend-deps"
mkdir -p "$CACHE_ROOT"
stage="$(mktemp -d "$CACHE_ROOT/.new.XXXXXX")"
trap 'rm -rf -- "$stage"' EXIT

copy_file() {
  local source="$1" relative="${1#"$REPO_ROOT"/}"
  install -D -m 0644 "$source" "$stage/$relative"
}

copy_file "$REPO_ROOT/package.json"
copy_file "$REPO_ROOT/yarn.lock"
copy_file "$REPO_ROOT/.yarnrc.yml"
for source in "$REPO_ROOT"/.yarn/releases/*; do
  [ -f "$source" ] && copy_file "$source"
done

shopt -s nullglob
for source in \
  "$REPO_ROOT"/frontend-o3/*/package.json \
  "$REPO_ROOT"/frontend-o3/openmrs-esm-admin-tools/packages/*/package.json \
  "$REPO_ROOT"/frontend-o3/openmrs-esm-core/packages/apps/*/package.json \
  "$REPO_ROOT"/frontend-o3/openmrs-esm-core/packages/framework/*/package.json \
  "$REPO_ROOT"/frontend-o3/openmrs-esm-core/packages/shell/*/package.json \
  "$REPO_ROOT"/frontend-o3/openmrs-esm-core/packages/tooling/*/package.json \
  "$REPO_ROOT"/frontend-o3/openmrs-esm-patient-chart/packages/*/package.json \
  "$REPO_ROOT"/frontend-o3/openmrs-esm-patient-management/packages/*/package.json; do
  copy_file "$source"
done

digest="$(tar -C "$stage" --sort=name --mtime=@0 --owner=0 --group=0 \
  --numeric-owner -cf - . | sha256sum | cut -d' ' -f1)"
context="$CACHE_ROOT/$digest"
if [ ! -d "$context" ]; then
  mv "$stage" "$context"
fi
# Reuse is activity: retention uses mtime so the live content address survives.
touch "$context"

trap - EXIT
rm -rf -- "$stage"
printf '%s\n' "$context"
