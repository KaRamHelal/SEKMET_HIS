#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "$0")/.." && pwd)"
fixture="$(mktemp -d)"
trap 'rm -rf -- "$fixture"' EXIT

fixture_repo="$fixture/repo"
fixture_cache="$fixture/cache"
mkdir -p "$fixture_repo/tools/turbo-bin"
printf '%s\n' '{"tasks":{}}' > "$fixture_repo/turbo.json"
printf '%s\n' '// disabled tests' > "$fixture_repo/tools/check-disabled-tests.mjs"
printf '%s\n' '// nesting' > "$fixture_repo/tools/check-nesting-path-assumptions.mjs"
printf '%s\n' '// workspaces' > "$fixture_repo/tools/check-workspaces.mjs"
printf '%s\n' '// pack' > "$fixture_repo/tools/pack-frontend-modules.mjs"
printf '%s\n' '#!/bin/sh' > "$fixture_repo/tools/run-frontend-test-gates.sh"
printf '%s\n' '#!/bin/sh' > "$fixture_repo/tools/run-frontend-test-inventory.sh"
printf '%s\n' '// test runner' > "$fixture_repo/tools/run-frontend-tests.mjs"
printf '%s\n' '// cli' > "$fixture_repo/tools/run-openmrs-cli.mjs"
printf '%s\n' '#!/bin/sh' > "$fixture_repo/tools/test-frontend-task-cache-scope.sh"
printf '%s\n' '#!/bin/sh' > "$fixture_repo/tools/turbo-bin/yarn"

first="$(SRX_BUILD_CACHE_ROOT="$fixture_cache" bash "$repo_root/tools/refresh-frontend-build-context.sh" "$fixture_repo")"
second="$(SRX_BUILD_CACHE_ROOT="$fixture_cache" bash "$repo_root/tools/refresh-frontend-build-context.sh" "$fixture_repo")"
test "$first" = "$second"
test "$(find "$first" -type f | wc -l)" -eq 11
test -x "$first/tools/run-frontend-test-gates.sh"
test -x "$first/tools/test-frontend-task-cache-scope.sh"
test -x "$first/tools/turbo-bin/yarn"

printf '%s\n' '{"tasks":{"build":{}}}' > "$fixture_repo/turbo.json"
changed="$(SRX_BUILD_CACHE_ROOT="$fixture_cache" bash "$repo_root/tools/refresh-frontend-build-context.sh" "$fixture_repo")"
test "$first" != "$changed"

printf '%s\n' 'frontend build context fixtures passed'
