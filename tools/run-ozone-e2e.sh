#!/usr/bin/env bash
# Run the lock-pinned Ozone Playwright suite without installing Node on the VPS.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SUITE="$ROOT/testing/ozone-e2e"
IMAGE='mcr.microsoft.com/playwright:v1.59.1-noble@sha256:b0ab6f3cb99aa7803adbc14d9027ec1785fc6e433b97e134e0f8fe61683b6b53'
mode=run
if [ "${1:-}" = --list ]; then
  mode=list
  shift
fi
[ "$#" -gt 0 ] || { echo "usage: $0 [--list] <test.spec.ts>..." >&2; exit 2; }

for spec in "$@"; do
  [[ "$spec" =~ ^[A-Za-z0-9._-]+\.spec\.ts$ ]] || {
    echo "invalid Ozone E2E spec name: $spec" >&2
    exit 2
  }
  [ -f "$SUITE/e2e/tests/$spec" ] || {
    echo "missing Ozone E2E spec: $spec" >&2
    exit 2
  }
done

create_cache_volume() {
  local volume="$1"
  docker volume inspect "$volume" >/dev/null 2>&1 || docker volume create \
    --label org.srx-his.prune.protect=true \
    --label org.srx-his.data-role=dependency-cache \
    "$volume" >/dev/null
}
lock_digest="$(sha256sum "$SUITE/yarn.lock" | cut -c1-16)"
node_modules_volume="srx-his-ozone-e2e-node-modules-$lock_digest"
create_cache_volume "$node_modules_volume"
create_cache_volume srx-his-ozone-e2e-yarn-cache
create_cache_volume srx-his-ozone-e2e-corepack

docker_args=(
  run --rm --ipc=host
  --dns "${SRX_E2E_DNS:-1.1.1.1}"
  --mount "type=bind,src=$SUITE,dst=/source,readonly"
  --mount "type=volume,src=$node_modules_volume,dst=/work/node_modules"
  --mount type=volume,src=srx-his-ozone-e2e-yarn-cache,dst=/yarn-cache
  --mount type=volume,src=srx-his-ozone-e2e-corepack,dst=/corepack-cache
  --workdir /work
  --env COREPACK_HOME=/corepack-cache
  --env YARN_CACHE_FOLDER=/yarn-cache
  --env PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1
  --env PLAYWRIGHT_HTML_OUTPUT_DIR=/tmp/e2e-runtime/playwright-report
  --env SRX_E2E_STORAGE_STATE=/tmp/e2e-runtime/storageState.json
  --env "SRX_E2E_MODE=$mode"
)
for name in \
  TEST_ENVIRONMENT O3_FACADE_URL O3_URL_DEV KEYCLOAK_URL_DEV KEYCLOAK_ADMIN_URL_DEV ODOO_URL_DEV \
  SENAITE_URL_DEV ORTHANC_URL_DEV SUPERSET_URL_DEV KEYCLOAK_USERNAME \
  KEYCLOAK_PASSWORD OZONE_USERNAME OZONE_PASSWORD ODOO_USERNAME ODOO_PASSWORD \
  ORTHANC_USERNAME ORTHANC_PASSWORD SEKMET_TEST_USERNAME SEKMET_TEST_PASSWORD \
  SRX_E2E_EXISTING_USER SRX_E2E_SKIP_BASIC_SESSION_SETUP \
  SRX_E2E_CASHIER_USERNAME SRX_E2E_CASHIER_PASSWORD \
  SEKMET_HOSPITAL_ADMIN_USERNAME SEKMET_HOSPITAL_ADMIN_PASSWORD; do
  [ -z "${!name+x}" ] || docker_args+=(--env "$name")
done
if [ -n "${KEYCLOAK_ADMIN_URL_DEV:-}" ]; then
  docker_args+=(--network "${SRX_E2E_NETWORK:-ozone-docker-compose_ozone}")
fi

docker "${docker_args[@]}" --entrypoint bash "$IMAGE" -lc '
  set -euo pipefail
  cp -a /source/. /work/
  mkdir -p /tmp/e2e-runtime/test-results /tmp/e2e-runtime/playwright-report
  corepack prepare yarn@1.22.22 --activate >/dev/null
  yarn install --frozen-lockfile --non-interactive
  if [ "$SRX_E2E_MODE" = list ]; then
    yarn playwright test --list "$@"
  else
    yarn playwright test --output=/tmp/e2e-runtime/test-results "$@"
  fi
' ozone-e2e "$@"
