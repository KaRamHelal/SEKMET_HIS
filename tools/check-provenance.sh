#!/usr/bin/env bash
#
# Provenance sweep: for every service the deployment defines, answer the same
# questions, and answer them from the ARTIFACTS rather than from intentions in the
# source tree.
#
# WHY THIS EXISTS
# ---------------
# Provenance leaks were being found one at a time, each surfaced by a build failure
# or a direct question rather than by a sweep:
#
#   - the frontend assembled 45 modules from the npm registry
#   - @openmrs/esm-framework, esm-styleguide and esm-form-engine-lib resolved to
#     published npm prereleases, shadowing the workspace source
#   - the openmrs CLI resolved to a published prerelease
#   - senaite git-cloned four repos we had already imported
#   - odoo wget'd its application core from github.com
#   - eip-client's image predated the only file its Dockerfile copies, so it could
#     not have been built from it
#
# Every one of those passed a green build. The common mistake was asking "does the
# source say it builds from source?" instead of "does the running artifact actually
# contain our code?". This script asks the second question, for every service, every
# time.
#
# Usage:  tools/check-provenance.sh
# Exit:   non-zero if any service fails a check.
#
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"
PROVENANCE_TMP="$(mktemp -d)"
trap 'find "$PROVENANCE_TMP" -xdev -depth -delete' EXIT

FAIL=0
note() { printf '   \033[33m%-8s\033[0m %s\n' "NOTE" "$*"; }
ok()   { printf '   \033[32m%-8s\033[0m %s\n' "PASS" "$*"; }
bad()  { printf '   \033[31m%-8s\033[0m %s\n' "FAIL" "$*"; FAIL=$((FAIL+1)); }

# A release can safely reuse an unchanged component from an older source
# revision. The central manifest therefore owns an input digest, exact image ID
# and original source revision for each component; a single release-wide label
# would reject valid reuse and conceal the real origin.
echo
echo "== active per-component release provenance"

STATE_ROOT="${SRX_STATE_ROOT:-/opt/srx-his-state}"
LIVE_STACK="$STATE_ROOT/live-stack.json"
manifest=""
if [ ! -f "$LIVE_STACK" ]; then
  bad "no central live-stack receipt at $LIVE_STACK"
else
  SRX_RELEASE_TAG="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["activeRelease"])' "$LIVE_STACK")"
  manifest="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["manifestPath"])' "$LIVE_STACK")"
  while IFS='|' read -r name image image_id origin_revision; do
    actual_id="$(docker image inspect --format '{{.Id}}' "$image" 2>/dev/null || true)"
    revision="$(docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$image" 2>/dev/null || true)"
    if [ "$actual_id" != "$image_id" ]; then
      bad "$name image ID drift: receipt=$image_id actual=$actual_id"
    elif [ "$revision" != "$origin_revision" ]; then
      bad "$name origin drift: receipt=$origin_revision label=$revision"
    else
      ok "$name id=${image_id#sha256:} origin=$origin_revision"
    fi
  done < <(python3 - "$manifest" <<'PY'
import json, sys
manifest = json.load(open(sys.argv[1], encoding="utf-8"))
for name, unit in sorted(manifest["buildUnits"].items()):
    print("|".join((name, unit["image"], unit["imageId"], unit["originRevision"])))
PY
  )
fi

# ---------------------------------------------------------------------------
# 1. Build-time network fetches in every Dockerfile we build.
#
# A Dockerfile that pulls source over the network at build time is not building
# from our tree, whether or not the ref is pinned. Pinning makes it reproducible;
# it does not make it ours.
# ---------------------------------------------------------------------------
echo
echo "== build-time network fetches in our Dockerfiles"

mapfile -t DOCKERFILES < <(
  git grep -l -E '^\s*(FROM|RUN|COPY|ADD)' -- \
    ':(glob)**/Dockerfile' \
    ':(glob,exclude)erp/odoo-core/**' \
    ':(glob,exclude)frontend-o3/**' \
    ':(glob,exclude)**/node_modules/**' \
    ':(glob,exclude)**/target/**' \
    | sort -u
)

