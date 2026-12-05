#!/usr/bin/env bash
# Every application source tree consumed by an image we build must come from this
# repository at the immutable revision recorded in import-manifest.csv.
#
# The squash-import froze 122 components at exact SHAs, and then four
# Dockerfiles fetched moving branch heads at `docker build` time anyway - three
# SENAITE plugins we already held pinned copies of, plus the Odoo application
# core. Two builds a week apart could produce different systems, which defeats
# the point of a one-time pinned cutover.
#
# The original version only looked for SHAs in Dockerfiles. That became stale when
# the source fetches were removed completely and replaced with COPY --from=reporoot:
# a stronger implementation was incorrectly reported as UNPINNED because no SHA
# belonged in the Dockerfile anymore.
set -uo pipefail
cd "$(dirname "$0")/.."

MANIFEST=import-manifest.csv
rc=0

# Dockerfile plus its Bake/Compose context mapping are both part of provenance:
# the COPY name alone does not prove which local tree it receives.
check_tree_source() {   # <file> <label> <manifest path> <sha> <context> <wiring file>
  local file="$1" label="$2" target="$3" sha="$4" context="$5" wiring="$6" m
  m="$(awk -F, -v t="$target" '$1==t {print $5}' "$MANIFEST")"
  if [ "$m" != "$sha" ]; then
    printf '  DRIFT     %-46s expected %s, manifest has %s\n' \
      "$label" "${sha:0:12}" "${m:0:12}" >&2
    rc=1
    return
  fi
  if [ ! -d "$target" ]; then
    printf '  MISSING   %-46s %s\n' "$label" "$target" >&2
    rc=1
    return
  fi
  if ! grep -Eq "COPY[[:space:]]+--from=${context}([[:space:]]|$)" "$file"; then
    printf '  NOT-TREE  %-46s %s does not COPY from context %s\n' \
      "$label" "$file" "$context" >&2
    rc=1
    return
  fi
  if ! grep -E "${context}[[:space:]:=]+.*${target}" "$wiring" >/dev/null; then
    printf '  MISWIRED  %-46s %s does not map %s to %s\n' \
      "$label" "$wiring" "$context" "$target" >&2
    rc=1
    return
  fi
  printf '  ok        %-46s %s @ %s (copied from tree)\n' \
    "$label" "$target" "${sha:0:12}"
}

echo "Checking build-time fetches in the images deploy/ builds"
echo

SEN=lab/senaite-docker/senaite/Dockerfile
check_tree_source "$SEN" "senaite: plone.initializer" \
  lab/plone.initializer 7e3906e62bb65fa9c6723d9bf3e3e915052aebe1 \
  ploneinitializer deploy/build/docker-bake.hcl
check_tree_source "$SEN" "senaite: senaite.indexer" \
  lab/senaite.indexer 384d334088a9361d3c5f29532b201f22171095cd \
  senaiteindexer deploy/build/docker-bake.hcl
check_tree_source "$SEN" "senaite: senaite.monkeypatches" \
  lab/senaite.monkeypatches 66fe98ed19d2032bd81c834c5bdde221c4486245 \
  senaitemonkeypatches deploy/build/docker-bake.hcl

SSO=lab/senaite-docker/senaite-sso/Dockerfile
check_tree_source "$SSO" "senaite-sso: ftw.oidcauth" \
  lab/ftw.oidcauth e7e6950673499d31bc58ff580811023845bd1624 \
  ftwoidcauth deploy/build/docker-bake.hcl

# Runtime SENAITE configuration must remain network-free.  The image build may
# fetch the three official, immutable version files, but it must verify them and
# rewrite Buildout's remote extends before the image is allowed to start.
SEN_ENTRYPOINT=lab/senaite-docker/senaite/resources/docker-entrypoint.sh
SSO_ENTRYPOINT=lab/senaite-docker/senaite-sso/docker-entrypoint.sh
SEN_COMPOSE=ozone/ozone-docker-compose/docker-compose-senaite.yml
RELEASE_LIFECYCLE=deploy/srx-compose.sh
if grep -Fq 'SENAITE_PLONE_VERSIONS_SHA256=9bd4ae7d284b0a22eb89b0b208bcbd6a48d47aa40ee571555d7836fa69a35198' "$SEN" \
  && grep -Fq 'SENAITE_ZOPE_VERSIONS_SHA256=e1b3469d5621d3e1524dc74209890c4eadca610287e11f40d49bf620d52aa7bd' "$SEN" \
  && grep -Fq 'SENAITE_ZOPE_PROD_VERSIONS_SHA256=6424eec92221ed545a6dceddc088899b4bcc186f2e83d52865d3c81332840fa6' "$SEN" \
  && grep -Fq 'offline-versions/plone-5.2.14.cfg' "$SEN" \
  && grep -Fq 'offline-versions/zope-4.8.10.cfg' "$SEN" \
  && grep -Fq 'offline-versions/versions-prod.cfg' "$SEN" \
  && grep -Fq 'buildout -N -o -c custom.cfg' "$SEN_ENTRYPOINT" \
  && grep -Fq 'buildout -N -o -c custom.cfg' "$SSO_ENTRYPOINT" \
  && grep -Fq "socket.create_connection(('127.0.0.1', 8080), 2)" "$SEN_COMPOSE" \
  && grep -Fq 'run_deploy_release_step senaite-readiness' "$RELEASE_LIFECYCLE" \
  && grep -Fq -- '--wait --wait-timeout 600 senaite' "$RELEASE_LIFECYCLE"; then
  printf '  ok        %-46s %s\n' \
    "senaite: runtime startup" "offline Buildout plus Compose health gate"
