#!/usr/bin/env bash
# Manual-only reset of patient-domain data across the four authoritative stores.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE=(bash "$ROOT/deploy/srx-compose.sh")
HELPERS="$ROOT/tools/reset-egypt-v2-data"
STATE_ROOT="${SRX_STATE_ROOT:-/opt/srx-his-state}"
CONFIRM=""
CHECK_ONLY=false

usage() {
  cat <<'USAGE'
Usage: bash tools/reset-egypt-v2-data.sh --check
   or: bash tools/reset-egypt-v2-data.sh --confirm RESET-EGYPT-V2-DATA

This is a manual destructive operation. It removes patient-domain data from
OpenMRS, Odoo, SENAITE and Analytics, resets only the derived EIP CDC state,
verifies zero state and leaves the affected application services stopped.
It never starts or invokes Egyptian V2 seeding.
USAGE
}

while (($#)); do
  case "$1" in
    --check) CHECK_ONLY=true; shift ;;
    --confirm) CONFIRM="${2:-}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

[ "$CHECK_ONLY" = true ] || [ "$CONFIRM" = RESET-EGYPT-V2-DATA ] || {
  echo "refusing reset without --confirm RESET-EGYPT-V2-DATA" >&2
  exit 64
}
[ -f "$ROOT/deploy/srx-compose.sh" ] || {
  echo "data reset requires a valid repository checkout (resolved $ROOT)" >&2
  exit 78
}
[ "${SRX_DEPLOYMENT_SCOPE:-live}" = live ] || {
  echo "data reset supports the live golden scope only" >&2
  exit 78
}
for helper in openmrs-reset.sql odoo-reset.py senaite-reset.py; do
  [ -f "$HELPERS/$helper" ] || { echo "missing reset owner: $HELPERS/$helper" >&2; exit 66; }
done

env_value() { sed -n "s/^$1=//p" "$2" | tail -n1; }
ACTIVE="$STATE_ROOT/active-release.env"
[ -f "$ACTIVE" ] || { echo "active release receipt is absent: $ACTIVE" >&2; exit 69; }
ACTIVE_SOURCE="$(env_value SRX_SOURCE_REVISION "$ACTIVE")"
CURRENT_SOURCE="$(git -C "$ROOT" rev-parse HEAD)"
[ "$ACTIVE_SOURCE" = "$CURRENT_SOURCE" ] || {
  echo "active release source $ACTIVE_SOURCE differs from checkout $CURRENT_SOURCE" >&2
  exit 79
}
[ "$(git -C "$ROOT" branch --show-current)" = main ] || {
  echo "VPS checkout must be on main" >&2; exit 78;
}
[ -z "$(git -C "$ROOT" status --porcelain=v1 --untracked-files=all)" ] || {
  echo "VPS checkout is dirty" >&2; exit 86;
}

ANALYTICS_DB="$(env_value ANALYTICS_DB_NAME "$ROOT/deploy/golden.env")"

mysql_exec() {
  "${COMPOSE[@]}" exec -T -e SRX_OPENMRS_DB=openmrs mysql sh -eu -c '
    exec mariadb --default-character-set=utf8mb4 -uroot -p"$MYSQL_ROOT_PASSWORD" "$SRX_OPENMRS_DB"
  '
}

mysql_query() {
  local query="$1"
  "${COMPOSE[@]}" exec -T -e SRX_OPENMRS_DB=openmrs mysql sh -eu -c '
    exec mariadb --default-character-set=utf8mb4 -N -B -uroot -p"$MYSQL_ROOT_PASSWORD" "$SRX_OPENMRS_DB" -e "$1"
  ' sh "$query"
}

postgres_query() {
  local database="$1" query="$2"
  "${COMPOSE[@]}" exec -T -e SRX_DATABASE="$database" postgresql sh -eu -c '
    export PGPASSWORD="$POSTGRES_PASSWORD"
    exec psql -X -qAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$SRX_DATABASE" -c "$1"
  ' sh "$query"
}

senaite_count() {
  "${COMPOSE[@]}" exec -T senaite bin/instance run /dev/stdin 2>/dev/null <<'PY' | tail -n1
print(len(app["senaite"]["clients"].objectIds()))
PY
}

