#!/usr/bin/env bash
# Manual-only trigger for the source-built Ozone Egyptian V2 seed.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE=(bash "$ROOT/deploy/srx-compose.sh")
SCOPE="${SRX_DEPLOYMENT_SCOPE:-live}"
case "$SCOPE" in
  live) STATE_ROOT="${SRX_STATE_ROOT:-/opt/srx-his-state}" ;;
  *) echo "Egyptian V2 seed scope must be live" >&2; exit 78 ;;
esac
CONFIRM=""

usage() {
  echo "usage: bash tools/seed-egypt-v2.sh --confirm SEED-EGYPT-V2" >&2
}
while (($#)); do
  case "$1" in
    --confirm) CONFIRM="${2:-}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done
[ "$CONFIRM" = SEED-EGYPT-V2 ] || {
  echo "refusing seed without --confirm SEED-EGYPT-V2" >&2; exit 64;
}
[ -f "$ROOT/deploy/srx-compose.sh" ] || {
  echo "Egyptian V2 seed requires a valid repository checkout" >&2; exit 78;
}
env_value() { sed -n "s/^$1=//p" "$2" | tail -n1; }
ACTIVE="$STATE_ROOT/active-release.env"
[ -f "$ACTIVE" ] || { echo "active release receipt is absent" >&2; exit 69; }
CURRENT_SOURCE="$(git -C "$ROOT" rev-parse HEAD)"
[ "$(env_value SRX_SOURCE_REVISION "$ACTIVE")" = "$CURRENT_SOURCE" ] || {
  echo "active release and checkout source differ" >&2; exit 79;
}
[ "$(git -C "$ROOT" branch --show-current)" = main ] || {
  echo "VPS checkout must be on main" >&2; exit 78;
}
[ -z "$(git -C "$ROOT" status --porcelain=v1 --untracked-files=all)" ] || {
  echo "VPS checkout is dirty" >&2; exit 86;
}

TARGET="$(env_value NUMBER_OF_DEMO_PATIENTS "$ROOT/deploy/golden.env")"
ANALYTICS_DB="$(env_value ANALYTICS_DB_NAME "$ROOT/deploy/golden.env")"
[ "$TARGET" = 25 ] || { echo "Egyptian V2 requires exactly 25 patients" >&2; exit 65; }

exec 9>"$STATE_ROOT/seed-egypt-v2.lock"
flock -n 9 || { echo "another Egyptian V2 seed trigger owns the lock" >&2; exit 75; }

python3 "$ROOT/tools/check-seed-data.py"

require_ready() {
  local service="$1" cid state health
  cid="$("${COMPOSE[@]}" ps -a -q "$service" | tail -n1)"
  [ -n "$cid" ] || { echo "required service has no container: $service" >&2; return 1; }
  state="$(docker inspect -f '{{.State.Status}}' "$cid")"
  health="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$cid")"
  [ "$state" = running ] && { [ "$health" = none ] || [ "$health" = healthy ]; } || {
    echo "required service is not ready: $service state=$state health=$health" >&2; return 1;
  }
}
for service in openmrs odoo senaite analytics analytics-connect eip-odoo-openmrs eip-openmrs-senaite; do
  require_ready "$service"
done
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

openmrs_count="$(mysql_query 'SELECT COUNT(*) FROM patient WHERE voided=0')"
demo_count="$(mysql_query "SELECT COUNT(DISTINCT p.patient_id) FROM patient p JOIN person_attribute pa ON pa.person_id=p.patient_id AND pa.voided=0 JOIN person_attribute_type t ON t.person_attribute_type_id=pa.person_attribute_type_id WHERE p.voided=0 AND t.name='demo_patient' AND pa.value='true'")"
odoo_count="$(postgres_query odoo 'SELECT count(*) FROM res_partner WHERE srx_openmrs_patient_uuid IS NOT NULL')"
senaite_clients="$(senaite_count)"
analytics_count="$(postgres_query "$ANALYTICS_DB" 'SELECT count(*) FROM patients')"
state="$demo_count|$openmrs_count|$odoo_count|$senaite_clients|$analytics_count"

cdc_state() {
  local service="$1"
  "${COMPOSE[@]}" exec -T "$service" sh -eu -c '
    file_state() {
      if [ ! -e "$1" ]; then printf absent
      elif [ -s "$1" ]; then printf present
      else printf empty
      fi
    }
    printf "%s|%s\n" \
      "$(file_state /eip-home/.offsets.txt)" \
      "$(file_state /eip-home/.history.txt)"
  ' | tail -n1
}

odoo_cdc="$(cdc_state eip-odoo-openmrs)"
senaite_cdc="$(cdc_state eip-openmrs-senaite)"
odoo_offset="${odoo_cdc%%|*}"
odoo_history="${odoo_cdc#*|}"
senaite_offset="${senaite_cdc%%|*}"
senaite_history="${senaite_cdc#*|}"
[ "$odoo_history|$senaite_history" = "present|present" ] || {
  echo "EIP schema history is not established: odoo=$odoo_cdc senaite=$senaite_cdc" >&2
  exit 70
}

if [ "$demo_count" = "$TARGET" ]; then
  [ "$odoo_offset|$senaite_offset" = "present|present" ] || {
    echo "complete V2 state requires established EIP offsets: odoo=$odoo_cdc senaite=$senaite_cdc" >&2
    exit 70
  }
  bash "$ROOT/tools/verify-egypt-v2-runtime.sh"
  echo "EGYPT_V2_SEED=UNCHANGED reason=already-complete"
  exit 0
fi
[ "$demo_count" = 0 ] || {
  echo "seed refuses partial demo cohort: demo|openmrs|odoo|senaite|analytics=$state" >&2
  exit 70
}
echo "EGYPT_V2_SEED_PREFLIGHT=PASS demo_patients=0 retained_non_demo_patients=$openmrs_count odoo_partners=$odoo_count senaite_clients=$senaite_clients analytics_patients=$analytics_count"
case "$odoo_offset|$senaite_offset" in
  absent\|absent|present\|present) ;;
  *)
    echo "empty demo cohort has asymmetric or invalid EIP offsets: odoo=$odoo_cdc senaite=$senaite_cdc" >&2
    exit 70
    ;;
esac

# Explicit service targeting activates the manual-seed profile. --rm prevents a
# stopped seed container from becoming part of future restart behavior.
"${COMPOSE[@]}" run --rm --no-deps demo-data
# The native endpoint schedules an OpenMRS task. Its HTTP response and this
# one-shot's exit do not prove that the task or the EIPs completed.
bash "$ROOT/tools/verify-egypt-v2-runtime.sh" --wait
echo "EGYPT_V2_SEED=PASS patients=$TARGET verification=complete"
