#!/usr/bin/env bash
# Idempotently provision Superset and analytics databases on cold or warm data.
set -euo pipefail

required=(
  POSTGRES_HOST POSTGRES_USER POSTGRES_PASSWORD
  SUPERSET_DB SUPERSET_DB_USER SUPERSET_DB_PASSWORD
  ANALYTICS_DB_NAME ANALYTICS_DB_USER ANALYTICS_DB_PASSWORD
  ODOO_DATABASE ODOO_ANALYTICS_TABLES_PATH
)
for name in "${required[@]}"; do
  [ -n "${!name:-}" ] || { echo "missing required variable: $name" >&2; exit 2; }
done

for identifier in \
  "$POSTGRES_USER" "$SUPERSET_DB" "$SUPERSET_DB_USER" \
  "$ANALYTICS_DB_NAME" "$ANALYTICS_DB_USER" "$ODOO_DATABASE"; do
  [[ "$identifier" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || {
    echo "unsafe PostgreSQL identifier: $identifier" >&2
    exit 2
  }
done

export PGPASSWORD="$POSTGRES_PASSWORD"

admin_query() {
  local database="$1"
  shift
  psql -X -qAt -v ON_ERROR_STOP=1 \
    -h "$POSTGRES_HOST" -U "$POSTGRES_USER" -d "$database" "$@"
}

reconcile_database() {
  local database="$1" user="$2" password="$3"
  psql -v ON_ERROR_STOP=1 -h "$POSTGRES_HOST" -U "$POSTGRES_USER" -d postgres \
    --set=db_name="$database" --set=db_user="$user" --set=db_password="$password" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN', :'db_user')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = :'db_user') \gexec
ALTER ROLE :"db_user" LOGIN PASSWORD :'db_password';

SELECT format('CREATE DATABASE %I OWNER %I', :'db_name', :'db_user')
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = :'db_name') \gexec
ALTER DATABASE :"db_name" OWNER TO :"db_user";
GRANT ALL PRIVILEGES ON DATABASE :"db_name" TO :"db_user";
SQL

  psql -v ON_ERROR_STOP=1 -h "$POSTGRES_HOST" -U "$POSTGRES_USER" -d "$database" \
    --set=db_user="$user" <<'SQL'
ALTER SCHEMA public OWNER TO :"db_user";
GRANT ALL ON SCHEMA public TO :"db_user";
SQL
}

reconcile_database "$SUPERSET_DB" "$SUPERSET_DB_USER" "$SUPERSET_DB_PASSWORD"
reconcile_database "$ANALYTICS_DB_NAME" "$ANALYTICS_DB_USER" "$ANALYTICS_DB_PASSWORD"

[[ "$ODOO_ANALYTICS_TABLES_PATH" = /* ]] || {
  echo "Odoo Analytics table-definition path must be absolute" >&2
  exit 2
}
[ -d "$ODOO_ANALYTICS_TABLES_PATH" ] || {
  echo "missing Odoo Analytics table definitions: $ODOO_ANALYTICS_TABLES_PATH" >&2
  exit 2
}

odoo_tables=()
while IFS= read -r definition; do
  table="${definition##*/}"
  table="${table%.sql}"
  [[ "$table" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || {
    echo "unsafe Odoo Analytics table definition: $definition" >&2
    exit 2
  }
  odoo_tables+=("$table")
done < <(find "$ODOO_ANALYTICS_TABLES_PATH" -maxdepth 1 -type f -name '*.sql' -print | sort)
[ "${#odoo_tables[@]}" -gt 0 ] || {
  echo "no Odoo Analytics table definitions found" >&2
  exit 2
}

for table in "${odoo_tables[@]}"; do
  relation_count="$(admin_query "$ODOO_DATABASE" --set=table_name="$table" <<'SQL'
SELECT count(*) FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relname=:'table_name' AND c.relkind IN ('r','p');
SQL
)"
  [ "$relation_count" = 1 ] || {
    echo "declared Odoo Analytics source table is missing: public.$table" >&2
    exit 1
  }
  replica_identity="$(admin_query "$ODOO_DATABASE" --set=table_name="$table" <<'SQL'
SELECT c.relreplident FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relname=:'table_name';
SQL
)"
  if [ "$replica_identity" != f ]; then
    admin_query "$ODOO_DATABASE" -c "ALTER TABLE public.\"$table\" REPLICA IDENTITY FULL"
    replica_identity="$(admin_query "$ODOO_DATABASE" --set=table_name="$table" <<'SQL'
SELECT c.relreplident FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relname=:'table_name';
SQL
)"
  fi
  [ "$replica_identity" = f ] || {
    echo "Odoo Analytics source table lacks FULL replica identity: public.$table=$replica_identity" >&2
    exit 1
  }
done

removed_orphans=0
projection_state="absent-cold"
if [ "$(admin_query "$ANALYTICS_DB_NAME" -c "SELECT to_regclass('public.sale_order_lines') IS NOT NULL")" = t ]; then
  projection_state="retained"
  reconcile_dir="$(mktemp -d)"
  target_ids="$reconcile_dir/target-ids"
  source_ids="$reconcile_dir/source-ids"
  orphan_ids="$reconcile_dir/orphan-ids"
  trap 'rm -f -- "${target_ids:-}" "${source_ids:-}" "${orphan_ids:-}"; rmdir -- "${reconcile_dir:-}" 2>/dev/null || true' EXIT
  # Snapshot the derived keys first. A source row necessarily exists before
  # Flink can materialize it, so a concurrent new projection cannot enter this
  # bounded deletion set after the snapshot.
  admin_query "$ANALYTICS_DB_NAME" \
    -c "COPY (SELECT sale_order_line_id::bigint FROM public.sale_order_lines) TO STDOUT" \
    | LC_ALL=C sort -u >"$target_ids"
  admin_query "$ODOO_DATABASE" \
    -c "COPY (SELECT id::bigint FROM public.sale_order_line) TO STDOUT" \
    | LC_ALL=C sort -u >"$source_ids"
  LC_ALL=C comm -23 "$target_ids" "$source_ids" >"$orphan_ids"
  removed_orphans="$(admin_query "$ANALYTICS_DB_NAME" <<SQL
BEGIN;
CREATE TEMP TABLE srx_orphan_sale_order_line_ids (
  id bigint PRIMARY KEY
) ON COMMIT DROP;
\copy srx_orphan_sale_order_line_ids (id) FROM '$orphan_ids'
WITH removed AS (
  DELETE FROM public.sale_order_lines AS target
  WHERE EXISTS (
    SELECT 1 FROM srx_orphan_sale_order_line_ids AS orphan
    WHERE orphan.id = target.sale_order_line_id
  )
  RETURNING 1
)
SELECT count(*) FROM removed;
COMMIT;
SQL
)"
  rm -f -- "$target_ids" "$source_ids" "$orphan_ids"
  rmdir -- "$reconcile_dir"
  trap - EXIT
  [[ "$removed_orphans" =~ ^[0-9]+$ ]] || {
    echo "invalid Analytics orphan reconciliation result: $removed_orphans" >&2
    exit 1
  }
fi

echo "ANALYTICS_DB_RECONCILE=PASS databases=$SUPERSET_DB,$ANALYTICS_DB_NAME"
echo "ANALYTICS_ODOO_RECONCILE=PASS replica_tables=${#odoo_tables[@]} removed_orphans=$removed_orphans projection=$projection_state"
