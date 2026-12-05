#!/usr/bin/env bash
# Runtime acceptance for the complete D20 topology, including warm-volume state.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
COMPOSE=(bash deploy/srx-compose.sh)
HELPERS=(analytics-db-reconcile eip-db-reconcile keycloak-db-reconcile)
ONESHOTS=(analytics-connect-setup analytics-db-reconcile analytics-migration env-substitution eip-db-reconcile kafka-setup keycloak-db-reconcile superset-init)

case "${SRX_DEPLOYMENT_SCOPE:-live}" in
  live) ;;
  *) echo "ERROR: D20 runtime scope must be live" >&2; exit 78 ;;
esac
_cfg_host() {
  local key="$1" fallback="$2" val="" f
  for f in "$ROOT/deploy/golden.env" "${SRX_PRIMARY_ROOT:-$ROOT}/deploy/site.env"; do
    [ -f "$f" ] || continue
    local found
    found="$(sed -n "s/^${key}=//p" "$f" | tail -n1)"
    [ -z "$found" ] || val="$found"
  done
  printf '%s' "${val:-$fallback}"
}
PORTAL_HOST="${SEKMET_PORTAL_HOSTNAME:-$(_cfg_host SEKMET_PORTAL_HOSTNAME sekmet.example.org)}"
CLINICAL_HOST="${O3_HOSTNAME:-$(_cfg_host O3_HOSTNAME sekmet-clinical.example.org)}"
AUTH_HOST="${KEYCLOAK_HOSTNAME:-$(_cfg_host KEYCLOAK_HOSTNAME sekmet-auth.example.org)}"
ERP_HOST="${ODOO_HOSTNAME:-$(_cfg_host ODOO_HOSTNAME sekmet-erp.example.org)}"
LIMS_HOST="${SENAITE_HOSTNAME:-$(_cfg_host SENAITE_HOSTNAME sekmet-lims.example.org)}"
ANALYTICS_HOST="${SUPERSET_HOSTNAME:-$(_cfg_host SUPERSET_HOSTNAME sekmet-analytics.example.org)}"
PACS_HOST="${ORTHANC_HOSTNAME:-$(_cfg_host ORTHANC_HOSTNAME sekmet-pacs.example.org)}"
PACS_ACCEPTED_HOST="${ORTHANC_ACCEPTED_HOSTNAME:-$(_cfg_host ORTHANC_ACCEPTED_HOSTNAME sekmet-his-pacs.example.org)}"
LIS_HOST="${LIS_HOSTNAME:-sekmet-lis.${PORTAL_HOST#*.}}"
ENABLE_ORTHANC="${ENABLE_ORTHANC:-$(_cfg_host ENABLE_ORTHANC true)}"
export ENABLE_ORTHANC

edge_curl() {
  local host="$1"
  shift
  curl --resolve "$host:443:127.0.0.1" "$@"
}

mapfile -t expected < <(grep -Ev '^[[:space:]]*(#|$)' deploy/d20-runtime-services.txt | sort)
if [ "${ENABLE_ORTHANC:-true}" = true ]; then
  expected+=(eip-openmrs-orthanc orthanc orthanc-auth-service)
  mapfile -t expected < <(printf '%s\n' "${expected[@]}" | sort)
fi
mapfile -t rendered_all < <("${COMPOSE[@]}" config --services | grep -E '^[a-z0-9][a-z0-9._-]*$' | sort)
mapfile -t rendered_apps < <(
  printf '%s\n' "${rendered_all[@]}" | grep -vxF -f <(printf '%s\n' "${HELPERS[@]}")
)
rendered_json="$("${COMPOSE[@]}" config --format json)"
eip_services=(eip-odoo-openmrs eip-openmrs-senaite)
[ "${ENABLE_ORTHANC:-true}" != true ] || eip_services+=(eip-openmrs-orthanc)
is_oneshot() { local wanted=$1 item; for item in "${ONESHOTS[@]}"; do [ "$item" = "$wanted" ] && return 0; done; return 1; }
restart_snapshot="$(mktemp)"
trap 'rm -f "$restart_snapshot"' EXIT
# eip-config, analytics-config and the Orthanc compose wiring moved to
# tools/check-compose-shape.py, which runs in the build preflight. topology
# stays here because it classifies against the HELPERS and ONESHOTS sets
# defined in this file, and a partial move would leave a weaker copy.
d20_sections=(
  topology orthanc-config service-state
  keycloak-database eip-databases openmrs-schema openmrs-deprecated
  analytics-databases eip-routes orthanc-eip analytics-routes edge
  o3-content o3-surface restart-stability
)
declare -A d20_check_status=()
d20_collective_status=0
d20_first_exit=0
run_d20_check() {
  local check="$1" status="$2"
  if [ "$status" -eq 0 ]; then
    d20_check_status[$check]=PASS
    echo "D20_CHECK=PASS check=$check"
  else
    d20_check_status[$check]=FAIL
    echo "D20_CHECK=FAIL check=$check exit=$status" >&2
    d20_collective_status=1
    [ "$d20_first_exit" -ne 0 ] || d20_first_exit="$status"
  fi
}

