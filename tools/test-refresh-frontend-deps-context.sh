#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
fixture="$(mktemp -d)"
trap 'rm -rf -- "$fixture"' EXIT

fixture_repo="$fixture/repo"
fixture_cache="$fixture/cache"
mkdir -p \
  "$fixture_repo/.yarn/releases" \
  "$fixture_repo/frontend-o3/example/src"

printf '%s\n' '{"private":true,"workspaces":["frontend-o3/*"]}' > "$fixture_repo/package.json"
printf '%s\n' '# fixture lock' > "$fixture_repo/yarn.lock"
printf '%s\n' 'yarnPath: .yarn/releases/yarn.cjs' > "$fixture_repo/.yarnrc.yml"
printf '%s\n' '// fixture yarn release' > "$fixture_repo/.yarn/releases/yarn.cjs"
printf '%s\n' '{"name":"example","version":"1.0.0"}' > "$fixture_repo/frontend-o3/example/package.json"
printf '%s\n' 'export const sourceOnly = true;' > "$fixture_repo/frontend-o3/example/src/index.ts"

first="$(SRX_BUILD_CACHE_ROOT="$fixture_cache" "$REPO_ROOT/tools/refresh-frontend-deps-context.sh" "$fixture_repo")"
second="$(SRX_BUILD_CACHE_ROOT="$fixture_cache" "$REPO_ROOT/tools/refresh-frontend-deps-context.sh" "$fixture_repo")"
test "$first" = "$second"
test ! -e "$first/frontend-o3/example/src/index.ts"

printf '%s\n' 'export const sourceOnly = false;' > "$fixture_repo/frontend-o3/example/src/index.ts"
source_change="$(SRX_BUILD_CACHE_ROOT="$fixture_cache" "$REPO_ROOT/tools/refresh-frontend-deps-context.sh" "$fixture_repo")"
test "$first" = "$source_change"

printf '%s\n' '{"name":"example","version":"1.0.1"}' > "$fixture_repo/frontend-o3/example/package.json"
manifest_change="$(SRX_BUILD_CACHE_ROOT="$fixture_cache" "$REPO_ROOT/tools/refresh-frontend-deps-context.sh" "$fixture_repo")"
test "$first" != "$manifest_change"
test "$(find "$manifest_change" -type f | wc -l)" -eq 5

printf '%s\n' 'frontend dependency context fixtures passed'
