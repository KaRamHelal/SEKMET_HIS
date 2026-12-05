#!/usr/bin/env bash
#
# Publish the built Ozone distro into deploy/distro/, which is what the running stack
# actually bind-mounts.
#
# ozone/ozone/distro assembles everything the stack needs - OMODs, EIP route JARs, Odoo
# addons and OpenMRS/SENAITE configs into
#
#     ozone/ozone/distro/target/ozone-distro-<version>/
#
# but nothing ever moved it to where Compose looks. deploy/srx-compose.sh exports
# DISTRO_PATH (default deploy/distro), and 28+ bind mounts across the compose files
# resolve through it. Until this ran, those mounts pointed at empty directories, so
# OpenMRS booted with zero modules and /openmrs/spa/home served a blank page.
#
# deploy/distro/ is gitignored build output. This script is how it gets produced, so the
# step is reproducible rather than a one-off manual copy someone has to remember.
#
# Usage:
#   tools/sync-distro.sh              # sync, refusing to run if the assembly is missing
#   tools/sync-distro.sh --dry-run    # report what would change
#
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DISTRO_PATH="${DISTRO_PATH:-$REPO_ROOT/deploy/distro}"
DRY_RUN=0
[ "${1:-}" = "--dry-run" ] && DRY_RUN=1

shopt -s nullglob
BUILT=("$REPO_ROOT"/ozone/ozone/distro/target/ozone-distro-*/)
shopt -u nullglob

if [ ${#BUILT[@]} -eq 0 ]; then
  cat >&2 <<'EOF'
No assembled distro found under ozone/ozone/distro/target/.

Build it first - it is produced by the full reactor:

    mvn -B -DskipTests install

ozone-distro depends on patientsummary-omod and commonreports-omod, so any failure
upstream of those bans it from the reactor and this directory never appears.
EOF
  exit 1
fi

if [ ${#BUILT[@]} -gt 1 ]; then
  echo "Multiple assembled distros found; refusing to guess which is current:" >&2
  printf '  %s\n' "${BUILT[@]}" >&2
  echo "Remove the stale ones (or clean ozone/ozone/distro/target) and re-run." >&2
  exit 1
fi

SRC="${BUILT[0]%/}"
echo "source : $SRC"
echo "target : $DISTRO_PATH"

count_src=$(find "$SRC/binaries/openmrs/modules" -name '*.omod' 2>/dev/null | wc -l)
if [ "$count_src" -eq 0 ]; then
  echo "Refusing to sync: the assembly contains no .omod files, which means it did not" >&2
  echo "complete. Syncing it would replace a working distro with an empty one." >&2
  exit 1
fi

if [ "$DRY_RUN" -eq 1 ]; then
  echo
  echo "would sync $count_src OMODs and $(find "$SRC/binaries" -name '*.jar' 2>/dev/null | wc -l) EIP jars"
  rsync -a --delete --dry-run --itemize-changes "$SRC/" "$DISTRO_PATH/" | head -40
  exit 0
fi

mkdir -p "$DISTRO_PATH"
# --delete so a module removed from the distro definition also disappears here; a stale
# OMOD left behind would keep loading into OpenMRS and be very hard to account for.
rsync -a --delete "$SRC/" "$DISTRO_PATH/"

# The Maven assembly copies this repository's local distro configs over the
# imported dependency configs. Repeat that final, deterministic overlay here so
# a config-only edge/authentication change can be activated from the current
# checkout without rerunning the complete artifact reactor. Do not use
# --delete: the assembled directory also contains configs supplied by pinned
# dependencies which are not present in this local overlay.
# Remove only the two repository-owned pre-D31 identity paths first. A cached
# assembly may still contain them, and a plain overlay would otherwise publish
# both canonical and inherited realms/themes into the runtime distro.
if [ -d "$DISTRO_PATH/configs/keycloak/realms" ]; then
  find "$DISTRO_PATH/configs/keycloak/realms" -maxdepth 1 -type f -name 'ozone-realm.json' -delete
fi
if [ -d "$DISTRO_PATH/configs/keycloak/themes/ozone" ]; then
  find "$DISTRO_PATH/configs/keycloak/themes/ozone" -xdev -depth -delete
fi
rsync -a \
  "$REPO_ROOT/ozone/ozone/distro/configs/" "$DISTRO_PATH/configs/"

echo
echo "synced:"
printf '  OMODs    : %s\n' "$(find "$DISTRO_PATH/binaries/openmrs/modules" -name '*.omod' 2>/dev/null | wc -l)"
printf '  EIP jars : %s\n' "$(find "$DISTRO_PATH/binaries" -name '*.jar' 2>/dev/null | wc -l)"
printf '  configs  : %s dirs\n' "$(find "$DISTRO_PATH/configs" -maxdepth 1 -mindepth 1 -type d 2>/dev/null | wc -l)"
echo
echo "Recreate the affected containers so they pick up the new mounts:"
echo "  bash deploy/srx-compose.sh up -d --force-recreate openmrs eip-odoo-openmrs eip-openmrs-senaite odoo"