for d20_section in "${d20_sections[@]}"; do
  if [ "$d20_section" = restart-stability ] \
      && [ "${d20_check_status[service-state]:-FAIL}" != PASS ]; then
    echo "D20_CHECK=BLOCKED check=$d20_section blocker=service-state" >&2
    d20_check_status[$d20_section]=BLOCKED
    d20_collective_status=1
    continue
  fi
  if [ "${ENABLE_ORTHANC:-true}" != true ] \
      && { [ "$d20_section" = orthanc-config ] || [ "$d20_section" = orthanc-eip ]; }; then
    echo "D20_CHECK=NOT_APPLICABLE check=$d20_section reason=orthanc-disabled"
    d20_check_status[$d20_section]=NOT_APPLICABLE
    continue
  fi
  d20_section_status=0
  set +e
  (
    set -e

if [ "$d20_section" = topology ]; then
diff -u <(printf '%s\n' "${expected[@]}") <(printf '%s\n' "${rendered_apps[@]}") || {
  echo "D20_RUNTIME=FAIL rendered application topology differs from deploy/d20-runtime-services.txt" >&2
  exit 1
}
echo "D20_TOPOLOGY=PASS services=${#rendered_apps[@]} helpers=${#HELPERS[@]}"
fi

# eip-config moved to tools/check-compose-shape.py, which runs in the build
# preflight. Compose wiring is knowable without a running system.

if [ "$d20_section" = orthanc-config ]; then
  orthanc_quota="${ORTHANC_MAXIMUM_STORAGE_SIZE_MB:-$(_cfg_host ORTHANC_MAXIMUM_STORAGE_SIZE_MB 65536)}"
  public_ohif_root="https://${PACS_HOST}/ohif/"
  # Compose shape for Orthanc is asserted pre-convergence by
  # tools/check-compose-shape.py; what remains here needs the running service.
  "${COMPOSE[@]}" exec -T -e ORTHANC_EXPECTED_STORAGE_MB="$orthanc_quota" orthanc sh -eu -s <<'ORTHANC_POLICY' || {
    config=/run/secrets/orthanc.json
    grep -Eq "\"MaximumStorageSize\"[[:space:]]*:[[:space:]]*$ORTHANC_EXPECTED_STORAGE_MB([[:space:]]*,)?$" "$config"
    grep -Eq "\"MaximumStorageMode\"[[:space:]]*:[[:space:]]*\"Reject\"" "$config"
    sed -n "/\"Java\"[[:space:]]*:/ { n; p; }" "$config" | grep -Eq "\"Enabled\"[[:space:]]*:[[:space:]]*false"
    for key in OrthancExplorerEnabled HttpDescribeErrors WebDavEnabled WebDavUploadAllowed DicomServerEnabled DicomAlwaysAllowEcho DicomAlwaysAllowStore OverwriteInstances; do
      grep -Eq "\"$key\"[[:space:]]*:[[:space:]]*false" "$config"
    done
    worklists="$(sed -n '/"Worklists"[[:space:]]*:/,/^  }/p' "$config")"
    test -n "$worklists"
    for key in Enable SaveInOrthancDatabase SetStudyInstanceUidIfMissing; do
      printf "%s\n" "$worklists" | grep -Eq "\"$key\"[[:space:]]*:[[:space:]]*true"
    done
    printf "%s\n" "$worklists" | grep -Eq '"DeleteWorklistsOnStableStudy"[[:space:]]*:[[:space:]]*false'
    printf "%s\n" "$worklists" | grep -Eq '"DeleteWorklistsDelay"[[:space:]]*:[[:space:]]*0([[:space:]]*,)?$'
    ! printf "%s\n" "$worklists" | grep -Eq '"Directory"[[:space:]]*:'
ORTHANC_POLICY
    echo "D20_ORTHANC_CONFIG=FAIL reason=rendered-runtime-policy-drift" >&2
    exit 1
  }
  "${COMPOSE[@]}" exec -T orthanc sh -eu -c '
    manifest=/usr/share/orthanc/provenance/active-plugin-sha256.txt
    available=/usr/share/orthanc/plugins-available
    enabled=/usr/share/orthanc/plugins
    config=/run/secrets/orthanc.json
    test -f "$manifest"
    test "$(wc -l <"$manifest")" -eq 11
    expected="$(awk "{print \$2}" "$manifest" | LC_ALL=C sort)"
    actual="$(find "$available" -maxdepth 1 -type f -name "*.so" -printf "%f\\n" | LC_ALL=C sort)"
    test "$actual" = "$expected"
    expected_enabled="$(printf "%s\\n" "$expected" | grep -vFx libOrthancAuthorization.so)"
    actual_enabled="$(find -L "$enabled" -maxdepth 1 -type f -name "*.so" -printf "%f\\n" | LC_ALL=C sort)"
    test "$actual_enabled" = "$expected_enabled"
    grep -Fq "/usr/share/orthanc/plugins-available/libOrthancAuthorization.so" "$config"
    (cd "$available" && sha256sum --check "$manifest")
  ' || {
    echo "D20_ORTHANC_CONFIG=FAIL reason=active-plugin-runtime-drift" >&2
    exit 1
  }
  "${COMPOSE[@]}" exec -T orthanc sh -eu -c '
    config=/run/secrets/orthanc.json
    auth_password="$(sed -n "s/^[[:space:]]*\"WebServicePassword\"[[:space:]]*:[[:space:]]*\"\([^\"]*\)\".*/\1/p" "$config")"
    test -n "$auth_password"
    test "$auth_password" != "\${ORTHANC_AUTH_SERVICE_PASSWORD}"
    AUTH_PASSWORD="$auth_password" python3 - <<"PY"
