#!/usr/bin/env bash
# Observe a cold OpenMRS initialization without controlling any service.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
COMPOSE=(bash "$ROOT/deploy/srx-compose.sh")
TIMEOUT_SECONDS=5400
# A first start on an empty application state (`build --cold`) imports the OCL
# bundle, then the concept and drug CSVs: about two hours measured, logging
# almost nothing. It gets four hours and database-row progress; a normal start
# keeps the normal budget (HIS-0020 D208, D210).
if [ "${SRX_COLD_START:-0}" = 1 ]; then
  TIMEOUT_SECONDS=14400
fi
STALL_SECONDS=600
REPORT_SECONDS=300

[ -f "$ROOT/deploy/srx-compose.sh" ] || {
  echo "OPENMRS_INITIALIZATION=FAIL reason=invalid-repo-root root=$ROOT" >&2
  exit 78
}
[ "$#" -eq 0 ] || {
  echo "usage: bash tools/wait-openmrs-initialization.sh" >&2; exit 2;
}

cid="$("${COMPOSE[@]}" ps -a -q openmrs | tail -n1)"
[ -n "$cid" ] || { echo "OPENMRS_INITIALIZATION=FAIL reason=no-container" >&2; exit 69; }
started="$SECONDS"
last_progress="$SECONDS"
last_report="$SECONDS"
last_signature=-1
initial_restarts="$(docker inspect -f '{{.RestartCount}}' "$cid")"

# Those imports write almost nothing to the log while they work, so growth of
# OpenMRS's own import rows is progress as well. The probe only reads.
database_progress() {
  "${COMPOSE[@]}" exec -T mysql sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" -N openmrs -e "SELECT (SELECT COUNT(*) FROM openconceptlab_item) + (SELECT COUNT(*) FROM concept) + (SELECT COUNT(*) FROM drug)"' \
    2>/dev/null | tail -n1 | tr -dc '0-9' || true
}

progress_signature() {
  local logged rows
  logged="$(docker logs "$cid" 2>&1 \
    | grep -Eic 'liquibase|initializer|initialization|ocl|import(ing|ed| stopped| complete)|started openmrs' \
    || true)"
  rows=0
  [ "${SRX_COLD_START:-0}" != 1 ] || rows="$(database_progress)"
  echo $(( ${logged:-0} + ${rows:-0} ))
}

# build --skip-content runs Initializer in continue_on_error (HIS-0020 D215);
# every other start requires fail_on_error.
INITIALIZER_MODE="${SRX_INITIALIZER_STARTUP_LOAD:-fail_on_error}"
case "$INITIALIZER_MODE" in
  fail_on_error|continue_on_error) ;;
  *) echo "OPENMRS_INITIALIZATION=FAIL reason=unsupported-initializer-mode" >&2; exit 2 ;;
esac

verify_runtime_modules() {
  "${COMPOSE[@]}" exec -T -e "SRX_INITIALIZER_MODE=$INITIALIZER_MODE" openmrs bash -ceu '
    manifest=/openmrs/distribution/openmrs_modules/OMOD_SHA256SUMS
    modules=/openmrs/data/modules
    test -s "$manifest"
    cd "$modules"
    sha256sum --strict --check "$manifest" >/dev/null
    expected="$(wc -l < "$manifest")"
    actual="$(find . -maxdepth 1 -type f -name "*.omod" | wc -l)"
    test "$actual" -eq "$expected"
    grep -Fxq "initializer.startup.load=$SRX_INITIALIZER_MODE" /openmrs/data/openmrs-runtime.properties
    printf "OPENMRS_RUNTIME_MODULES=PASS count=%s\n" "$actual"
    printf "OPENMRS_INITIALIZER_MODE=PASS mode=%s\n" "$SRX_INITIALIZER_MODE"
  '
}

has_module_startup_error() {
  local pattern='Could not start some modules|Error while (trying to )?start module:|org\.openmrs\.util\.CycleException|Unable to refresh the spring application context'
  # Under build --skip-content content that references a skipped concept is
  # reported by Initializer, not fatal; module start failures always are.
  if [ "${SRX_INITIALIZER_STARTUP_LOAD:-fail_on_error}" = fail_on_error ]; then
    pattern="$pattern|The loading of the .* configuration file was aborted|BEGINNING OF CSV FILE ERROR SUMMARY"
  fi
  docker logs "$cid" 2>&1 | grep -E "$pattern" >/dev/null
}

while :; do
  read -r state health restarts oom < <(
    docker inspect -f \
      '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}} {{.RestartCount}} {{.State.OOMKilled}}' \
      "$cid"
  )
  signature="$(progress_signature)"
  if [ "$signature" -gt "$last_signature" ]; then
    last_signature="$signature"
    last_progress="$SECONDS"
  fi

  if has_module_startup_error; then
    echo "OPENMRS_INITIALIZATION=FAIL reason=module-startup-error" >&2
    exit 70
  fi

  if [ "$state" = running ] && [ "$health" = healthy ]; then
    if ! module_result="$(verify_runtime_modules 2>&1)"; then
      echo "OPENMRS_INITIALIZATION=FAIL reason=runtime-module-inventory" >&2
      printf '%s\n' "$module_result" >&2
      exit 70
    fi
    if ! docker exec "$cid" curl -s -f http://localhost:8080/openmrs/ws/rest/v1/session >/dev/null 2>&1; then
      if [ $((SECONDS - started)) -ge "$TIMEOUT_SECONDS" ]; then
        echo "OPENMRS_INITIALIZATION=FAIL reason=rest-session-unresponsive" >&2
        exit 70
      fi
      sleep 2
      continue
    fi
    printf '%s\n' "$module_result"
    printf 'OPENMRS_INITIALIZATION=PASS elapsed_seconds=%s progress_events=%s restarts=%s\n' \
      "$((SECONDS - started))" "$signature" "$restarts"
    exit 0
  fi
  if [ "$state" != running ] || [ "$oom" = true ] || [ "$restarts" != "$initial_restarts" ]; then
    echo "OPENMRS_INITIALIZATION=FAIL state=$state health=$health restarts=$restarts oom=$oom" >&2
    docker logs --tail 200 "$cid" >&2 || true
    exit 70
  fi
  if [ $((SECONDS - started)) -ge "$TIMEOUT_SECONDS" ]; then
    echo "OPENMRS_INITIALIZATION=FAIL reason=timeout elapsed_seconds=$((SECONDS - started))" >&2
    docker logs --tail 200 "$cid" >&2 || true
    exit 124
  fi
  if [ $((SECONDS - last_progress)) -ge "$STALL_SECONDS" ]; then
    echo "OPENMRS_INITIALIZATION=FAIL reason=no-progress stall_seconds=$((SECONDS - last_progress)) progress_events=$signature" >&2
    docker logs --tail 200 "$cid" >&2 || true
    exit 70
  fi
  if [ $((SECONDS - last_report)) -ge "$REPORT_SECONDS" ]; then
    printf 'OPENMRS_INITIALIZATION=WAIT elapsed_seconds=%s health=%s progress_events=%s\n' \
      "$((SECONDS - started))" "$health" "$signature"
    last_report="$SECONDS"
  fi
  sleep 10
done
