#!/usr/bin/env bash
# Materialize an immutable runtime-artifacts image for a BuildKit named context.
set -euo pipefail

image="${1:?runtime artifact image required}"
destination="${2:?context destination required}"
state_root="${SRX_STATE_ROOT:-/opt/srx-his-state}"
case "$destination" in
  "$state_root"/runtime-contexts/*) ;;
  *) echo "ERROR: refusing runtime context outside $state_root/runtime-contexts" >&2; exit 2 ;;
esac

if [ -f "$destination/openmrs/core/openmrs.war" ] \
    && [ -d "$destination/openmrs/modules" ] \
    && [ -s "$destination/openmrs/modules/OMOD_SHA256SUMS" ] \
    && [ -s "$destination/analytics/streaming-etl-job.jar" ] \
    && [ -s "$destination/distro/configs/analytics/config.yaml" ] \
    && [ -s "$destination/SOURCE_REVISION" ]; then
  if (
    cd "$destination/openmrs/modules"
    sha256sum --strict --check OMOD_SHA256SUMS >/dev/null
    expected="$(wc -l < OMOD_SHA256SUMS)"
    actual="$(find . -maxdepth 1 -type f -name '*.omod' | wc -l)"
    [ "$actual" -eq "$expected" ]
  ); then
    echo "runtime artifact context already materialized: $destination"
    exit 0
  fi
  echo "runtime artifact context module inventory is stale; rematerializing: $destination" >&2
fi

parent="$(dirname "$destination")"
staging="$parent/.runtime-context.$$.tmp"
container=""
cleanup() {
  [ -z "$container" ] || docker rm -f "$container" >/dev/null 2>&1 || true
  [ ! -d "$staging" ] || find "$staging" -xdev -depth -delete
}
trap cleanup EXIT

mkdir -p "$parent" "$staging/openmrs" "$staging/analytics" \
  "$staging/distro/configs/analytics"
container="$(docker create "$image" /noop)"
docker cp "$container:/openmrs/." "$staging/openmrs/"
docker cp "$container:/analytics/." "$staging/analytics/"
docker cp "$container:/distro/configs/analytics/." \
  "$staging/distro/configs/analytics/"
docker cp "$container:/SOURCE_REVISION" "$staging/SOURCE_REVISION"
[ -f "$staging/openmrs/core/openmrs.war" ] || {
  echo "ERROR: runtime artifact context contains no OpenMRS WAR" >&2
  exit 1
}
[ -s "$staging/SOURCE_REVISION" ] || {
  echo "ERROR: runtime artifact context contains no source revision" >&2
  exit 1
}
[ -s "$staging/analytics/streaming-etl-job.jar" ] || {
  echo "ERROR: runtime artifact context contains no Analytics streaming JAR" >&2
  exit 1
}
[ -s "$staging/distro/configs/analytics/config.yaml" ] \
    && [ -d "$staging/distro/configs/analytics/dsl/flattening/tables" ] \
    && [ -d "$staging/distro/configs/analytics/dsl/flattening/queries" ] || {
  echo "ERROR: runtime artifact context contains incomplete Analytics configuration" >&2
  exit 1
}
[ -s "$staging/openmrs/modules/OMOD_SHA256SUMS" ] || {
  echo "ERROR: runtime artifact context contains no OMOD checksum manifest" >&2
  exit 1
}
(
  cd "$staging/openmrs/modules"
  sha256sum --strict --check OMOD_SHA256SUMS
  expected="$(wc -l < OMOD_SHA256SUMS)"
  actual="$(find . -maxdepth 1 -type f -name '*.omod' | wc -l)"
  [ "$actual" -eq "$expected" ] || {
    echo "ERROR: runtime artifact context OMOD count $actual does not match manifest $expected" >&2
    exit 1
  }
)
if [ -d "$destination" ]; then
  find "$destination" -xdev -depth -delete
fi
mv "$staging" "$destination"
echo "runtime artifact context materialized: $destination"
