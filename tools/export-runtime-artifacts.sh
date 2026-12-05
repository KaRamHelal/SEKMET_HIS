#!/usr/bin/env bash
# Materialize one immutable artifact bundle into a release-specific distro.
# Reused units copy their already verified release directory; rebuilt units
# extract the new runtime-artifacts image.
set -euo pipefail

image="${1:?artifact image required}"
destination="${2:?destination required}"
reuse_from="${3:-}"
state_root="${SRX_STATE_ROOT:-/opt/srx-his-state}"
case "$destination" in
  "$state_root"/releases/*/distro) ;;
  *) echo "ERROR: refusing artifact export outside $state_root/releases/<release>/distro" >&2; exit 2 ;;
esac
if [ -n "$reuse_from" ]; then
  case "$reuse_from" in
    "$state_root"/releases/*/distro) ;;
    *) echo "ERROR: refusing artifact reuse outside $state_root/releases/<release>/distro" >&2; exit 2 ;;
  esac
  [ "$reuse_from" != "$destination" ] || {
    echo "ERROR: artifact reuse source and destination must differ" >&2
    exit 2
  }
  [ -d "$reuse_from" ] || {
    echo "ERROR: artifact reuse source is absent: $reuse_from" >&2
    exit 1
  }
fi
parent="$(dirname "$destination")"
staging="$parent/.distro.$$.tmp"
container=""

cleanup() {
  [ -z "$container" ] || docker rm -f "$container" >/dev/null 2>&1 || true
  [ ! -d "$staging" ] || rm -rf "$staging"
}
trap cleanup EXIT

mkdir -p "$parent"
mkdir -p "$staging"
if [ -n "$reuse_from" ]; then
  # A reused runtime-artifacts unit is already byte-verified by the active
  # manifest and release planner. Copy its immutable release distro directly
  # instead of serializing and extracting the same 343 MB OCI filesystem
  # again. The current source overlays below still own source-only config.
  cp -a "$reuse_from/." "$staging/"
else
  container="$(docker create "$image" /noop)"
  docker cp "$container:/distro/." "$staging/"
fi
# Maven's final assembly step overlays the repository-owned distro configs on
# dependency-provided configs. Preserve that same ordering in a scoped release,
# whose immutable runtime-artifacts image intentionally comes from the active
# base release. OpenMRS Initializer content is the exception: the Maven distro
# packages each local component below its ordered 02_ozone-distro directory, so
# exporting those source paths at the component root would execute them twice.
# Ozone's own OCL archives are merger inputs already carried in the artifact's
# canonical bundle, so they are never exported raw.
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ -d "$staging/configs/keycloak/realms" ]; then
  find "$staging/configs/keycloak/realms" -maxdepth 1 -type f -name 'ozone-realm.json' -delete
fi
if [ -d "$staging/configs/keycloak/themes/ozone" ]; then
  find "$staging/configs/keycloak/themes/ozone" -xdev -depth -delete
fi
rsync -a --exclude 'openmrs/initializer_config/***' \
  "$repo_root/ozone/ozone/distro/configs/" "$staging/configs/"

ozone_initializer_source="$repo_root/ozone/ozone/distro/configs/openmrs/initializer_config"
final_initializer="$staging/configs/openmrs/initializer_config"
while IFS= read -r -d '' source; do
  relative="${source#"$ozone_initializer_source/"}"
  component="${relative%%/*}"
  component_relative="${relative#*/}"
  unprefixed="$final_initializer/$relative"
  packaged="$final_initializer/$component/02_ozone-distro/$component_relative"
  rm -f "$unprefixed"
  [ "$component" != ocl ] || continue
  mkdir -p "$(dirname "$packaged")"
  cp "$source" "$packaged"
done < <(find "$ozone_initializer_source" -type f ! -name '.gitkeep' -print0)
[ -d "$staging/binaries/openmrs/modules" ] || {
  echo "ERROR: artifact image contains no assembled OpenMRS modules" >&2
  exit 1
}
modules="$staging/binaries/openmrs/modules"
[ -s "$modules/OMOD_SHA256SUMS" ] || {
  echo "ERROR: artifact image contains no OMOD checksum manifest" >&2
  exit 1
}
(
  cd "$modules"
  sha256sum --strict --check OMOD_SHA256SUMS
)
module_count="$(find "$modules" -maxdepth 1 -type f -name '*.omod' | wc -l)"
manifest_count="$(wc -l < "$modules/OMOD_SHA256SUMS")"
[ "$module_count" -eq "$manifest_count" ] || {
  echo "ERROR: artifact image OMOD count $module_count does not match manifest $manifest_count" >&2
  exit 1
}

rm -rf "$destination"
mv "$staging" "$destination"
if [ -n "$reuse_from" ]; then
  echo "reused release distro: $module_count OMODs, source=$reuse_from -> $destination"
else
  echo "exported release distro: $module_count OMODs -> $destination"
fi
