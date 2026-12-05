#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
fixture="$(mktemp -d)"
trap 'rm -rf -- "$fixture"' EXIT
export SRX_SECRETS_STATE_ROOT="$fixture/secrets"

live="$(bash "$root/deploy/srx-compose.sh" scope-status)"

python3 - "$live" <<'PY'
import json, sys
live = json.loads(sys.argv[1])
assert live["scope"] == "live"
assert live["composeProject"] == "ozone-docker-compose"
assert live["stateRoot"] == "/opt/srx-his-state"
assert live["secretsFile"] == "/run/srx-his/secrets/application.env"
PY

# Golden is an acceptance status of the one live deployment; the
# golden-isolated second stack is retired (HIS-0020 D219).
if SRX_DEPLOYMENT_SCOPE=golden-isolated bash "$root/deploy/srx-compose.sh" scope-status >"$fixture/isolated" 2>&1; then
  echo "the retired golden-isolated scope unexpectedly resolved" >&2
  exit 1
fi
grep -q 'must be live' "$fixture/isolated"
for retired in deploy/golden-his.env deploy/compose/docker-compose-golden-isolated.yml tools/reset-golden-isolated-state.sh; do
  [ ! -e "$root/$retired" ] || { echo "retired golden-isolated file remains: $retired" >&2; exit 1; }
done

if bash "$root/deploy/srx-compose.sh" down -v >"$fixture/out" 2>&1; then
  echo "live volume removal unexpectedly succeeded" >&2
  exit 1
fi
grep -q 'destructive volume removal is prohibited in live scope' "$fixture/out"

if SRX_DEPLOYMENT_SCOPE=unknown bash "$root/deploy/srx-compose.sh" scope-status >"$fixture/invalid" 2>&1; then
  echo "unknown deployment scope unexpectedly succeeded" >&2
  exit 1
fi
grep -q 'must be live' "$fixture/invalid"

! grep -q 'adopt-release)' "$root/deploy/srx-compose.sh"

grep -Fq 'ORTHANC_ACCEPTED_HOSTNAME=sekmet-his-pacs.example.org' "$root/deploy/golden.env"
grep -Fxq 'ENABLE_ORTHANC=true' "$root/deploy/golden.env"
for consumer in \
  deploy/eip-mysql-reconcile.sh \
  tools/collect-runtime-artifacts.sh \
  tools/maven-input-paths.sh \
  tools/reconcile-d20-state.sh \
  tools/reconcile-sekmet-identity.sh \
  tools/seed-sekmet-user.sh \
  tools/verify-d20-runtime.sh \
  tools/verify-d20-transactions.sh \
  tools/verify-sekmet-access-profiles.sh; do
  grep -Eq 'ENABLE_ORTHANC(:=|:-)true' "$root/$consumer"
done
grep -Fq 'demoLoginHost=${env.SEKMET_DEMO_LOGIN_HOST:disabled.invalid}' \
  "$root/ozone/ozone/distro/configs/keycloak/themes/sekmet/login/theme.properties"
grep -Fq 'window.location.hostname !== config.dataset.host' \
  "$root/ozone/ozone/distro/configs/keycloak/themes/sekmet/login/resources/js/sekmet-demo-login.js"
grep -Fq 'document.querySelector(".sekmet-powered-by-text")?.remove()' \
  "$root/ozone/ozone/distro/configs/keycloak/themes/sekmet/login/resources/js/sekmet-demo-login.js"
if grep -Fq -- '--no-deps' "$root/tools/reconcile-d20-state.sh"; then
  echo "D20 reconciliation must preserve declared database dependencies" >&2
  exit 1
fi
grep -Fq 'up -d --pull never --force-recreate "${HELPERS[@]}"' \
  "$root/tools/reconcile-d20-state.sh"
grep -Fq 'test: [ "CMD", "curl", "-f", "http://localhost:8080/openmrs/health/started" ]' \
  "$root/ozone/ozone-docker-compose/docker-compose-openmrs.yml"
[ ! -e "$root/deploy/compose/docker-compose-live-edge.yml" ] || {
  echo "private co-hosted demo edge compose file must remain absent" >&2
  exit 1
}
grep -Fq 'server_name ${ORTHANC_HOSTNAME} ${ORTHANC_ACCEPTED_HOSTNAME};' \
  "$root/deploy/compose/zz-orthanc.conf.template"
grep -Fq 'O3_SPA_URL="https://$CLINICAL_HOST" bash tools/verify-o3-enabled-surface.sh' \
  "$root/tools/verify-d20-runtime.sh"
grep -Fq '/*) url="${BASE_URL%/}$asset"' \
  "$root/tools/verify-o3-enabled-surface.sh"
grep -Fq 'process.env.KEYCLOAK_URL_DEV' \
  "$root/testing/ozone-e2e/e2e/tests/sekmet-branded-milestone.spec.ts"
grep -Fq 'process.env.SUPERSET_URL_DEV' \
  "$root/testing/ozone-e2e/e2e/tests/sekmet-branded-milestone.spec.ts"

echo "GOLDEN_DEPLOYMENT_SCOPE_TEST=PASS"
