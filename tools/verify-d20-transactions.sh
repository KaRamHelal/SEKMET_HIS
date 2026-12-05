#!/usr/bin/env bash
# Applicable cross-system browser/transaction flows for the active D20 surface.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="${ENV_FILE:-/run/srx-his/secrets/application.env}"
[ -f "$ENV_FILE" ] || { echo "missing $ENV_FILE" >&2; exit 1; }

env_value() { grep -m1 -E "^$1=" "$2" | cut -d= -f2-; }
keycloak_user="$(env_value KEYCLOAK_USER "$ROOT/ozone/ozone-docker-compose/.env")"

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
export KEYCLOAK_USERNAME="${KEYCLOAK_USERNAME:-$keycloak_user}"
export KEYCLOAK_PASSWORD="${KEYCLOAK_PASSWORD:-$(env_value KEYCLOAK_PASSWORD "$ENV_FILE")}"
[ -n "$KEYCLOAK_USERNAME" ] && [ -n "$KEYCLOAK_PASSWORD" ] || {
  echo "Keycloak master-admin credential is absent from its canonical source" >&2
  exit 2
}
export SEKMET_TEST_USERNAME="${SEKMET_TEST_USERNAME:-sekmettest}"
export SEKMET_TEST_PASSWORD="${SEKMET_TEST_PASSWORD:-$(env_value SEKMET_TEST_PASSWORD "$ENV_FILE")}"
[ -n "$SEKMET_TEST_PASSWORD" ] || {
  echo "golden-test credential is absent from the runtime environment" >&2
  exit 2
}
export OZONE_USERNAME="${OZONE_USERNAME:-$SEKMET_TEST_USERNAME}"
export OZONE_PASSWORD="${OZONE_PASSWORD:-$SEKMET_TEST_PASSWORD}"
# Cash is collected by the protected hospital administrator, whose own cash
# session the release opens (HIS-0020 D172, D225); golden-test holds none.
# shellcheck source=sekmet-access-profiles.sh
source "$ROOT/tools/sekmet-access-profiles.sh"
export SRX_E2E_CASHIER_USERNAME="${SRX_E2E_CASHIER_USERNAME:-$(sekmet_profile_username hospital-admin)}"
export SRX_E2E_CASHIER_PASSWORD="${SRX_E2E_CASHIER_PASSWORD:-$(env_value "$(sekmet_profile_password_variable hospital-admin)" "$ENV_FILE")}"
[ -n "$SRX_E2E_CASHIER_PASSWORD" ] || {
  echo "hospital-admin credential is absent from the runtime environment" >&2
  exit 1
}
# Hospital administration pages are accepted as the hospital administrator (HIS-0034).
export SEKMET_HOSPITAL_ADMIN_USERNAME="${SEKMET_HOSPITAL_ADMIN_USERNAME:-$(sekmet_profile_username hospital-admin)}"
export SEKMET_HOSPITAL_ADMIN_PASSWORD="${SEKMET_HOSPITAL_ADMIN_PASSWORD:-$(env_value "$(sekmet_profile_password_variable hospital-admin)" "$ENV_FILE")}"
export ODOO_USERNAME="${ODOO_USERNAME:-admin}"
export ODOO_PASSWORD="${ODOO_PASSWORD:-$(env_value ODOO_PASSWORD "$ENV_FILE")}"

default_flows=(
  keycloak-openmrs-flows.spec.ts
  keycloak-odoo-flows.spec.ts
  keycloak-senaite-flows.spec.ts
  openmrs-superset-flows.spec.ts
  odoo-openmrs-flows.spec.ts
  openmrs-senaite-flows.spec.ts
)
orthanc_enabled="${ENABLE_ORTHANC:-$(_cfg_val ENABLE_ORTHANC true)}"
if [ "$orthanc_enabled" = true ]; then
  export ORTHANC_URL_DEV="${ORTHANC_URL_DEV:-${scheme}://$(_cfg_val ORTHANC_HOSTNAME sekmet-pacs.example.org)}"
  default_flows+=(openmrs-orthanc-flows.spec.ts)
fi

if [ "$#" -gt 0 ]; then
  flows=("$@")
else
  flows=("${default_flows[@]}")
fi
if [ "$orthanc_enabled" != true ]; then
  for flow in "${flows[@]}"; do
    [ "$flow" != openmrs-orthanc-flows.spec.ts ] || {
      echo "openmrs-orthanc-flows.spec.ts requires ENABLE_ORTHANC=true" >&2
      exit 2
    }
  done
fi
bash "$ROOT/tools/run-ozone-e2e.sh" "${flows[@]}"
echo "D20_TRANSACTIONS=PASS scope=${SRX_DEPLOYMENT_SCOPE:-live} flows=${#flows[@]} active SSO, clinical, analytics, laboratory and financial flows; pacs_enabled=$orthanc_enabled"