preflight() {
  local closure protected running
  running="$("${COMPOSE[@]}" ps --services --status running)"
  for service in mysql postgresql odoo senaite; do
    grep -Fxq "$service" <<<"$running" || {
      echo "reset preflight requires running service: $service" >&2; return 1;
    }
  done
  closure="$(mysql_query "
    WITH RECURSIVE patient_owned(table_name) AS (
      SELECT CAST('patient' AS CHAR(64))
      UNION
      SELECT CAST(fk.TABLE_NAME AS CHAR(64))
      FROM information_schema.KEY_COLUMN_USAGE fk
      JOIN patient_owned parent ON parent.table_name=fk.REFERENCED_TABLE_NAME
      WHERE fk.CONSTRAINT_SCHEMA=DATABASE()
        AND fk.REFERENCED_TABLE_SCHEMA=DATABASE()
    )
    SELECT CONCAT(COUNT(*),'|',MAX(CHAR_LENGTH(table_name))) FROM patient_owned")"
  [[ "$closure" =~ ^[0-9]+\|[0-9]+$ ]] && [ "${closure##*|}" -le 64 ] || {
    echo "invalid patient-owned closure: $closure" >&2; return 1;
  }
  protected="$(mysql_query "
    SELECT COUNT(*) FROM patient p
    WHERE EXISTS (SELECT 1 FROM users u WHERE u.person_id=p.patient_id)
       OR EXISTS (SELECT 1 FROM provider pr WHERE pr.person_id=p.patient_id)")"
  [ "$protected" = 0 ] || {
    echo "patient person is also owned by users/providers; reset refused" >&2; return 1;
  }
  printf 'EGYPT_V2_RESET_PREFLIGHT=PASS closure_tables=%s longest_table=%s protected_people=0\n' \
    "${closure%%|*}" "${closure##*|}"
}

python3 "$ROOT/tools/check-seed-data.py"
"${COMPOSE[@]}" config >/dev/null
if [ "$CHECK_ONLY" = false ]; then
  mkdir -p "$STATE_ROOT/manual-backups"
  exec 9>"$STATE_ROOT/reset-egypt-v2-data.lock"
  flock -n 9 || { echo "another Egyptian V2 data reset owns the lock" >&2; exit 75; }
fi
preflight
[ "$CHECK_ONLY" = false ] || exit 0

timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP="$STATE_ROOT/manual-backups/pre-v2-reset-$timestamp"
install -d -m 0700 "$BACKUP"
echo "RESET_BACKUP=$BACKUP"

MUTATION_STARTED=false
reset_failure() {
  rc=$?
  trap - ERR EXIT
  if [ "$MUTATION_STARTED" = true ]; then
    "${COMPOSE[@]}" stop proxy demo-data openmrs odoo senaite fhir-odoo \
      eip-odoo-openmrs eip-openmrs-senaite analytics analytics-connect >/dev/null 2>&1 || true
    echo "RESET_DATA_FAILURE=STOPPED rc=$rc backup=$BACKUP action=inspect-or-restore" >&2
  fi
  exit "$rc"
}
trap reset_failure ERR EXIT

# Close public writes and CDC consumers before the same-window snapshot. Odoo
# and SENAITE stay internal and running only long enough to execute their owner
# reset APIs.
"${COMPOSE[@]}" stop proxy demo-data openmrs fhir-odoo \
  eip-odoo-openmrs eip-openmrs-senaite analytics analytics-connect

"${COMPOSE[@]}" exec -T mysql sh -eu -c '
  exec mariadb-dump -uroot -p"$MYSQL_ROOT_PASSWORD" --all-databases \
    --single-transaction --routines --events
' | gzip -9 >"$BACKUP/mysql-all.sql.gz"
"${COMPOSE[@]}" exec -T postgresql sh -eu -c '
  export PGPASSWORD="$POSTGRES_PASSWORD"
  exec pg_dumpall -U "$POSTGRES_USER"