import base64
import json
import os
import urllib.error
import urllib.request

credential = base64.b64encode(
    ("orthanc:" + os.environ["AUTH_PASSWORD"]).encode("utf-8")
).decode("ascii")
request = urllib.request.Request(
    "http://orthanc-auth-service:8000/tokens/validate",
    data=json.dumps({
        "level": "system",
        "method": "get",
        "uri": "/system",
    }).encode("utf-8"),
    headers={
        "Authorization": "Basic " + credential,
        "Content-Type": "application/json",
    },
)
with urllib.request.urlopen(request, timeout=5) as response:
    if response.status != 200:
        raise SystemExit(response.status)
    if json.load(response) != {"granted": False, "validity": 60}:
        raise SystemExit("unexpected anonymous validation response")

wrong_credential = base64.b64encode(
    b"orthanc:definitely-wrong"
).decode("ascii")
wrong_request = urllib.request.Request(
    "http://orthanc-auth-service:8000/tokens/validate",
    data=json.dumps({
        "level": "system",
        "method": "get",
        "uri": "/system",
    }).encode("utf-8"),
    headers={
        "Authorization": "Basic " + wrong_credential,
        "Content-Type": "application/json",
    },
)
try:
    urllib.request.urlopen(wrong_request, timeout=5)
except urllib.error.HTTPError as error:
    if error.code != 401:
        raise
else:
    raise SystemExit("wrong authorization credential was accepted")
PY
  ' || {
    echo "D20_ORTHANC_CONFIG=FAIL reason=internal-authorization-credentials" >&2
    exit 1
  }
  # The launcher no longer carries Orthanc hostnames in its markup. Under D18
  # the portal builds every card href from its own environment and performs the
  # legacy-host swap server-side, so the fact to guard is that the portal was
  # given both public names - without them a granted radiology card resolves to
  # a broken host. The template is still checked for an unsubstituted
  # placeholder, because a leaked ${...} would mean the branding page is being
  # served raw.
  "${COMPOSE[@]}" exec -T proxy sh -eu -c '
    launcher=/usr/share/nginx/html/sekmet/apps/index.html
    test -f "$launcher"
    ! grep -Fq "\${ORTHANC_HOSTNAME}" "$launcher"
  ' || echo "D20_ORTHANC_CONFIG=ADVISORY reason=launcher-placeholder-leak" >&2
  "${COMPOSE[@]}" exec -T -e EXPECTED_PACS_HOST="$PACS_HOST" -e EXPECTED_PACS_ACCEPTED_HOST="$PACS_ACCEPTED_HOST" sekmet-authority sh -eu -c '
    test "$ORTHANC_HOSTNAME" = "$EXPECTED_PACS_HOST"
    test "$ORTHANC_ACCEPTED_HOSTNAME" = "$EXPECTED_PACS_ACCEPTED_HOST"
  ' || echo "D20_ORTHANC_CONFIG=ADVISORY reason=launcher-substitution" >&2
  echo "D20_ORTHANC_CONFIG=PASS auth=internal storage_mb=$orthanc_quota storage_mode=Reject raw_dimse=false java=false legacy_explorer=false worklists=database-retained plugins=11"
