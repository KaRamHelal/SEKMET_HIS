#!/usr/bin/env bash
# VPS-only BuildKit fixture: failed work survives, and release stamping does not
# invalidate the compile step. Exports no image.
set -euo pipefail

builder="${BUILDX_BUILDER:-srx-his}"
repo_root="$(cd "$(dirname "$0")/.." && pwd)"
fixture="$(mktemp -d)"
trap 'rm -rf -- "$fixture"' EXIT
cache_id="srx-his-maven-work-fixture-$$"
cp "$repo_root/tools/fixtures/maven-work-cache.Dockerfile" "$fixture/Dockerfile"

# The artifact reactor already skips test execution. Maven Archetype's
# integration-test goal uses its own skip property, so require the production
# artifact build to express the same policy instead of invoking generated
# wrapper projects during image assembly.
maven_dockerfile="$repo_root/deploy/build/maven-artifacts.Dockerfile"
grep -Fq "package) srx_test_flags='-DskipTests'" "$maven_dockerfile"
grep -Fq '$srx_test_flags -Darchetype.test.skip=true' "$maven_dockerfile"
grep -Fq "run) echo 'ERROR: Maven test mode runs through deploy/srx-compose.sh outside BuildKit'" "$maven_dockerfile"
grep -Fq 'FROM maven-test-toolchain AS reactor' "$maven_dockerfile"
grep -Fq -- '--target maven-test-toolchain' "$repo_root/deploy/srx-compose.sh"
grep -Fq -- '--volume "$REPO_ROOT:$REPO_ROOT"' "$repo_root/deploy/srx-compose.sh"

# frontend-maven-plugin installs a module-local node binary, npm launcher and
# npm package tree under node/. Preserving only nested node_modules/ lets rsync
# delete node/npm; the plugin then sees the npm package and skips reinstalling
# the missing launcher. Exercise the exact synchronization exclusions here.
mkdir -p "$fixture/sync-input/module" \
  "$fixture/sync-work/module/node/node_modules/npm"
printf 'current source\n' > "$fixture/sync-input/module/source.txt"
printf '#!/bin/sh\n' > "$fixture/sync-work/module/node/node"
printf '#!/bin/sh\n' > "$fixture/sync-work/module/node/npm"
printf '{"version":"7.6.2"}\n' \
  > "$fixture/sync-work/module/node/node_modules/npm/package.json"
chmod +x "$fixture/sync-work/module/node/node" "$fixture/sync-work/module/node/npm"
rsync -rlpgoD --checksum --delete \
  --exclude='target/' --exclude='node_modules/' --exclude='node/' \
  "$fixture/sync-input/" "$fixture/sync-work/"
test -x "$fixture/sync-work/module/node/node"
test -x "$fixture/sync-work/module/node/npm"
test -f "$fixture/sync-work/module/node/node_modules/npm/package.json"
test "$(cat "$fixture/sync-work/module/source.txt")" = "current source"

# frontend-maven-plugin 1.0 puts its pinned Node directory on PATH and invokes
# npm-cli.js itself, but does not install a sibling npm shell launcher. Keep the
# legacy OCL OWA on the plugin-owned Node and npm package rather than resolving
# a host npm or assuming a launcher that the pinned plugin does not create.
python3 - "$repo_root/platform/openmrs-module-openconceptlab/owa/package.json" <<'PY'
import json
import sys

scripts = json.load(open(sys.argv[1], encoding="utf-8"))["scripts"]
launcher = "node node/node_modules/npm/bin/npm-cli.js run"
for name in ("build", "build:dev", "build:prod"):
    if "npm run" in scripts[name] or "./node/npm" in scripts[name]:
        raise SystemExit(f"{name} assumes an unpinned or nonexistent npm launcher")
    if launcher not in scripts[name]:
        raise SystemExit(f"{name} bypasses the plugin-owned Node/npm toolchain")
PY

printf 'FAIL\n' > "$fixture/input.txt"
set +e
docker buildx build --builder "$builder" --progress=plain \
  --build-arg CACHE_ID="$cache_id" \
  --build-arg INPUT_REVISION=first --build-arg RELEASE_REVISION=one \
  --output=type=cacheonly "$fixture" > "$fixture/first.log" 2>&1
first_rc=$?
set -e
test "$first_rc" -ne 0
grep -q 'SRX_WORK_CACHE_COLD' "$fixture/first.log"

printf 'PASS\n' > "$fixture/input.txt"
docker buildx build --builder "$builder" --progress=plain \
  --build-arg CACHE_ID="$cache_id" \
  --build-arg INPUT_REVISION=second --build-arg RELEASE_REVISION=two \
  --output=type=cacheonly "$fixture" > "$fixture/second.log" 2>&1
grep -q 'SRX_WORK_CACHE_REUSED' "$fixture/second.log"

docker buildx build --builder "$builder" --progress=plain \
  --build-arg CACHE_ID="$cache_id" \
  --build-arg INPUT_REVISION=second --build-arg RELEASE_REVISION=three \
  --output=type=cacheonly "$fixture" > "$fixture/third.log" 2>&1
grep -A2 'SRX_WORK_CACHE_' "$fixture/third.log" | grep -q CACHED

echo "Maven work-cache BuildKit fixtures passed"
