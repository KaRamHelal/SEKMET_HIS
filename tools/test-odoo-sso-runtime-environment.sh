#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
overlay="$repo_root/ozone/ozone-docker-compose/docker-compose-odoo-sso.yml"

for required in \
  'KEYCLOAK_URL=${SERVER_SCHEME}://${KEYCLOAK_HOSTNAME}' \
  'KEYCLOAK_INTERNAL_HOST_URL=${KEYCLOAK_INTERNAL_HOST_URL}' \
  'ODOO_CLIENT_SECRET=${ODOO_CLIENT_SECRET}'
do
  grep -Fq -- "- $required" "$overlay" || {
    echo "missing Odoo runtime substitution input: $required" >&2
    exit 1
  }
done

echo "ODOO_SSO_RUNTIME_ENVIRONMENT=PASS"
