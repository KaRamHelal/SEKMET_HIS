#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "$0")/.." && pwd)"
fixture="$(mktemp -d)"
trap 'rm -rf -- "$fixture"' EXIT

git -C "$fixture" init -q
git -C "$fixture" config user.email fixture@example.invalid
git -C "$fixture" config user.name fixture
mkdir -p "$fixture/platform/module/src/main/java" \
  "$fixture/platform/openmrs-core/src/main/java" "$fixture/frontend-o3/app" \
  "$fixture/platform/openmrs-distro-referenceapplication/frontend/src/main/assembly" \
  "$fixture/platform/openmrs-distro-referenceapplication/gateway" \
  "$fixture/analytics/ozone-flink-jobs/src/main/java" \
  "$fixture/analytics/apache-superset" "$fixture/analytics/superset-sso/patches" \
  "$fixture/scratch-notes" "$fixture/deploy/build" "$fixture/tools" \
  "$fixture/vendor-reference"
printf '<project/>\n' > "$fixture/pom.xml"
printf 'class A {}\n' > "$fixture/platform/module/src/main/java/A.java"
printf 'class Core {}\n' > "$fixture/platform/openmrs-core/src/main/java/Core.java"
printf '#!/bin/sh\n' > "$fixture/platform/openmrs-core/startup.sh"
printf 'runtime\n' > "$fixture/platform/openmrs-core/Dockerfile.runtime"
printf 'frontend\n' > "$fixture/frontend-o3/app/index.ts"
printf '<project/>\n' > "$fixture/platform/openmrs-distro-referenceapplication/pom.xml"
printf '<project/>\n' > "$fixture/platform/openmrs-distro-referenceapplication/frontend/pom.xml"
printf '<assembly/>\n' > "$fixture/platform/openmrs-distro-referenceapplication/frontend/src/main/assembly/assembly.xml"
printf '{"frontendModules":[]}\n' > "$fixture/platform/openmrs-distro-referenceapplication/frontend/spa-assemble-config.json"
printf 'frontend image\n' > "$fixture/platform/openmrs-distro-referenceapplication/frontend/Dockerfile"
printf 'frontend runtime\n' > "$fixture/platform/openmrs-distro-referenceapplication/frontend/startup.sh"
printf 'gateway runtime\n' > "$fixture/platform/openmrs-distro-referenceapplication/gateway/Dockerfile"
printf 'class Analytics {}\n' > "$fixture/analytics/ozone-flink-jobs/src/main/java/Analytics.java"
printf 'superset core\n' > "$fixture/analytics/apache-superset/app.py"
printf 'superset patch\n' > "$fixture/analytics/superset-sso/patches/0001.patch"
printf 'checkpoint\n' > "$fixture/scratch-notes/checkpoint.md"
printf 'reference only\n' > "$fixture/vendor-reference/example.txt"
printf '{"assemblies":{}}\n' > "$fixture/deploy/application-component-lock.json"
printf 'dockerfile\n' > "$fixture/deploy/build/maven-artifacts.Dockerfile"
printf '#!/bin/sh\n# reconcile\n' > "$fixture/deploy/keycloak-db-reconcile.sh"
printf 'collector\n' > "$fixture/tools/collect-runtime-artifacts.sh"
cp "$repo_root/tools/maven-input-paths.sh" "$fixture/tools/maven-input-paths.sh"
cp "$repo_root/tools/export-maven-build-context.sh" "$fixture/tools/export-maven-build-context.sh"
git -C "$fixture" add .
git -C "$fixture" commit -qm initial

first="$(bash "$repo_root/tools/maven-input-revision.sh" "$fixture")"
printf 'changed frontend\n' > "$fixture/frontend-o3/app/index.ts"
printf 'changed superset core\n' > "$fixture/analytics/apache-superset/app.py"
printf 'changed superset patch\n' > "$fixture/analytics/superset-sso/patches/0001.patch"
printf 'changed checkpoint\n' > "$fixture/scratch-notes/checkpoint.md"
printf '#!/bin/sh\n# runtime-only change\n' > "$fixture/platform/openmrs-core/startup.sh"
printf 'runtime-only change\n' > "$fixture/platform/openmrs-core/Dockerfile.runtime"
printf 'changed frontend image\n' > "$fixture/platform/openmrs-distro-referenceapplication/frontend/Dockerfile"
printf 'changed frontend runtime\n' > "$fixture/platform/openmrs-distro-referenceapplication/frontend/startup.sh"
printf 'changed gateway runtime\n' > "$fixture/platform/openmrs-distro-referenceapplication/gateway/Dockerfile"
git -C "$fixture" add .
unrelated="$(bash "$repo_root/tools/maven-input-revision.sh" "$fixture")"
test "$first" = "$unrelated"

