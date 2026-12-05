#!/usr/bin/env bash
# Prove that the Superset SSO build is offline, pinned and reconstructed only
# from immutable upstream bytes plus the reviewable SRX patch series.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SSO="$ROOT/analytics/superset-sso"
OCI="$SSO/upstream/oci-4.0.1-1.0.0"
LOCK="$SSO/SOURCE.lock"
PATCHES="$SSO/patches"
FIXTURE="$SSO/srx"
SUPERSET_SHA=3b8bc9b2bd9ee9c10de72bd39859d68676b255fa
SUPERSET_EXECUTABLES="$SSO/upstream/apache-superset-4.0.1-executable-files.txt"
OZONE_SHA=d091d71f49c12d1a34bc300e380b4cec9b090095
IMAGE_SHA=sha256:b88e8b5b8fcedb61483a45fd67eadc01209b999c604208f13fd338ba32209fde

fail() {
  printf 'SUPERSET_SSO_SOURCE=FAIL %s\n' "$*" >&2
  exit 1
}

for command in sha256sum patch cmp python3 bash; do
  command -v "$command" >/dev/null || fail "missing command: $command"
done

grep -qx "OZONE_COMMIT=$OZONE_SHA" "$LOCK" || fail "Ozone commit pin is missing"
grep -qx "MEKOM_IMAGE_LINUX_AMD64_DIGEST=$IMAGE_SHA" "$LOCK" || fail "Mekom image digest pin is missing"
grep -qx "APACHE_SUPERSET_COMMIT=$SUPERSET_SHA" "$LOCK" || fail "Apache Superset commit pin is missing"
grep -q "$SUPERSET_SHA" "$ROOT/analytics/apache-superset/PROVENANCE.md" || fail "Apache Superset tree is not pinned to the image commit"
grep -q "analytics/apache-superset,apache,superset,.*,$SUPERSET_SHA," "$ROOT/import-manifest.csv" || fail "Apache Superset import manifest pin is missing"
[ -s "$SUPERSET_EXECUTABLES" ] || fail "Apache Superset executable-mode manifest is absent"

while IFS= read -r relative; do
  [ -n "$relative" ] || continue
  mode="$(git -C "$ROOT" ls-files -s -- "analytics/apache-superset/$relative" | awk '{print $1}')"
  [ "$mode" = 100755 ] || fail "Apache Superset executable mode drift: $relative mode=${mode:-absent}"
done < "$SUPERSET_EXECUTABLES"

(
  cd "$SSO"
  sha256sum --check --strict UPSTREAM.sha256
) || fail "vendored upstream bytes do not match UPSTREAM.sha256"

mapfile -t patch_files < <(find "$PATCHES" -maxdepth 1 -type f -name '*.patch' -printf '%f\n' | sort)
[ "${#patch_files[@]}" -eq 7 ] || fail "expected exactly seven ordered SRX patches"

work="$(mktemp -d /tmp/srx-superset-sso-check.XXXXXX)"
trap 'rm -rf "$work"' EXIT
cp -a "$OCI/." "$work/"
for patch_file in "${patch_files[@]}"; do
  patch --batch --forward --fuzz=0 -d "$work" -p1 < "$PATCHES/$patch_file" >/dev/null \
    || fail "patch does not apply exactly: $patch_file"
done

for file in security.py superset-init.sh superset_config.py hospital_admin_role.py; do
  cmp -s "$work/$file" "$FIXTURE/$file" || fail "patch reconstruction differs from srx/$file"
done

bash -n "$work/superset-init.sh" || fail "patched init script is not valid Bash"
python3 - "$work/security.py" "$work/superset_config.py" "$work/hospital_admin_role.py" <<'PY'
import ast
import pathlib
import sys

for candidate in sys.argv[1:]:
    ast.parse(pathlib.Path(candidate).read_text(), filename=candidate)
PY

dockerfile="$ROOT/analytics/apache-superset/Dockerfile"
grep -q 'COPY --from=ssooverlay /upstream/oci-4.0.1-1.0.0/' "$dockerfile" \
  || fail "Superset Dockerfile does not consume the pinned OCI snapshot"
grep -q 'COPY --from=ssooverlay /patches/' "$dockerfile" \
  || fail "Superset Dockerfile does not copy the SRX patch series"
grep -Eq 'patch .*--fuzz=0 .* -p1|patch .*--fuzz=0 -p1' "$dockerfile" \
  || fail "Superset Dockerfile does not apply the SRX patches"

if grep -R --include='*.yml' --include='*.yaml' --include='*.hcl' --include='Dockerfile*' \
    -n 'image:[[:space:]]*mekomsolutions/superset-sso\|FROM[[:space:]]\+mekomsolutions/superset-sso' \
    "$ROOT/deploy" "$ROOT/analytics/apache-superset" "$ROOT/analytics/superset-sso"; then
  fail "active build or deployment still depends on the published Mekom image"
fi

printf 'SUPERSET_SSO_SOURCE=PASS upstream_files=6 patches=%s offline_build=true\n' "${#patch_files[@]}"
