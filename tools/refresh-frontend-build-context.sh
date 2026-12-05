#!/usr/bin/env bash
# Materialize the small root-level tooling needed by the O3 source build.
set -euo pipefail

repo_root="${1:-$(cd "$(dirname "$0")/.." && pwd)}"
cache_root="${SRX_BUILD_CACHE_ROOT:-/var/tmp/srx-his-build-cache-${UID}}/frontend-build"
mkdir -p "$cache_root"
stage="$(mktemp -d "$cache_root/.new.XXXXXX")"
trap 'rm -rf -- "$stage"' EXIT

copy_file() {
  local source="$1" mode="${2:-0644}" relative="${1#"$repo_root"/}"
  install -D -m "$mode" "$source" "$stage/$relative"
}

copy_file "$repo_root/turbo.json"
copy_file "$repo_root/tools/check-disabled-tests.mjs"
copy_file "$repo_root/tools/check-nesting-path-assumptions.mjs"
copy_file "$repo_root/tools/check-workspaces.mjs"
copy_file "$repo_root/tools/pack-frontend-modules.mjs"
copy_file "$repo_root/tools/run-frontend-test-gates.sh" 0755
copy_file "$repo_root/tools/run-frontend-test-inventory.sh" 0755
copy_file "$repo_root/tools/run-frontend-tests.mjs"
copy_file "$repo_root/tools/run-openmrs-cli.mjs"
copy_file "$repo_root/tools/test-frontend-task-cache-scope.sh" 0755
copy_file "$repo_root/tools/turbo-bin/yarn" 0755

digest="$(tar -C "$stage" --sort=name --mtime=@0 --owner=0 --group=0 \
  --numeric-owner -cf - . | sha256sum | cut -d' ' -f1)"
context="$cache_root/$digest"
[ -d "$context" ] || mv "$stage" "$context"
touch "$context"

trap - EXIT
rm -rf -- "$stage"
printf '%s\n' "$context"