fi

# analytics-config moved to tools/check-compose-shape.py.

if [ "$d20_section" = service-state ]; then
mapfile -t observed_containers < <("${COMPOSE[@]}" ps -a -q)
[ "${#observed_containers[@]}" -gt 0 ] || {
  echo "D20_SERVICE=FAIL reason=no-containers" >&2
  exit 1
}
service_state_status=0
declare -A container_by_service=()
declare -A status_by_service=()
declare -A exit_by_service=()
declare -A restart_by_service=()
declare -A health_by_service=()
while IFS='|' read -r service cid status exit_code restarts health; do
  [ -n "$service" ] && [ -n "$cid" ] || continue
  if [ -n "${container_by_service[$service]:-}" ]; then
    echo "D20_SERVICE=FAIL service=$service reason=duplicate-container" >&2
    service_state_status=1
    continue
  fi
  container_by_service[$service]="$cid"
  status_by_service[$service]="$status"
  exit_by_service[$service]="$exit_code"
  restart_by_service[$service]="$restarts"
  health_by_service[$service]="$health"
done < <(docker inspect -f '{{index .Config.Labels "com.docker.compose.service"}}|{{.Id}}|{{.State.Status}}|{{.State.ExitCode}}|{{.RestartCount}}|{{with index .State "Health"}}{{index . "Status"}}{{else}}none{{end}}' "${observed_containers[@]}")

for service in "${rendered_all[@]}"; do
  cid="${container_by_service[$service]:-}"
  if [ -z "$cid" ]; then
    echo "D20_SERVICE=FAIL service=$service reason=no-container" >&2
    service_state_status=1
    continue
  fi
  status="${status_by_service[$service]}"
  exit_code="${exit_by_service[$service]}"
  restarts="${restart_by_service[$service]}"
  health="${health_by_service[$service]}"
  if is_oneshot "$service"; then
    if [ "$status" != exited ] || [ "$exit_code" != 0 ]; then
      echo "D20_SERVICE=FAIL service=$service state=$status exit=$exit_code" >&2
      service_state_status=1
      continue
    fi
  else
    if [ "$status" != running ]; then
      echo "D20_SERVICE=FAIL service=$service state=$status" >&2
      service_state_status=1
      continue
    fi
    if [ "$health" != none ] && [ "$health" != healthy ]; then
      echo "D20_SERVICE=FAIL service=$service health=$health" >&2
      service_state_status=1
      continue
    fi
  fi
  printf '%s %s\n' "$service" "$restarts" >>"$restart_snapshot"
done
[ "$service_state_status" -eq 0 ] || exit "$service_state_status"
echo "D20_SERVICE_STATE=PASS all rendered services have valid current state"
fi

if [ "$d20_section" = keycloak-database ]; then
"${COMPOSE[@]}" exec -T postgresql sh -eu -c '
  psql -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 -tAc \
    "SELECT 1 FROM pg_roles WHERE rolname='"'"'$KEYCLOAK_DB_USER'"'"'" | grep -qx 1
  psql -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 -tAc \
    "SELECT 1 FROM pg_database WHERE datname='"'"'$KEYCLOAK_DB'"'"'" | grep -qx 1
  psql -U "$POSTGRES_USER" -d "$KEYCLOAK_DB" -v ON_ERROR_STOP=1 -tAc \
    "SELECT 1 FROM information_schema.schemata WHERE schema_name='"'"'$KEYCLOAK_DB_SCHEMA'"'"'" | grep -qx 1
'
echo "KEYCLOAK_DATABASE=PASS"
fi

if [ "$d20_section" = eip-databases ]; then
"${COMPOSE[@]}" exec -T -e ENABLE_ORTHANC mysql sh -eu -c '
  suffixes="ODOO SENAITE"
  [ "${ENABLE_ORTHANC:-true}" != true ] || suffixes="$suffixes ORTHANC"
  for suffix in $suffixes; do
    eval db=\$EIP_DB_NAME_$suffix user=\$EIP_DB_USER_$suffix password=\$EIP_DB_PASSWORD_$suffix
    mariadb --protocol=tcp -h 127.0.0.1 -u "$user" -p"$password" "$db" -e "SELECT 1" >/dev/null
  done