else
  echo "  UNPINNED  senaite startup permits network or premature reconciliation" >&2
  rc=1
fi

ODOO=erp/odoo-docker/Dockerfile
check_tree_source "$ODOO" "odoo: odoo/odoo 17.0 core" \
  erp/odoo-core b57873f13ec45685ec299616e7bdc457f8df29fc \
  odoocore deploy/compose/docker-compose-build.yml

if grep -Fxq 'pdfminer.six==20220319' erp/odoo-docker/requirements-srx.txt; then
  printf '  ok        %-46s %s\n' "odoo: PDF attachment indexation" "pdfminer.six==20220319"
else
  echo "  UNPINNED  odoo: PDF attachment indexation requires pdfminer.six==20220319" >&2
  rc=1
fi

# The seven-line post_startup_hook patch is ours now, not a fork's. If it stops
# applying, odoo_initializer loads no configuration and Odoo comes up empty -
# so the Dockerfile must still carry a patch, and it must still be the hook.
if [ ! -s erp/odoo-docker/patches/0001-post-startup-hook.patch ]; then
  echo "  MISSING   post_startup_hook patch" >&2; rc=1
elif ! grep -q "post_startup_hook" erp/odoo-docker/patches/0001-post-startup-hook.patch; then
  echo "  EMPTY     post_startup_hook patch does not mention the hook" >&2; rc=1
elif ! grep -q "patches/\*.patch" "$ODOO"; then
  echo "  UNAPPLIED patches/ exists but the Dockerfile does not apply it" >&2; rc=1
else
  printf '  ok        %-46s carried in-tree, applied at build\n' "odoo: post_startup_hook patch"
fi

RST_PATCH=erp/odoo-docker/patches/0002-fix-hr-rst-title-underlines.patch
if [ ! -s "$RST_PATCH" ] \
  || ! grep -Fq -- '--- a/addons/hr/README.md' "$RST_PATCH" \
  || ! grep -Fq -- '+-------------------' "$RST_PATCH" \
  || ! grep -Fq -- '--- a/addons/hr_holidays/__manifest__.py' "$RST_PATCH" \
  || ! grep -Fq -- '+========================================' "$RST_PATCH"; then
  echo "  MISSING   Odoo HR RST title-warning correction" >&2
  rc=1
else
  printf '  ok        %-46s carried in-tree, applied at build\n' "odoo: HR RST title-warning correction"
fi

# Superset SSO is only partly public source: the later Mekom overlay exists in
# the pinned OCI image but not in a public repository. Its exact bytes are
# vendored and patched in-tree, so this check must remain offline.
if bash tools/check-superset-sso-source.sh; then
  printf '  ok        %-46s pinned OCI/source plus in-tree patches\n' "superset: Mekom SSO overlay"
else
  echo "  DRIFT     superset: Mekom SSO overlay" >&2
  rc=1
fi

echo
# Catch anything new that reintroduces a moving ref.
echo "Scanning for branch-shaped refs in the same files"
moving=0
for f in "$SEN" "$SSO" "$ODOO" analytics/apache-superset/Dockerfile \
         integration/eip-client/Dockerfile integration/fhir-odoo/Dockerfile \
         deploy/env-substitution/Dockerfile deploy/restic-compose-backup/src/Dockerfile \
         platform/openmrs-distro-referenceapplication/Dockerfile \
         platform/openmrs-distro-referenceapplication/frontend/Dockerfile \
         deploy/build/frontend-tests.Dockerfile; do
  [ -f "$f" ] || continue
  while IFS= read -r line; do
    printf '  MOVING    %-46s %s\n' "$(basename "$(dirname "$f")")" "$(echo "$line" | sed 's/^ *//')" >&2
    moving=$((moving + 1)); rc=1
    # Comments explaining what was unpinned are not themselves unpinned refs.
  done < <(grep -vE '^\s*#' "$f" 2>/dev/null \
           | grep -nE 'git checkout (main|master|develop|custom|next)$|refs/heads/|:latest|=latest|=next' 2>/dev/null)
done
[ "$moving" -eq 0 ] && echo "  none"

echo
if [ "$rc" -eq 0 ]; then echo "docker pin check PASSES"; else echo "docker pin check FAILS" >&2; fi
exit $rc