' | gzip -9 >"$BACKUP/postgresql-all.sql.gz"
"${COMPOSE[@]}" exec -T odoo tar -C /var/lib/odoo -czf - filestore >"$BACKUP/odoo-filestore.tgz"
"${COMPOSE[@]}" exec -T senaite tar -C /home/senaite/senaitelims -czf - blobstorage >"$BACKUP/senaite-blobs.tgz"
"${COMPOSE[@]}" run --rm --no-deps --entrypoint tar eip-odoo-openmrs \
  -C / -czf - eip-home >"$BACKUP/eip-odoo-home.tgz"
"${COMPOSE[@]}" run --rm --no-deps --entrypoint tar eip-openmrs-senaite \
  -C / -czf - eip-home >"$BACKUP/eip-senaite-home.tgz"
cp "$ACTIVE" "$BACKUP/active-release.env"
"${COMPOSE[@]}" release-status --json >"$BACKUP/release-status.json" || true
(cd "$BACKUP" && sha256sum -- * >SHA256SUMS && sha256sum -c SHA256SUMS)

MUTATION_STARTED=true
mysql_exec <"$HELPERS/openmrs-reset.sql"
"${COMPOSE[@]}" exec -T odoo sh -eu -c '
  exec python3 /opt/odoo/odoo-bin shell \
    --config /etc/odoo/odoo.conf --without-demo=all \
    -d "${ODOO_DB_NAME:-odoo}" \
    --db_host "${HOST:-postgresql}" --db_port "${PORT:-5432}" \
    --db_user "$USER" --db_password "$PASSWORD" --no-http
' <"$HELPERS/odoo-reset.py"
"${COMPOSE[@]}" exec -T senaite bin/instance run /dev/stdin <"$HELPERS/senaite-reset.py"

postgres_query "$ANALYTICS_DB" \
  'TRUNCATE appointments, conditions, encounter_diagnoses, encounters, observations, orders, patient_programs, patients, sale_order_lines, visits;'

# CDC state is derived from the four stores. Recreate its two dedicated
# management databases and clear the mounted offset/history homes only inside
# this explicitly confirmed offline reset. There is no queue polling or replay.
"${COMPOSE[@]}" exec -T mysql sh -eu -c '
  valid_identity() {
    case "$1" in
      ""|*[!A-Za-z0-9_]*) return 1 ;;
      *) return 0 ;;
    esac
  }
  reset_db() {
    db="$1"; user="$2"
    valid_identity "$db" && valid_identity "$user" || {
      echo "unsafe EIP database identity" >&2; exit 64;
    }
    mariadb -uroot -p"$MYSQL_ROOT_PASSWORD" <<SQL
DROP DATABASE IF EXISTS \`$db\`;
CREATE DATABASE \`$db\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
GRANT ALL PRIVILEGES ON \`$db\`.* TO '\''$user'\''@'\''%'\'';
SQL
  }
  reset_db "$EIP_DB_NAME_ODOO" "$EIP_DB_USER_ODOO"
  reset_db "$EIP_DB_NAME_SENAITE" "$EIP_DB_USER_SENAITE"
'
for service in eip-odoo-openmrs eip-openmrs-senaite; do
  "${COMPOSE[@]}" run --rm --no-deps --entrypoint sh "$service" -eu -c \
    'find /eip-home -mindepth 1 -maxdepth 1 -delete; test -z "$(find /eip-home -mindepth 1 -maxdepth 1 -print -quit)"'
done

openmrs_count="$(mysql_query 'SELECT COUNT(*) FROM patient')"
odoo_count="$(postgres_query odoo 'SELECT count(*) FROM res_partner WHERE srx_openmrs_patient_uuid IS NOT NULL')"
senaite_clients="$(senaite_count)"
analytics_count="$(postgres_query "$ANALYTICS_DB" 'SELECT count(*) FROM patients')"
[ "$openmrs_count|$odoo_count|$senaite_clients|$analytics_count" = "0|0|0|0" ] || {
  echo "reset verification failed: openmrs|odoo|senaite|analytics=$openmrs_count|$odoo_count|$senaite_clients|$analytics_count" >&2
  exit 70
}

"${COMPOSE[@]}" stop odoo senaite >/dev/null
trap - ERR EXIT
printf 'EGYPT_V2_DATA_RESET=PASS openmrs=0 odoo=0 senaite=0 analytics=0 eip_state=empty backup=%s services=stopped\n' "$BACKUP"