for df in "${DOCKERFILES[@]}"; do
  # Only Dockerfiles that some compose service actually builds are in scope.
  ctx="$(dirname "${df#./}")"
  grep -rq "context: .*${ctx##*/}" deploy/compose/ 2>/dev/null || continue

  # An annotation normally sits on the lines ABOVE the fetch it explains, not on the
  # fetch itself - a Dockerfile with the rationale crammed onto the wget line would be
  # unreadable. So a hit is suppressed when any of the 8 preceding lines is a comment
  # marking it deliberate infrastructure. Checking only the matched line, as this did
  # first, made every annotation useless.
  hits=""
  while IFS= read -r hit; do
    [ -n "$hit" ] || continue
    ln="${hit%%:*}"
    start=$(( ln > 8 ? ln - 8 : 1 ))
    if sed -n "${start},$((ln-1))p" "$df" 2>/dev/null \
         | grep -qE '^\s*#.*(deliberate|infrastructure)'; then
      continue
    fi
    hits="${hits}${hit}"$'\n'
  done < <(grep -nE '(wget|curl)[^|]*https?://|git clone|pip install .*https?://|npm (i|install) .*https?://' "$df" 2>/dev/null \
             | grep -vE '^[0-9]+:\s*#' || true)
  hits="${hits%$'\n'}"
  if [ -n "$hits" ]; then
    bad "$df fetches over the network at build time:"
    printf '%s\n' "$hits" | sed 's/^/              /' | cut -c1-150
  else
    ok "$df - no build-time source fetch"
  fi
done

# ---------------------------------------------------------------------------
# 1b. Build-time network fetches outside Dockerfiles.
#
# The distro build executes Maven/Ant configuration before any image exists. Two
# application-source downloads lived there and were invisible to the Dockerfile-only
# sweep: imported exec-maven-plugin and Ant download patterns
# standard-config. Scan executable XML constructs, not ordinary project/repository URLs.
# ---------------------------------------------------------------------------
echo
echo "== build-time network fetches in Maven/Ant configuration"

mapfile -t XML_BUILD_FILES < <(
  git grep -l -E \
    '<argument>[[:space:]]*https?://|<get[^>]+src="https?://|<artifactId>download-maven-plugin</artifactId>' \
    -- ':(glob)**/pom.xml' ':(glob)**/assembly*.xml' \
    ':(glob,exclude)**/node_modules/**' \
    ':(glob,exclude)**/target/**' \
    | sort -u
)

for build_file in "${XML_BUILD_FILES[@]}"; do
  hits=""
  while IFS= read -r hit; do
    [ -n "$hit" ] || continue
    ln="${hit%%:*}"
    start=$(( ln > 8 ? ln - 8 : 1 ))
    if sed -n "${start},$((ln-1))p" "$build_file" 2>/dev/null \
         | grep -qiE '(deliberate|infrastructure)'; then
      continue
    fi
    hits="${hits}${hit}"$'\n'
  done < <(grep -nE \
    '<argument>[[:space:]]*https?://|<get[^>]+src="https?://|<artifactId>download-maven-plugin</artifactId>' \
    "$build_file" 2>/dev/null || true)
  hits="${hits%$'\n'}"
  if [ -n "$hits" ]; then
    bad "$build_file fetches application input over the network at build time:"
    printf '%s\n' "$hits" | sed 's/^/              /' | cut -c1-180
  else
    ok "$build_file - network fetches are explicitly infrastructure"
  fi
done

# ---------------------------------------------------------------------------
# 2. Image staleness and runtime identity.
#
# Build freshness is determined by the content digest in the release manifest,
# never by filesystem mtimes. Only runtime image identity remains here.
# ---------------------------------------------------------------------------
echo
echo "== locally built and running images"

# Render and enumerate the Compose model once. Re-rendering all 26 files for
# every service made this read-only gate take about a minute on an otherwise
# ready deployment.
CFG_JSON="$PROVENANCE_TMP/compose-config.json"
declare -A CONTAINER_BY_SERVICE=()
if ! bash deploy/srx-compose.sh config --format json >"$CFG_JSON" 2>/dev/null \
    || [ ! -s "$CFG_JSON" ]; then
  bad "could not render compose config; skipping image checks"
else
  python3 - "$CFG_JSON" <<'PY' > "$PROVENANCE_TMP/services.txt" 2>/dev/null
import json, sys
cfg = json.load(open(sys.argv[1], encoding="utf-8"))
for name, spec in sorted(cfg.get("services", {}).items()):
    build = spec.get("build")
    image = spec.get("image")
    if isinstance(build, dict) and image and build.get("context"):
        print(f"{name}\t{image}\t{build['context']}")
PY

  COMPOSE_PROJECT="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["name"])' "$CFG_JSON")"
  while IFS=$'\t' read -r service container_id; do
    [ -n "$service" ] && [ -n "$container_id" ] || continue
    # `docker ps` is newest-first. Preserve the current container if stale
    # historical containers happen to coexist during a failed recreation.
    [ -n "${CONTAINER_BY_SERVICE[$service]:-}" ] \
      || CONTAINER_BY_SERVICE["$service"]="$container_id"
  done < <(docker ps -a \
    --filter "label=com.docker.compose.project=$COMPOSE_PROJECT" \
    --format '{{.Label "com.docker.compose.service"}}\t{{.ID}}')

  while IFS=$'\t' read -r svc image ctx; do
    [ -n "$svc" ] || continue
    if ! docker image inspect "$image" >/dev/null 2>&1; then
      bad "$svc: image $image not present locally - nothing has been built"
      continue
    fi

    cid="${CONTAINER_BY_SERVICE[$svc]:-}"
    if [ -z "$cid" ]; then
      bad "$svc: no container exists - built tag is not runtime provenance"
      continue
    fi
    running_image="$(docker inspect "$cid" --format '{{.Image}}' 2>/dev/null || true)"
    tagged_image="$(docker image inspect "$image" --format '{{.Id}}' 2>/dev/null || true)"
    if [ -z "$running_image" ] || [ -z "$tagged_image" ]; then
      bad "$svc: could not compare running container image with $image"
    elif [ "$running_image" != "$tagged_image" ]; then
      bad "$svc: running container uses ${running_image#sha256:}, but current tag uses ${tagged_image#sha256:}"
    else
      ok "$svc: running container matches the current built image"
    fi
  done < "$PROVENANCE_TMP/services.txt"
fi

echo
echo "== exact OpenMRS release artifact lineage"
expected_openmrs_modules=""
if [ -n "$manifest" ] && [ -f "$manifest" ]; then
  expected_openmrs_modules="$(python3 - "$manifest" <<'PY'
import json, sys
manifest = json.load(open(sys.argv[1], encoding="utf-8"))
print(manifest.get("distroPath", "") + "/binaries/openmrs/modules")
PY
  )"