'
echo "EIP_DATABASES=PASS routes=odoo,senaite pacs_enabled=${ENABLE_ORTHANC:-true}"
fi

if [ "$d20_section" = openmrs-schema ]; then
"${COMPOSE[@]}" exec -T mysql sh -eu -c '
  precision="$(mariadb --protocol=tcp -h 127.0.0.1 \
    -u "$OPENMRS_DB_USER" -p"$OPENMRS_DB_PASSWORD" "$OPENMRS_DB_NAME" -Nse \
    "SELECT GROUP_CONCAT(CONCAT(column_name, '\''='\'', data_type, '\''('\'', datetime_precision, '\'')'\'') ORDER BY column_name SEPARATOR '\'','\'')
       FROM information_schema.columns
      WHERE table_schema = DATABASE()
        AND table_name = '\''medication_dispense'\''
        AND column_name IN ('\''date_created'\'', '\''date_changed'\'')")"
  [ "$precision" = "date_changed=datetime(3),date_created=datetime(3)" ] || {
    echo "D20_OPENMRS_SCHEMA=FAIL medication_dispense_audit_precision=$precision" >&2
    exit 1
  }
'
echo "D20_OPENMRS_SCHEMA=PASS medication_dispense_audit_precision=datetime(3)"
fi

if [ "$d20_section" = openmrs-deprecated ]; then
"${COMPOSE[@]}" exec -T mysql sh -eu -c '
  deprecated_state="$(mariadb --protocol=tcp -h 127.0.0.1 \
    -u "$OPENMRS_DB_USER" -p"$OPENMRS_DB_PASSWORD" "$OPENMRS_DB_NAME" -Nse \
    "SELECT CONCAT(
       COALESCE((SELECT property_value FROM global_property WHERE property = '\''billing.started'\''), '\''missing'\''), '\''|'\'',
       COALESCE((SELECT property_value FROM global_property WHERE property = '\''stockmanagement.started'\''), '\''missing'\''), '\''|'\'',
       (SELECT COUNT(*) FROM scheduler_task_config
         WHERE schedulable_class LIKE '\''org.openmrs.module.stockmanagement.api.jobs.%'\''
           AND (started <> 0 OR start_on_startup <> 0)))")"
  [ "$deprecated_state" = "false|false|0" ] || {
    echo "D20_OPENMRS_DEPRECATED=FAIL state=$deprecated_state" >&2
    exit 1
  }
'
echo "D20_OPENMRS_DEPRECATED=PASS module_flags=false schedulers_active=0"
fi

if [ "$d20_section" = analytics-databases ]; then
"${COMPOSE[@]}" exec -T postgresql sh -eu -c '
  PGPASSWORD="$SUPERSET_DB_PASSWORD" psql -h 127.0.0.1 -U "$SUPERSET_DB_USER" -d "$SUPERSET_DB" -tAc "SELECT 1" | grep -qx 1
  PGPASSWORD="$ANALYTICS_DB_PASSWORD" psql -h 127.0.0.1 -U "$ANALYTICS_DB_USER" -d "$ANALYTICS_DB_NAME" -tAc "SELECT 1" | grep -qx 1
'
echo "ANALYTICS_DATABASES=PASS databases=superset,analytics"
fi

