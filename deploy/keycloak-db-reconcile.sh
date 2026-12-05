#!/usr/bin/env bash
# Idempotently reconcile Keycloak's PostgreSQL state on cold and warm volumes.
set -euo pipefail

for name in POSTGRES_HOST POSTGRES_USER POSTGRES_PASSWORD KEYCLOAK_DB KEYCLOAK_DB_SCHEMA KEYCLOAK_DB_USER KEYCLOAK_DB_PASSWORD; do
  [ -n "${!name:-}" ] || { echo "missing required variable: $name" >&2; exit 2; }
done

for identifier in "$POSTGRES_USER" "$KEYCLOAK_DB" "$KEYCLOAK_DB_SCHEMA" "$KEYCLOAK_DB_USER"; do
  [[ "$identifier" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || {
    echo "unsafe PostgreSQL identifier: $identifier" >&2
    exit 2
  }
done

export PGPASSWORD="$POSTGRES_PASSWORD"

psql -v ON_ERROR_STOP=1 -h "$POSTGRES_HOST" -U "$POSTGRES_USER" -d postgres \
  --set=db_name="$KEYCLOAK_DB" \
  --set=db_schema="$KEYCLOAK_DB_SCHEMA" \
  --set=db_user="$KEYCLOAK_DB_USER" \
  --set=db_password="$KEYCLOAK_DB_PASSWORD" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN', :'db_user')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = :'db_user') \gexec
ALTER ROLE :"db_user" LOGIN PASSWORD :'db_password';

SELECT format('CREATE DATABASE %I OWNER %I', :'db_name', :'db_user')
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = :'db_name') \gexec
ALTER DATABASE :"db_name" OWNER TO :"db_user";
GRANT ALL PRIVILEGES ON DATABASE :"db_name" TO :"db_user";
SQL

psql -v ON_ERROR_STOP=1 -h "$POSTGRES_HOST" -U "$POSTGRES_USER" -d "$KEYCLOAK_DB" \
  --set=db_schema="$KEYCLOAK_DB_SCHEMA" --set=db_user="$KEYCLOAK_DB_USER" <<'SQL'
SELECT format('CREATE SCHEMA IF NOT EXISTS %I AUTHORIZATION %I', :'db_schema', :'db_user') \gexec
ALTER SCHEMA :"db_schema" OWNER TO :"db_user";
GRANT ALL ON SCHEMA :"db_schema" TO :"db_user";
SQL

echo "KEYCLOAK_DB_RECONCILE=PASS database=$KEYCLOAK_DB schema=$KEYCLOAK_DB_SCHEMA user=$KEYCLOAK_DB_USER"