fi
openmrs_container="${CONTAINER_BY_SERVICE[openmrs]:-}"
actual_openmrs_modules="$PROVENANCE_TMP/openmrs-image-modules"
if [ -z "$expected_openmrs_modules" ] || [ ! -d "$expected_openmrs_modules" ]; then
  bad "exact release OpenMRS module directory is absent: $expected_openmrs_modules"
elif [ -z "$openmrs_container" ]; then
  bad "OpenMRS container is absent; cannot compare baked release artifacts"
elif ! mkdir -p "$actual_openmrs_modules" \
    || ! docker cp \
      "$openmrs_container:/openmrs/distribution/openmrs_modules/." \
      "$actual_openmrs_modules" >/dev/null 2>&1; then
  bad "could not read the baked OpenMRS module set from the running container"
else
  archive_comparison=""
  if archive_comparison="$(python3 tools/maven-cache-lineage.py \
      compare-archives "$expected_openmrs_modules" \
      --actual "$actual_openmrs_modules" --pattern '*.omod' 2>&1)"; then
    ok "$archive_comparison"
  else
    bad "running OpenMRS image does not contain the exact release OMOD behavior"
    printf '%s\n' "$archive_comparison" | sed 's/^/              /'
  fi
fi

# Bake-built services such as OpenMRS and the four EIP containers deliberately
# have no Compose build stanza, so the build-context loop above cannot discover
# them. Check every rendered srx-his runtime image against its promoted tag.
echo
echo "== running containers vs promoted local image IDs"
if [ ! -s "$CFG_JSON" ] || [ -z "${SRX_RELEASE_TAG:-}" ]; then
  bad "cannot resolve promoted local runtime images"
