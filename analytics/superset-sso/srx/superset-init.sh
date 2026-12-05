#!/usr/bin/env bash
# Idempotent Mekom-compatible Superset initialization for cold and warm volumes.
set -euo pipefail

: "${ADMIN_USERNAME:?ADMIN_USERNAME is required}"
: "${ADMIN_PASSWORD:?ADMIN_PASSWORD is required}"
: "${ANALYTICS_DATASOURCE_NAME:?ANALYTICS_DATASOURCE_NAME is required}"
: "${ANALYTICS_DB_USER:?ANALYTICS_DB_USER is required}"
: "${ANALYTICS_DB_PASSWORD:?ANALYTICS_DB_PASSWORD is required}"
: "${ANALYTICS_DB_HOST:?ANALYTICS_DB_HOST is required}"
: "${ANALYTICS_DB_PORT:?ANALYTICS_DB_PORT is required}"
: "${ANALYTICS_DB_NAME:?ANALYTICS_DB_NAME is required}"

superset db upgrade

# create-admin is idempotent in Superset 4.0.1 when the username exists. The
# explicit reset also reconciles a rotated secret on a retained metadata DB.
superset fab create-admin \
  --username "$ADMIN_USERNAME" \
  --firstname Superset \
  --lastname Admin \
  --email admin@superset.local \
  --password "$ADMIN_PASSWORD" || true
superset fab reset-password \
  --username "$ADMIN_USERNAME" \
  --password "$ADMIN_PASSWORD"

superset init

if [ "${SUPERSET_LOAD_EXAMPLES:-no}" = yes ]; then
  superset load_examples
fi

[ -f /dashboards/metadata.yaml ] || {
  echo "missing versioned Superset dashboard bundle: /dashboards/metadata.yaml" >&2
  exit 1
}
# import-directory catches per-asset failures, logs them and still exits 0. A
# release therefore reported SUPERSET_INIT=PASS with an empty Superset: three
# datasets missing database_uuid and version aborted the whole bundle, so no
# dashboard, chart or dataset landed and the analytics workplace opened blank.
# Fail closed on the import instead of reporting success over it.
superset_import_log="$(superset import-directory /dashboards -f -o 2>&1)"
printf '%s\n' "$superset_import_log"
if printf '%s' "$superset_import_log" | grep -q "An error occurred"; then
  echo "SUPERSET_INIT=FAIL reason=dashboard-import" >&2
  exit 1
fi
superset set_database_uri \
  --database_name "$ANALYTICS_DATASOURCE_NAME" \
  --uri "postgresql://${ANALYTICS_DB_USER}:${ANALYTICS_DB_PASSWORD}@${ANALYTICS_DB_HOST}:${ANALYTICS_DB_PORT}/${ANALYTICS_DB_NAME}"
python /app/hospital_admin_role.py

echo "SUPERSET_INIT=PASS admin=$ADMIN_USERNAME datasource=$ANALYTICS_DATASOURCE_NAME"