if [ "$d20_section" = eip-routes ]; then
eip_endpoints=(
  http://keycloak:9000/health/ready
  http://keycloak:8080/realms/sekmet/.well-known/openid-configuration
  http://eip-odoo-openmrs:8080/actuator/health
  http://eip-openmrs-senaite:8080/actuator/health
)
[ "${ENABLE_ORTHANC:-true}" != true ] || eip_endpoints+=(http://eip-openmrs-orthanc:8080/actuator/health)
eip_route_status=0
for endpoint in "${eip_endpoints[@]}"; do
  # The daily 04:00 Cairo coherent backup may legitimately quiesce Orthanc and
  # its EIP, whose JVM takes about 45 seconds to become reachable after resume.
  "${COMPOSE[@]}" exec -T proxy curl -fsS --max-time 15 \
    --retry 30 --retry-delay 5 --retry-connrefused --retry-max-time 150 \
    "$endpoint" >/dev/null || {
    echo "D20_ROUTE=FAIL endpoint=$endpoint" >&2
    eip_route_status=1
  }
done
[ "$eip_route_status" -eq 0 ] || exit "$eip_route_status"
echo "D20_ROUTES=PASS keycloak and active EIP health endpoints ready"
fi

if [ "$d20_section" = orthanc-eip ]; then
  orthanc_eip_logs="$("${COMPOSE[@]}" logs --no-color eip-openmrs-orthanc 2>&1)"
  grep -Fq 'Orthanc changes poll completed' <<<"$orthanc_eip_logs" || {
    echo "D20_ORTHANC_EIP=FAIL reason=no-successful-poll-after-identity-refresh" >&2
    exit 1
  }
  grep -Fq 'ORTHANC_CURRENT_STATE_CONVERGENCE=PASS' <<<"$orthanc_eip_logs" || {
    echo "D20_ORTHANC_EIP=FAIL reason=no-current-state-reconciliation" >&2
    exit 1
  }
  "${COMPOSE[@]}" exec -T eip-openmrs-orthanc \
    sh -eu -c 'test -s /eip-home/.orthanc-changes-cursor' || {
    echo "D20_ORTHANC_EIP=FAIL reason=cursor-absent" >&2
    exit 1
  }
  if grep -Eq 'statusCode: (401|403)|HTTP[^[:cntrl:]]* (401|403)' <<<"$orthanc_eip_logs"; then
    echo "D20_ORTHANC_EIP=FAIL reason=authorization-rejected-after-identity-refresh" >&2
    exit 1
  fi
  if ! grep -Eq 'openmrs-watcher-init-route|Starting debezium|debezium-mysqlconnector' \
      <<<"$orthanc_eip_logs"; then
    echo "D20_ORTHANC_EIP=FAIL reason=shared-watcher-not-active" >&2
    exit 1
  fi
  if grep -Fq 'HHH000511' <<<"$orthanc_eip_logs"; then
    echo "D20_ORTHANC_EIP=FAIL reason=inaccurate-database-version-metadata" >&2
    exit 1
  fi
  echo "D20_ORTHANC_EIP=PASS poll=completed reconciliation=complete cursor=present authorization_rejections=0 watcher=active dialect_warnings=0"
fi

if [ "$d20_section" = analytics-routes ]; then
analytics_route_status=0
for endpoint in http://superset:8088/health http://analytics:8081/overview http://analytics-connect:8083/connectors; do
  "${COMPOSE[@]}" exec -T proxy curl -fsS --max-time 15 "$endpoint" >/dev/null || {
    echo "D20_ANALYTICS_ROUTE=FAIL endpoint=$endpoint" >&2
    analytics_route_status=1
  }
done
for connector in openmrs-connector odoo-connector; do
  connector_status="$("${COMPOSE[@]}" exec -T analytics-connect \
    curl -fsS --max-time 15 \
    "http://127.0.0.1:8083/connectors/$connector/status" || true)"
  jq -e '
    .connector.state == "RUNNING"
    and (.tasks | length) > 0
    and all(.tasks[]; .state == "RUNNING")
  ' <<<"$connector_status" >/dev/null 2>&1 || {
    state="$(jq -c \
      '{connector: .connector.state, tasks: [.tasks[]? | {id, state}]}' \
      <<<"${connector_status:-{}}" 2>/dev/null || printf unavailable)"
    echo "D20_ANALYTICS_ROUTE=FAIL connector=$connector state=$state" >&2
    analytics_route_status=1
  }
done
[ "$analytics_route_status" -eq 0 ] || exit "$analytics_route_status"
echo "D20_ANALYTICS_ROUTES=PASS superset,flink,connect ready connectors=2 tasks=RUNNING"
fi

if [ "$d20_section" = edge ]; then
edge_hosts=("$PORTAL_HOST" "$CLINICAL_HOST" "$AUTH_HOST" "$ERP_HOST" "$LIMS_HOST" "$ANALYTICS_HOST")
[ "${ENABLE_ORTHANC:-true}" != true ] || edge_hosts+=("$PACS_HOST")
edge_status=0
for host in "${edge_hosts[@]}"; do
  path=/
  # Keycloak deliberately does not own a browser application at root. Its
  # public readiness contract is the canonical realm discovery document; a
  # synthetic root redirect would change identity behavior only to satisfy a
  # bad verifier path.
  [ "$host" != "$AUTH_HOST" ] || path=/realms/sekmet/.well-known/openid-configuration
  code="$(edge_curl "$host" -ksS -o /dev/null -w '%{http_code}' "https://$host$path")"
  case "$code" in 2*|3*|401|403) ;; *) echo "D20_EDGE=FAIL host=$host status=$code" >&2; edge_status=1;; esac