else
  python3 - "$CFG_JSON" <<'PY' > "$PROVENANCE_TMP/local-runtime.txt" 2>/dev/null
import json, sys
config = json.load(open(sys.argv[1], encoding="utf-8"))
for service, spec in sorted(config.get("services", {}).items()):
    image = spec.get("image", "")
    if image.startswith("srx-his/"):
        print(f"{service}\t{image}")
PY
  if [ ! -s "$PROVENANCE_TMP/local-runtime.txt" ]; then
    bad "rendered config contains no local runtime images"
  else
    while IFS=$'\t' read -r svc image; do
      cid="${CONTAINER_BY_SERVICE[$svc]:-}"
      if [ -z "$cid" ]; then
        bad "$svc: no container exists for $image"
        continue
      fi
      running_image="$(docker inspect "$cid" --format '{{.Image}}' 2>/dev/null || true)"
      promoted_image="$(docker image inspect "$image" --format '{{.Id}}' 2>/dev/null || true)"
      if [ -n "$running_image" ] && [ "$running_image" = "$promoted_image" ]; then
        ok "$svc: running promoted $image"
      else
        bad "$svc: running image does not match promoted $image"
      fi
    done < "$PROVENANCE_TMP/local-runtime.txt"
  fi
fi

# ---------------------------------------------------------------------------
# 3. Upstream base images must be pinned. A floating tag is not reproducible even
#    though it is legitimately infrastructure.
# ---------------------------------------------------------------------------
echo
echo "== upstream images: floating tags"

# The active release manifest is the local-image authority for both Compose and
# Bake executors. Compose build stanzas alone omit reactor, EIP, SENAITE and
# Analytics units and would misclassify their srx-his release tags as upstream.
OURS="$({
  cut -f2 "$PROVENANCE_TMP/services.txt" 2>/dev/null || true
  if [ -n "$manifest" ] && [ -f "$manifest" ]; then
    python3 - "$manifest" <<'PY'
import json, sys
value = json.load(open(sys.argv[1], encoding="utf-8"))
for unit in value.get("buildUnits", {}).values():
    print(unit["image"])
PY
  fi
} | sort -u)"

while read -r img; do
  if printf '%s\n' "$OURS" | grep -qxF "$img"; then
    ok "$img (built here, not an upstream pin)"
    continue
  fi
  case "$img" in
    *@sha256:*) ok "$img (digest-pinned)" ;;
    *:latest|*[!:])
      case "$img" in
        *:latest) bad "$img uses a floating :latest tag" ;;
        *:*)      bad "$img is tag-pinned but not digest-pinned" ;;
        *)        bad "$img has no tag at all (implicitly :latest)" ;;
      esac ;;
  esac
done < <(python3 - "$CFG_JSON" <<'PY'
import json, sys
config = json.load(open(sys.argv[1], encoding="utf-8"))
print("\n".join(sorted({
    spec["image"] for spec in config.get("services", {}).values() if spec.get("image")
})))
PY
)

echo
if [ "$FAIL" -eq 0 ]; then
  printf '\033[32mPROVENANCE: all checks passed\033[0m\n'
  exit 0
fi
printf '\033[31mPROVENANCE: %d check(s) failed\033[0m\n' "$FAIL"
exit 1
