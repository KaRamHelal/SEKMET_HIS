#!/usr/bin/env bash
# Builds a dedicated, isolated Maven local repository containing everything the
# openmrs backend image needs, so its build stage resolves OMODs from OUR source
# instead of the internet. The build stage COPYs this directory in as its local
# repo before running `mvn install -P distro` (see
# platform/openmrs-distro-referenceapplication/Dockerfile).
#
# Kept separate from the default ~/.m2 rather than reused, so this COPY never
# risks putting settings.xml-derived credentials into an image layer.
#
# WHY THIS BUILDS THE WHOLE REACTOR
# ---------------------------------
# It used to run broad domain aggregators with `-pl`. That was wrong and failed silently:
# domain aggregators are packaging=pom, and `-pl` selects
# exactly the listed projects. `-am` adds their *dependencies*, not their child
# modules. So the run built three poms, produced zero .omod artifacts, and still
# printed BUILD SUCCESS - after which the Docker build would resolve every OMOD
# from Maven Central, exactly the provenance failure this script exists to
# prevent. Verified: 1175 files, 66 jars, no org/openmrs/module/ tree at all.
#
# The distro's 30 declared OMODs plus their reactor dependencies are not
# confined to two domains, so the reliable scope is the reactor. It is slower,
# and it is correct.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
M2_REPO="${SRX_M2_REPO:-$REPO_ROOT/.m2-distro-repo}"
DISTRO_PROPS="$REPO_ROOT/platform/openmrs-distro-referenceapplication/distro/distro.properties"

mvn -B -DskipTests -Dmaven.repo.local="$M2_REPO" install -f "$REPO_ROOT/pom.xml"

# ---------------------------------------------------------------------------
# Verify the repo actually contains what distro.properties asks for.
#
# Without this the script can report success having produced nothing, which is
# precisely how the -pl bug went unnoticed. A green build is not evidence; the
# artifacts being present is.
# ---------------------------------------------------------------------------
# An omod entry is `omod.<name>=<version>`. The same file also carries per-module
# metadata as `omod.<name>.groupId=`, `omod.<name>.type=` and similar, and those are
# NOT modules - reading them as names reported four phantom "missing" artifacts
# (appointments.groupId, event.groupId, serialization.xstream.type,
# teleconsultation.groupId) and failed a repo that was actually complete.
#
# The first segment is not enough to strip them either: `serialization.xstream` is a
# real module whose own name contains a dot, so `omod.serialization.xstream=` must be
# kept while `omod.serialization.xstream.type=` must be dropped. Filtering on the
# known metadata suffixes is what distinguishes the two.
mapfile -t WANTED < <(
  grep -oP '^omod\.\K[A-Za-z0-9._-]+(?=\s*=)' "$DISTRO_PROPS" \
    | grep -vE '\.(groupId|artifactId|type|version)$' \
    | sort -u
)

missing=()
for name in "${WANTED[@]}"; do
  # OMODs are installed as jars under the module's groupId path; match on the
  # artifactId directory rather than guessing the group.
  if ! find "$M2_REPO" -type d -name "$name" -o -type d -name "$name-omod" 2>/dev/null | grep -q .; then
    missing+=("$name")
  fi
done

total_jars=$(find "$M2_REPO" -name '*.jar' 2>/dev/null | wc -l)
echo
echo "Local repo for the distro build: $M2_REPO"
echo "  jars              : $total_jars"
echo "  distro.properties : ${#WANTED[@]} omod entries"
echo "  not found in repo : ${#missing[@]}"

if [ "$total_jars" -eq 0 ]; then
  echo "FAIL: the repo contains no jars at all - the build selected nothing." >&2
  exit 1
fi

if [ "${#missing[@]}" -gt 0 ]; then
  printf '  %s\n' "${missing[@]}" >&2
  echo "FAIL: the above are declared in distro.properties but absent from the repo," >&2
  echo "so the openmrs image would resolve them from the internet instead of our source." >&2
  exit 1
fi

echo "OK: every OMOD distro.properties declares is present."
