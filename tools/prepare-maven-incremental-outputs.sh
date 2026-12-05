#!/usr/bin/env bash
# Preserve compiled Maven targets while removing only packaging state that
# cannot be refreshed reliably in the persistent Maven worktree.
set -euo pipefail

repo_root="${1:?repository root required}"
mode="${2:-prepare}"
test_mode="${3:-package}"
profiles="${4:-distro,frontend}"
selection_output="${5:-$repo_root/.srx-maven-selected-projects}"
case "$repo_root" in
  /*) ;;
  *) echo "ERROR: repository root must be absolute: $repo_root" >&2; exit 2 ;;
esac
case "$mode" in
  prepare|finalize) ;;
  *) echo "ERROR: mode must be prepare or finalize: $mode" >&2; exit 2 ;;
esac

if [ "$mode" != prepare ]; then
  python3 "$repo_root/tools/maven-cache-lineage.py" "$mode" "$repo_root"
  exit 0
fi

# Ozone's distribution, Docker bundle, configuration zips, scripts, parent
# template and archetypes all unpack or assemble into their own target trees.
# Reusing those trees can retain files from an earlier package and can make the
# next aggregate archive recursively larger. These are cheap derived packaging
# outputs; the expensive clinical module targets and both Maven repositories
# remain cached.
ozone_targets=(
  "$repo_root/ozone/target"
  "$repo_root/ozone/ozone/target"
  "$repo_root/ozone/ozone/distro/target"
  "$repo_root/ozone/ozone/distro/configs/openmrs/target"
  "$repo_root/ozone/ozone/distro/configs/superset/target"
  "$repo_root/ozone/ozone/maven-archetype/target"
  "$repo_root/ozone/ozone/maven-commons/target"
  "$repo_root/ozone/ozone/maven-parent/target"
  "$repo_root/ozone/ozone/samples/target"
  "$repo_root/ozone/ozone/samples/ozone-with-distro-properties/target"
  "$repo_root/ozone/ozone/scripts/target"
  "$repo_root/ozone/ozone-demo-data/target"
  "$repo_root/ozone/ozone-docker-compose/target"
  "$repo_root/ozone/ozone-docker-compose/bundled-docker/target"
  "$repo_root/ozone/ozone-docker-embedded/target"
)

for target_dir in "${ozone_targets[@]}"; do
  case "$target_dir" in
    "$repo_root"/ozone/target|"$repo_root"/ozone/*/target|"$repo_root"/ozone/*/*/target|"$repo_root"/ozone/*/*/*/target|"$repo_root"/ozone/*/*/*/*/target) ;;
    *) echo "ERROR: refusing unexpected Ozone output path: $target_dir" >&2; exit 2 ;;
  esac
  rm -rf -- "$target_dir"
done

echo "incremental Maven preparation: reset ${#ozone_targets[@]} derived Ozone packaging targets"

# Maven's compiler cache is timestamp based. Use content fingerprints split by
# production source, test source, inherited POM/build policy, and the transitive
# local producer closure. Pending state becomes authoritative only after Maven
# and the artifact verifiers succeed.
python3 "$repo_root/tools/maven-cache-lineage.py" prepare "$repo_root" \
  --test-mode "$test_mode" --profiles "$profiles" \
  --selection-output "$selection_output"

# These packaging projects assemble the final runtime exports on every Maven
# artifact build. They are cheap compared with the clinical reactors and can
# resolve unchanged dependencies from the verified persistent local repository.
packaging_projects=(
  platform/openmrs-content-referenceapplication
  platform/openmrs-content-referenceapplication-demo
  platform/openmrs-distro-referenceapplication/distro
  platform/openmrs-distro-referenceapplication/frontend
  ozone/ozone/distro/configs/openmrs
  ozone/ozone/distro/configs/superset
  ozone/ozone/distro
  ozone/ozone-demo-data
  ozone/ozone-docker-compose
  ozone/ozone-docker-embedded
  ozone/ozone/maven-archetype
  ozone/ozone/samples/ozone-with-distro-properties
)
if ! grep -Fxq '@full' "$selection_output"; then
  for project in "${packaging_projects[@]}"; do
    [ -f "$repo_root/$project/pom.xml" ] || {
      echo "ERROR: required Maven packaging project is absent: $project" >&2
      exit 2
    }
    printf '%s\n' "$project" >> "$selection_output"
  done
  sort -u -o "$selection_output" "$selection_output"
fi
[ -s "$selection_output" ] || {
  echo "ERROR: Maven selection is empty" >&2
  exit 2
}
echo "MAVEN_PROJECT_SELECTION=PASS count=$(wc -l < "$selection_output") file=$selection_output"
