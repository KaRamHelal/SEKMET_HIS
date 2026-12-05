#!/usr/bin/env bash
# Reject an OMOD when its archive does not contain the classes and resources
# Maven just produced. This protects the persistent target cache from stale
# maven-openmrs-plugin staging directories.
set -euo pipefail

repo_root="${1:?repository root required}"
checked=0
sekmet_checked=0
failed=0

while IFS= read -r -d '' omod; do
  target_dir="${omod%/*}"
  [ "${target_dir##*/}" = "target" ] || continue
  archive_name="${omod##*/}"
  staging_dir="$target_dir/${archive_name%.omod}"
  classes_dir="$target_dir/classes"

  if [ ! -d "$classes_dir" ] || [ ! -d "$staging_dir" ]; then
    echo "ERROR: incomplete OMOD packaging output: $omod" >&2
    failed=1
    continue
  fi

  class_drift="$(rsync -rcn --out-format='%i %n%L' "$classes_dir/" "$staging_dir/")"
  if [ -n "$class_drift" ]; then
    echo "ERROR: OMOD staging differs from compiled output: $omod" >&2
    printf '%s\n' "$class_drift" >&2
    failed=1
    continue
  fi

  extracted="$(mktemp -d)"
  unzip -qq "$omod" -d "$extracted"
  archive_drift="$(rsync -rcn \
    --exclude='META-INF/MANIFEST.MF' --exclude='META-INF/maven/' \
    --out-format='%i %n%L' "$classes_dir/" "$extracted/")"
  rm -rf -- "$extracted"
  if [ -n "$archive_drift" ]; then
    echo "ERROR: OMOD archive differs from its staging tree: $omod" >&2
    printf '%s\n' "$archive_drift" >&2
    failed=1
    continue
  fi

  checked=$((checked + 1))
  case "$archive_name" in
    sekmet-authority-*.omod) sekmet_checked=$((sekmet_checked + 1)) ;;
  esac
done < <(find "$repo_root" -type f -path '*/target/*.omod' -print0)

if [ "$checked" -eq 0 ]; then
  echo "ERROR: no OpenMRS OMOD outputs were found" >&2
  exit 1
fi
if [ "$failed" -ne 0 ]; then
  exit 1
fi
if [ "$sekmet_checked" -ne 1 ]; then
  echo "ERROR: expected exactly one verified SEKMET Authority OMOD, found $sekmet_checked" >&2
  exit 1
fi

echo "OMOD output verification: $checked archives match compiled classes and resources; SEKMET Authority present"