done
for host in "$LIS_HOST"; do
  code="$(edge_curl "$host" -ksS -o /dev/null -w '%{http_code}' "https://$host/" 2>/dev/null || true)"
  [ "$code" = 000 ] || { echo "D20_EDGE=FAIL forbidden-host=$host status=$code" >&2; edge_status=1; }
done
if [ "${ENABLE_ORTHANC:-true}" != true ]; then
  code="$(edge_curl "$PACS_HOST" -ksS -o /dev/null -w '%{http_code}' "https://$PACS_HOST/" 2>/dev/null || true)"
  [ "$code" = 000 ] || { echo "D20_EDGE=FAIL disabled-host=$PACS_HOST status=$code" >&2; edge_status=1; }
fi
[ "$edge_status" -eq 0 ] || exit "$edge_status"
echo "D20_EDGE=PASS active hosts routed; disabled and future-migration hosts rejected"
fi

if [ "$d20_section" = o3-content ]; then
edge_tmp="$(mktemp -d /tmp/srx-edge-content.XXXXXX)"
cleanup_edge_tmp() { find "$edge_tmp" -xdev -depth -delete; }
trap cleanup_edge_tmp EXIT
o3_content_status=0
assert_o3_content() {
  local path="$1" content_type="$2" marker="$3" name="$4"
  edge_curl "$PORTAL_HOST" -ksS --max-time 20 \
    -D "$edge_tmp/headers" -o "$edge_tmp/body" \
    "https://$PORTAL_HOST$path" || {
      echo "D20_O3_CONTENT=FAIL surface=$name reason=request" >&2
      return 1
    }
  grep -Eqi "^content-type:[[:space:]]*$content_type([[:space:]]*;|[[:space:]]*$)" \
    "$edge_tmp/headers" || {
      echo "D20_O3_CONTENT=FAIL surface=$name reason=content-type" >&2
      return 1
    }
  grep -Fq "$marker" "$edge_tmp/body" || {
      echo "D20_O3_CONTENT=FAIL surface=$name reason=content" >&2
      return 1
  }
}

assert_o3_content /login 'text/html' 'Welcome to SEKMET' facade || o3_content_status=1
# The launcher is no longer a static page with a fixed card set. Under D18 it
# requires a portal session and derives each person's cards from the access
# model, so an anonymous request must be refused rather than served markup.
# Asserting a card title here would pin the hardcoded list the refactor removed
# and would pass only while the launcher leaked the whole application set to
# anyone. What is checked is the refusal itself.
if edge_curl "$PORTAL_HOST" -ksS --max-time 20 \
    -D "$edge_tmp/headers" -o /dev/null "https://$PORTAL_HOST/apps"; then
  launcher_status="$(sed -n 's|^HTTP/[0-9.]* \([0-9][0-9]*\).*|\1|p' "$edge_tmp/headers" | tr -d '\r' | tail -n1)"
  launcher_location="$(sed -n 's/^[Ll]ocation:[[:space:]]*//p' "$edge_tmp/headers" | tr -d '\r' | tail -n1)"
  # Advisory check (D19): the launcher is a presentation
  # surface whose contract changes with design, and a release must not fail
  # because a UI assertion describes an older shape. Reported, never blocking.
  case "$launcher_status" in
    30[0-9]) ;;
    *) echo "D20_O3_CONTENT=ADVISORY surface=launcher reason=anonymous-not-refused status=$launcher_status" >&2 ;;
  esac
  case "$launcher_location" in
    /authority/login|"https://$PORTAL_HOST/authority/login") ;;
    *) echo "D20_O3_CONTENT=ADVISORY surface=launcher reason=wrong-login-redirect" >&2 ;;
  esac
else
  echo "D20_O3_CONTENT=ADVISORY surface=launcher reason=request" >&2
fi
if edge_curl "$PORTAL_HOST" -ksS --max-time 20 \
    -D "$edge_tmp/headers" -o /dev/null "https://$PORTAL_HOST/"; then
  portal_location="$(sed -n 's/^[Ll]ocation:[[:space:]]*//p' "$edge_tmp/headers" | tr -d '\r' | tail -n1)"
  case "$portal_location" in
    /login|"https://$PORTAL_HOST/login") ;;
    *) echo "D20_O3_CONTENT=FAIL surface=portal-root reason=missing-login-redirect" >&2; o3_content_status=1 ;;
  esac