printf '{"frontendModules":["@openmrs/esm-home-app"]}\n' > "$fixture/platform/openmrs-distro-referenceapplication/frontend/spa-assemble-config.json"
git -C "$fixture" add .
frontend_assembly_changed="$(bash "$repo_root/tools/maven-input-revision.sh" "$fixture")"
test "$first" != "$frontend_assembly_changed"
printf '{"frontendModules":[]}\n' > "$fixture/platform/openmrs-distro-referenceapplication/frontend/spa-assemble-config.json"
git -C "$fixture" add .
frontend_assembly_restored="$(bash "$repo_root/tools/maven-input-revision.sh" "$fixture")"
test "$first" = "$frontend_assembly_restored"

printf '{"assemblies":{"openmrsOmods":[]}}\n' > "$fixture/deploy/application-component-lock.json"
git -C "$fixture" add .
component_lock_changed="$(bash "$repo_root/tools/maven-input-revision.sh" "$fixture")"
test "$first" != "$component_lock_changed"
printf '{"assemblies":{}}\n' > "$fixture/deploy/application-component-lock.json"
git -C "$fixture" add .
component_lock_restored="$(bash "$repo_root/tools/maven-input-revision.sh" "$fixture")"
test "$first" = "$component_lock_restored"

printf '#!/bin/sh\n# changed reconcile\n' > "$fixture/deploy/keycloak-db-reconcile.sh"
git -C "$fixture" add .
runtime_changed="$(bash "$repo_root/tools/maven-input-revision.sh" "$fixture")"
test "$first" != "$runtime_changed"
printf '#!/bin/sh\n# reconcile\n' > "$fixture/deploy/keycloak-db-reconcile.sh"
git -C "$fixture" add .
runtime_restored="$(bash "$repo_root/tools/maven-input-revision.sh" "$fixture")"
test "$first" = "$runtime_restored"

printf 'class B {}\n' > "$fixture/platform/module/src/main/java/A.java"
git -C "$fixture" add .
changed="$(bash "$repo_root/tools/maven-input-revision.sh" "$fixture")"
test "$first" != "$changed"

printf 'class ChangedCore {}\n' > "$fixture/platform/openmrs-core/src/main/java/Core.java"
git -C "$fixture" add .
core_changed="$(bash "$repo_root/tools/maven-input-revision.sh" "$fixture")"
test "$changed" != "$core_changed"

printf 'class A {}\n' > "$fixture/platform/module/src/main/java/A.java"
printf 'class ChangedAnalytics {}\n' > "$fixture/analytics/ozone-flink-jobs/src/main/java/Analytics.java"
git -C "$fixture" add .
analytics_changed="$(bash "$repo_root/tools/maven-input-revision.sh" "$fixture")"
test "$first" != "$analytics_changed"

context="$fixture-context"
ENABLE_ORTHANC=false \
  bash "$repo_root/tools/export-maven-build-context.sh" "$fixture" "$context" "$analytics_changed"
test "$(cat "$context/.srx-maven-input-revision")" = "$analytics_changed"
test -f "$context/platform/module/src/main/java/A.java"
test -f "$context/analytics/ozone-flink-jobs/src/main/java/Analytics.java"
test -f "$context/deploy/application-component-lock.json"
test -f "$context/deploy/keycloak-db-reconcile.sh"
test ! -e "$context/frontend-o3/app/index.ts"
test ! -e "$context/scratch-notes/checkpoint.md"
test ! -e "$context/vendor-reference/example.txt"
test ! -e "$context/platform/openmrs-core/startup.sh"
test -f "$context/platform/openmrs-distro-referenceapplication/frontend/pom.xml"
test -f "$context/platform/openmrs-distro-referenceapplication/frontend/src/main/assembly/assembly.xml"
test -f "$context/platform/openmrs-distro-referenceapplication/frontend/spa-assemble-config.json"
test ! -e "$context/platform/openmrs-distro-referenceapplication/frontend/Dockerfile"
test ! -e "$context/platform/openmrs-distro-referenceapplication/frontend/startup.sh"
test ! -e "$context/platform/openmrs-distro-referenceapplication/gateway/Dockerfile"

reused="$(ENABLE_ORTHANC=false \
  bash "$repo_root/tools/export-maven-build-context.sh" "$fixture" "$context" "$analytics_changed")"
case "$reused" in MAVEN_CONTEXT=REUSED*) ;; *) exit 1 ;; esac

echo "MAVEN_INPUT_BOUNDARY_FIXTURES=PASS context_matches_revision=true"
