#!/usr/bin/env bash
# Non-destructive browser acceptance for the D28 branded four-application milestone.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ENV_FILE:-/run/srx-his/secrets/application.env}"
[ -f "$ENV_FILE" ] || { echo "missing $ENV_FILE" >&2; exit 1; }

env_value() { sed -n "s/^$1=//p" "$2" | tail -n1; }
SEKMET_TEST_PROFILE="${SEKMET_TEST_PROFILE:-hospital-admin}"
case "$SEKMET_TEST_PROFILE" in
  hospital-admin)
    export SEKMET_TEST_USERNAME=sekmet-50
    export SEKMET_TEST_PASSWORD="${SEKMET_TEST_PASSWORD:-${SEKMET_HOSPITAL_ADMIN_PASSWORD:-$(env_value SEKMET_HOSPITAL_ADMIN_PASSWORD "$ENV_FILE")}}"
    ;;
  golden-test)
    export SEKMET_TEST_USERNAME=sekmettest
    export SEKMET_TEST_PASSWORD="${SEKMET_TEST_PASSWORD:-$(env_value SEKMET_TEST_PASSWORD "$ENV_FILE")}"
    ;;
  *)
    echo "SEKMET_TEST_PROFILE must be hospital-admin or golden-test" >&2
    exit 2
    ;;
esac
[ -n "$SEKMET_TEST_PASSWORD" ] || {
  echo "credential for $SEKMET_TEST_PROFILE is absent from the runtime environment" >&2
  exit 2
}

case "${SRX_DEPLOYMENT_SCOPE:-live}" in
  live) ;;
  *) echo "SRX deployment scope must be live" >&2; exit 2 ;;
esac
_cfg_val() {
  local key="$1" fallback="$2" val="" f found
  for f in "$ROOT/deploy/golden.env" "${SRX_PRIMARY_ROOT:-$ROOT}/deploy/site.env"; do
    [ -f "$f" ] || continue
    found="$(sed -n "s/^${key}=//p" "$f" | tail -n1)"
    [ -z "$found" ] || val="$found"
  done
  printf '%s' "${val:-$fallback}"
}
scheme="$(_cfg_val SERVER_SCHEME https)"
export TEST_ENVIRONMENT=dev
export O3_FACADE_URL="${O3_FACADE_URL:-${scheme}://$(_cfg_val SEKMET_PORTAL_HOSTNAME sekmet.example.org)}"
export O3_URL_DEV="${O3_URL_DEV:-${scheme}://$(_cfg_val O3_HOSTNAME sekmet-clinical.example.org)}"
export KEYCLOAK_URL_DEV="${KEYCLOAK_URL_DEV:-${scheme}://$(_cfg_val KEYCLOAK_HOSTNAME sekmet-auth.example.org)}"
export KEYCLOAK_ADMIN_URL_DEV=http://keycloak:8080
export ODOO_URL_DEV="${ODOO_URL_DEV:-${scheme}://$(_cfg_val ODOO_HOSTNAME sekmet-erp.example.org)}"
export SENAITE_URL_DEV="${SENAITE_URL_DEV:-${scheme}://$(_cfg_val SENAITE_HOSTNAME sekmet-lims.example.org)}"
export SUPERSET_URL_DEV="${SUPERSET_URL_DEV:-${scheme}://$(_cfg_val SUPERSET_HOSTNAME sekmet-analytics.example.org)}"
orthanc_enabled="${ENABLE_ORTHANC:-$(_cfg_val ENABLE_ORTHANC true)}"
if [ "$orthanc_enabled" = true ]; then
  export ORTHANC_URL_DEV="${ORTHANC_URL_DEV:-${scheme}://$(_cfg_val ORTHANC_HOSTNAME sekmet-pacs.example.org)}"
fi
export OZONE_USERNAME="$SEKMET_TEST_USERNAME"
export OZONE_PASSWORD="$SEKMET_TEST_PASSWORD"

bash "$ROOT/tools/run-ozone-e2e.sh" sekmet-branded-milestone.spec.ts
echo "SEKMET_BRANDED_MILESTONE=PASS scope=${SRX_DEPLOYMENT_SCOPE:-live} profile=$SEKMET_TEST_PROFILE clinical,erp,senaite,analytics pacs_enabled=$orthanc_enabled"