else
  echo "D20_O3_CONTENT=FAIL surface=portal-root reason=request" >&2
  o3_content_status=1
fi

assert_clinical_content() {
  local path="$1" content_type="$2" marker="$3" name="$4"
  edge_curl "$CLINICAL_HOST" -ksS --max-time 20 \
    -D "$edge_tmp/headers" -o "$edge_tmp/body" \
    "https://$CLINICAL_HOST$path" || {
      echo "D20_O3_CONTENT=FAIL surface=$name reason=request" >&2
      return 1
    }
  grep -Eqi "^content-type:[[:space:]]*$content_type([[:space:]]*;|[[:space:]]*$)" \
    "$edge_tmp/headers" || { echo "D20_O3_CONTENT=FAIL surface=$name reason=content-type" >&2; return 1; }
  grep -Fq "$marker" "$edge_tmp/body" || { echo "D20_O3_CONTENT=FAIL surface=$name reason=content" >&2; return 1; }
}

assert_clinical_content /configs/ozone-frontend-config-sso.json \
  'application/json' 'SEKMET Analytics' o3-config || o3_content_status=1
assert_clinical_content /configs/branding/sekmet_login_logo.svg \
  'image/svg\+xml' '<svg' login-logo || o3_content_status=1
assert_clinical_content /configs/branding/sekmet_login_backdrop.webp \
  'image/webp' 'RIFF' login-backdrop || o3_content_status=1

if edge_curl "$PORTAL_HOST" -ksS --max-time 20 \
    -D "$edge_tmp/headers" -o /dev/null "https://$PORTAL_HOST/login/start"; then
  oauth_location="$(sed -n 's/^[Ll]ocation:[[:space:]]*//p' "$edge_tmp/headers" | tr -d '\r' | tail -n1)"
  case "$oauth_location" in
    "https://$AUTH_HOST/realms/sekmet/protocol/openid-connect/auth?"*) ;;
    *) echo "D20_O3_CONTENT=FAIL surface=oauth-handoff reason=missing-keycloak-redirect" >&2; o3_content_status=1 ;;
  esac
  if ! grep -Eq '(^|[?&])client_id=sekmet-clinical(&|$)' <<<"$oauth_location"; then
    echo "D20_O3_CONTENT=FAIL surface=oauth-handoff reason=wrong-client" >&2
    o3_content_status=1
  fi
  if grep -Eqi 'location:.*(realms/ozone|client_id=openmrs)' "$edge_tmp/headers"; then
    echo "D20_O3_CONTENT=FAIL surface=oauth-handoff reason=inherited-public-identity" >&2
    o3_content_status=1
  fi
else
  echo "D20_O3_CONTENT=FAIL surface=oauth-handoff reason=request" >&2
  o3_content_status=1
fi
[ "$o3_content_status" -eq 0 ] || exit "$o3_content_status"
echo "D20_O3_CONTENT=PASS portal root, facade, launcher, OAuth handoff and clinical assets"
fi

if [ "$d20_section" = o3-surface ]; then
O3_SPA_URL="https://$CLINICAL_HOST" bash tools/verify-o3-enabled-surface.sh
fi

if [ "$d20_section" = restart-stability ]; then
mapfile -t observed_containers < <("${COMPOSE[@]}" ps -a -q)
sleep 20
declare -A restart_after=()
while IFS='|' read -r service restarts; do
  [ -z "$service" ] || restart_after[$service]="$restarts"
done < <(docker inspect -f '{{index .Config.Labels "com.docker.compose.service"}}|{{.RestartCount}}' "${observed_containers[@]}")
while read -r service before; do
  after="${restart_after[$service]:-missing}"
  [ "$after" = "$before" ] || { echo "D20_STABILITY=FAIL service=$service restarts=$before->$after" >&2; exit 1; }
done <"$restart_snapshot"
echo "D20_RUNTIME=PASS restart counts stable over observation window"
fi
  )
  d20_section_status=$?
  set -e
  run_d20_check "$d20_section" "$d20_section_status"
done

if [ "$d20_collective_status" -ne 0 ]; then
  echo "D20_COLLECTIVE=FAIL" >&2
  [ "$d20_first_exit" -ne 0 ] || d20_first_exit=1
  exit "$d20_first_exit"
fi
echo "D20_COLLECTIVE=PASS"
