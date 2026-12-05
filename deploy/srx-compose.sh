#!/usr/bin/env bash
# Resolve the compose file set and hand it to `docker compose` (phase A5).
#
#   deploy/srx-compose.sh config      # parse and resolve every variable  (G1)
#   deploy/srx-compose.sh build       # build, activate, deploy and verify
#   deploy/srx-compose.sh build --build-only # form an inert candidate
#   deploy/srx-compose.sh build --cold # first start on an empty application state
#   deploy/srx-compose.sh build --deployment-test # collect every reachable pipeline result
#   deploy/srx-compose.sh build-check frontend  # scoped diagnostic only
#   tools/srx-gc.sh cache-compact  # retry exact-build cache compaction
#   deploy/srx-compose.sh deploy-release [--deployment-test] <release-tag>
#   deploy/srx-compose.sh release-status [--json]
#   deploy/srx-compose.sh up -d
#
# The selection mechanism is Ozone's, deliberately unchanged: a text file listing
# one compose file per line, with -sso.yml variants (and Keycloak) dropped unless
# ENABLE_SSO=true. It is the entire mechanism for adding a service, and it is
# worth keeping something everyone can read.
#
# What differs from ozone/ozone-docker-compose/scripts is only path resolution:
# our file list spans two directories, so entries are repo-root-relative rather
# than "one level up from scripts/".
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# Detached units do not inherit an interactive HOME, and this intentionally
# shared checkout can therefore fail Git's ownership check before lifecycle
# source capture. Append the exact current root to Git's process-only command
# scope. Preserve caller-supplied pairs; recursive snapshot wrappers add their
# own exact root without writing system, global or repository configuration.
git_config_index="${GIT_CONFIG_COUNT:-0}"
case "$git_config_index" in
  *[!0-9]*) echo "ERROR: GIT_CONFIG_COUNT must be a non-negative integer" >&2; exit 2 ;;
esac
printf -v "GIT_CONFIG_KEY_${git_config_index}" '%s' safe.directory
printf -v "GIT_CONFIG_VALUE_${git_config_index}" '%s' "$REPO_ROOT"
export "GIT_CONFIG_KEY_${git_config_index}" "GIT_CONFIG_VALUE_${git_config_index}"
GIT_CONFIG_COUNT=$((10#$git_config_index + 1))
export GIT_CONFIG_COUNT
unset git_config_index
CLINICAL_REQUEST_BOUNDARY_COMMIT=4dcd32bf9117e749998bc4363631af10915d2e8c
DOCTOR_FEE_BOUNDARY_COMMIT=da4782316409694851234dd433f5888ca279494c
# Build snapshots own tracked application source, while host-provisioned
# deployment material (for example the gitignored TLS directory) remains under
# the stable primary checkout. The outer scheduler supplies SRX_PRIMARY_ROOT to
# an exact snapshot; ordinary invocations naturally use their own repository.
SRX_HOST_CONFIG_ROOT="${SRX_PRIMARY_ROOT:-$REPO_ROOT}"
case "$SRX_HOST_CONFIG_ROOT" in
  /*) ;;
  *) echo "ERROR: SRX host configuration root must be absolute: $SRX_HOST_CONFIG_ROOT" >&2; exit 2 ;;
esac
export SRX_HOST_CONFIG_ROOT
# Production candidate formation never owns the comprehensive frontend suites.
# Keep them in the independent frontend-tests diagnostic target unless an
# operator explicitly opts into the legacy coupled path with `false`.
: "${SRX_FRONTEND_SKIP_TESTS:=true}"
case "$SRX_FRONTEND_SKIP_TESTS" in
  true|false) ;;
  *) echo "ERROR: SRX_FRONTEND_SKIP_TESTS must be true or false" >&2; exit 2 ;;
esac
export SRX_FRONTEND_SKIP_TESTS
SRX_DEPLOYMENT_SCOPE="${SRX_DEPLOYMENT_SCOPE:-live}"
case "$SRX_DEPLOYMENT_SCOPE" in
  live)
    STATE_ROOT="${SRX_STATE_ROOT:-/opt/srx-his-state}"
    BUILD_WORKTREES="${SRX_BUILD_WORKTREES:-/opt/srx-his-build-worktrees}"
    COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-ozone-docker-compose}"
    ;;
  *)
    # The golden-isolated second stack is retired (HIS-0020 D219); Golden is an
    # acceptance status of the one live deployment.
    echo "ERROR: SRX_DEPLOYMENT_SCOPE must be live" >&2
    exit 2
    ;;
esac
export SRX_DEPLOYMENT_SCOPE COMPOSE_PROJECT_NAME
export SRX_STATE_ROOT="$STATE_ROOT"
export SRX_BUILD_WORKTREES="$BUILD_WORKTREES"
ACTIVE_RELEASE="$STATE_ROOT/active-release.env"
DEFAULT_LOCAL_ENV_FILE="/run/srx-his/secrets/application.env"
# Every invocation uses the managed content-addressed cache. Historically,
# non-build commands leaked a second copy under /var/tmp.
export SRX_BUILD_CACHE_ROOT="${SRX_BUILD_CACHE_ROOT:-$STATE_ROOT/cache}"
command="${1:-}"
deployment_test=false
if [ "${SRX_DEPLOYMENT_TEST:-0}" = 1 ]; then
  if [ "${SRX_BUILD_SNAPSHOT:-0}" != 1 ] && [ "${SRX_DEPLOY_SNAPSHOT:-0}" != 1 ]; then
    echo "ERROR: SRX_DEPLOYMENT_TEST is lifecycle-internal; use --deployment-test" >&2
    exit 2
  fi
  deployment_test=true
fi
if [ "$command" = build ] && [ "${2:-}" = --deployment-test ]; then
  deployment_test=true
  set -- build "${@:3}"
elif [ "$command" = deploy-release ] && [ "${2:-}" = --deployment-test ]; then
  deployment_test=true
  set -- deploy-release "${@:3}"
fi
# A first start on an empty application state seeds OCL, concepts and drugs
# for about two hours; `--cold` carries every accommodation that needs, so a
# normal build behaves exactly as on a live system (HIS-0020 D210).
cold_start=false
if [ "$command" = build ] && [ "${2:-}" = --cold ]; then
  cold_start=true
  set -- build "${@:3}"
fi
for argument in "${@:2}"; do
  [ "$argument" != --cold ] || {
    echo "ERROR: --cold must immediately follow build (build [--cold] [--skip-content])" >&2
    exit 2
  }
done
# `build [--cold] --skip-content` tests the build without the OCL bundle and the
# Egyptian drug catalogue; the release is never acceptance evidence (HIS-0020
# D215). A later normal build on the same data loads the skipped content.
skip_content=false
if [ "$command" = build ] && [ "${2:-}" = --skip-content ]; then
  skip_content=true
  set -- build "${@:3}"
fi
for argument in "${@:2}"; do
  [ "$argument" != --skip-content ] || {
    echo "ERROR: --skip-content is valid only as build [--cold] --skip-content" >&2
    exit 2
  }
done
build_only=false
if [ "$command" = build ]; then
  if [ "${2:-}" = --build-only ]; then
    build_only=true
    set -- build "${@:3}"
  fi
  for argument in "${@:2}"; do
    [ "$argument" != --build-only ] || {
      echo "ERROR: --build-only must immediately follow build" >&2
      exit 2
    }
    [ "$argument" != --deployment-test ] || {
      echo "ERROR: --deployment-test must immediately follow build" >&2
      exit 2
    }
  done
else
  for argument in "${@:2}"; do
    [ "$argument" != --build-only ] || {
      echo "ERROR: --build-only is valid only for build" >&2
      exit 2
    }
    [ "$argument" != --deployment-test ] || {
      echo "ERROR: --deployment-test must immediately follow build or deploy-release" >&2
      exit 2
    }
  done
fi
if [ "$skip_content" = true ] && [ "$build_only" = true ]; then
  echo "ERROR: --skip-content deploys a release; it cannot be combined with --build-only" >&2
  exit 2
fi
if [ "$cold_start" = true ] && [ "$build_only" = true ]; then
  echo "ERROR: --cold deploys a release; it cannot be combined with --build-only" >&2
  exit 2
fi
if [ "$build_only" = true ] && [ "$deployment_test" = true ]; then
  echo "ERROR: --deployment-test forms and deploys a release; it cannot be combined with --build-only" >&2
  exit 2
fi
if [ "$deployment_test" = true ]; then
  export SRX_DEPLOYMENT_TEST=1
else
  unset SRX_DEPLOYMENT_TEST
fi
# One content mode for the whole lifecycle. The exact snapshot and its
# deploy-release inherit it from this process; a normal build clears anything
# a caller's environment carried, so a skip never leaks into it (HIS-0020 D215).
apply_content_mode() {
  if [ "$skip_content" = true ]; then
    export SRX_INITIALIZER_DOMAINS='!ocl'
    export SRX_INITIALIZER_EXCLUDE_CONCEPTS='concepts-egyptian-drugs*'
    export SRX_INITIALIZER_EXCLUDE_DRUGS='drugs-egyptian*'
    export SRX_INITIALIZER_STARTUP_LOAD=continue_on_error
    export SRX_ODOO_INITIALIZER_EXCLUDE_FILES='product_variant/egyptian_drugs.csv'
    export SRX_RELEASE_ACCEPTANCE_ELIGIBLE=false
    export SRX_RELEASE_DEVELOPMENT_MODE=skip-content
  else
    unset SRX_INITIALIZER_DOMAINS SRX_INITIALIZER_EXCLUDE_CONCEPTS SRX_INITIALIZER_EXCLUDE_DRUGS \
      SRX_INITIALIZER_STARTUP_LOAD SRX_ODOO_INITIALIZER_EXCLUDE_FILES SRX_RELEASE_ACCEPTANCE_ELIGIBLE \
      SRX_RELEASE_DEVELOPMENT_MODE
  fi
}
if [ "${SRX_BUILD_SNAPSHOT:-0}" != 1 ] && [ "${SRX_DEPLOY_SNAPSHOT:-0}" != 1 ]; then
  apply_content_mode
fi
# The application state is the Compose project's volumes, as the golden reset
# defines it. Refuse a mismatch before any build work: a normal start cannot
# finish a first seed, and cold accommodations must never reach a live system.
cold_start_precondition() {
  local volumes
  volumes="$(docker volume ls -q --filter "label=com.docker.compose.project=$COMPOSE_PROJECT_NAME" | wc -l)"
  if [ "$cold_start" = true ] && [ "$volumes" -ne 0 ]; then
    echo "ERROR: build --cold requires an empty application state; run the golden reset first" >&2
    return 2
  fi
  if [ "$cold_start" != true ] && [ "$volumes" -eq 0 ]; then
    echo "ERROR: the application state is empty; a first start needs build --cold" >&2
    return 2
  fi
}
if [ "$command" = build ] && [ "$build_only" = false ] \
    && [ "${SRX_BUILD_SNAPSHOT:-0}" != 1 ] && [ "${SRX_DEPLOY_SNAPSHOT:-0}" != 1 ]; then
  cold_start_precondition || exit $?
fi
if [ "$cold_start" = true ]; then
  export SRX_COLD_START=1
elif [ "${SRX_BUILD_SNAPSHOT:-0}" != 1 ] && [ "${SRX_DEPLOY_SNAPSHOT:-0}" != 1 ]; then
  unset SRX_COLD_START
fi

record_deployment_test_gate() {
  [ "$deployment_test" = true ] || return 0
  local gate="$1" kind="$2" status="$3" exit_code="${4:-0}" blocker="${5:-}"
  local line="SRX_DEPLOYMENT_TEST_GATE=$status gate=$gate kind=$kind exit=$exit_code"
  [ -z "$blocker" ] || line="$line BLOCKED_BY=$blocker"
  echo "$line" >&2
  [ -z "${SRX_DEPLOYMENT_TEST_LEDGER_TMP:-}" ] ||
    printf '%s\t%s\t%s\t%s\t%s\n' \
      "$gate" "$kind" "$status" "$exit_code" "$blocker" \
      >> "$SRX_DEPLOYMENT_TEST_LEDGER_TMP"
}

initialize_deployment_test_ledger() {
  [ "$deployment_test" = true ] || return 0
  local release="$1" source="$2" stamp
  [ -z "${SRX_DEPLOYMENT_TEST_LEDGER_TMP:-}" ] || return 0
  mkdir -p "$STATE_ROOT/history"
  stamp="$(date -u +%Y%m%dT%H%M%SZ)"
  export SRX_DEPLOYMENT_TEST_RELEASE="$release"
  export SRX_DEPLOYMENT_TEST_SOURCE="$source"
  export SRX_DEPLOYMENT_TEST_LEDGER_TMP="$STATE_ROOT/history/.deployment-test-${release}-${stamp}-$$.tmp"
  export SRX_DEPLOYMENT_TEST_LEDGER="$STATE_ROOT/history/deployment-test-${release}-${stamp}-$$.tsv"
  (
    umask 077
    {
      printf 'mode\tdeployment-test\n'
      printf 'release\t%s\n' "$release"
      printf 'source\t%s\n' "$source"
      printf 'gate\tkind\tstatus\texit\troot_blocker\n'
    } > "$SRX_DEPLOYMENT_TEST_LEDGER_TMP"
  )
}

finalize_deployment_test_ledger() {
  [ "$deployment_test" = true ] || return 0
  [ -n "${SRX_DEPLOYMENT_TEST_LEDGER_TMP:-}" ] || return 0
  [ -f "$SRX_DEPLOYMENT_TEST_LEDGER_TMP" ] || return 0
  mv "$SRX_DEPLOYMENT_TEST_LEDGER_TMP" "$SRX_DEPLOYMENT_TEST_LEDGER"
  echo "SRX_DEPLOYMENT_TEST_LEDGER=$SRX_DEPLOYMENT_TEST_LEDGER" >&2
}

deployment_test_gate_recorded() {
  [ -n "${SRX_DEPLOYMENT_TEST_LEDGER_TMP:-}" ] \
    && [ -f "$SRX_DEPLOYMENT_TEST_LEDGER_TMP" ] \
    && grep -q "^$1"$'\t' "$SRX_DEPLOYMENT_TEST_LEDGER_TMP"
}

record_blocked_deployment_pipeline() {
  [ "$deployment_test" = true ] || return 0
  local blocker="$1" entry gate kind
  local -a blocked_gates=(
    activation:mutation backup-lifecycle-exclusion:mutation lifecycle-deploying:readback
    deployment-selection:mutation
    odoo-database-readiness:service odoo-eip-hold:mutation senaite-eip-hold:mutation
    odoo-module-reconciliation:reconciliation odoo-state-readback:readback
    doctor-fee-route-readback:readback
    compose-convergence:mutation analytics-connector-reconciliation:reconciliation
    openmrs-readiness:service
    bed-occupancy-openmrs-readback:readback odoo-eip-exact-release:service
    senaite-readiness:service d20-reconciliation:reconciliation
    senaite-profile-reconciliation:reconciliation identity-reconciliation:mutation
    orthanc-eip-authorization-preflight:readback orthanc-eip-identity-refresh:service
    orthanc-eip-first-start:readback authority-organization-reconciliation:mutation
    managed-profile-reconciliation:mutation proxy-restart:mutation
    managed-profile-sso-signin:mutation managed-profile-access-readback:readback
    odoo-outpatient-cash-reconciliation:reconciliation
    odoo-setup-readback:readback
    o3-readiness:readback
    senaite-route-readback:readback senaite-eip-exact-release:service
    senaite-current-state:readback runtime-observation:readback
    release-status:readback provenance:readback
    d20-runtime:readback ready:terminal
  )
  if [ "$ENABLE_ORTHANC" = true ]; then
    blocked_gates+=(orthanc-eip-hold:mutation)
    record_deployment_test_gate orthanc-service-deprojection mutation NOT_APPLICABLE 0
  else
    blocked_gates+=(orthanc-service-deprojection:mutation)
    record_deployment_test_gate orthanc-eip-hold mutation NOT_APPLICABLE 0
  fi
  for entry in "${blocked_gates[@]}"; do
    gate="${entry%%:*}"
    kind="${entry#*:}"
    deployment_test_gate_recorded "$gate" ||
      record_deployment_test_gate "$gate" "$kind" BLOCKED 0 "$blocker"
  done
  record_deployment_test_gate backup-lifecycle-resume mutation NOT_APPLICABLE 0
}

# Early TLS preflight before OpenBao bootstrap or snapshot work so a fresh
# host without certificates fails in <1s with zero partial host state.
site_env_file="$SRX_HOST_CONFIG_ROOT/deploy/site.env"
effective_config_value() {
  local key="$1" val="" f found
  for f in "$REPO_ROOT/ozone/ozone-docker-compose/.env" "$REPO_ROOT/deploy/golden.env" "$site_env_file"; do
    [ -f "$f" ] || continue
    found="$(sed -n "s/^${key}=//p" "$f" | tail -n1)"
    [ -z "$found" ] || val="$found"
  done
  printf '%s' "$val"
}
if [ "$command" = build ] && [ "$build_only" = false ] \
    && [ "${SRX_BUILD_SNAPSHOT:-0}" != 1 ] && [ "${SRX_DEPLOY_SNAPSHOT:-0}" != 1 ]; then
  effective_scheme="${SERVER_SCHEME:-$(effective_config_value SERVER_SCHEME)}"
  if [ "$effective_scheme" = https ]; then
    for tls_file in "$SRX_HOST_CONFIG_ROOT/deploy/tls/sekmet-origin.crt" "$SRX_HOST_CONFIG_ROOT/deploy/tls/sekmet-origin.key"; do
      if [ ! -f "$tls_file" ]; then
        echo "ERROR: TLS certificate material missing: $tls_file" >&2
        echo "       place your domain cert/key under deploy/tls/ (see README.md Quick Start)" >&2
        exit 78
      fi
    done
  fi
fi

# HIS-0020 D216: OpenBao is tracked setup state and precedes every release
# path. Before the environment is loaded, restore it when absent (a new server
# or after the golden reset) or verify it when present; drift fails closed.
if { [ "$command" = build ] || [ "$command" = deploy-release ]; } \
    && [ "$SRX_DEPLOYMENT_SCOPE" = live ] \
    && [ "${SRX_BUILD_SNAPSHOT:-0}" != 1 ] && [ "${SRX_DEPLOY_SNAPSHOT:-0}" != 1 ]; then
  bash "$REPO_ROOT/deploy/secrets-control.sh" ensure
fi
if [ "$command" = secrets ]; then
  shift
  exec bash "$REPO_ROOT/deploy/secrets-control.sh" "$@"
fi
if [ "$SRX_DEPLOYMENT_SCOPE" = live ] && [ "${SRX_SECRET_LIFECYCLE_LOCK_HELD:-}" != 1 ]; then
  SECRETS_STATE="${SRX_SECRETS_STATE_ROOT:-/opt/srx-his-secrets-state}"
  mkdir -p "$SECRETS_STATE"
  exec 7>"$SECRETS_STATE/lifecycle.lock"
  flock -s 7
fi
build_command=false
deployment_activation_status=0
case "$command" in
  build|build-check) build_command=true ;;
esac

if [ "$SRX_DEPLOYMENT_SCOPE" = live ] && [ "$command" = down ]; then
  for argument in "${@:2}"; do
    case "$argument" in
      -v|--volumes)
        if [ "${SRX_GOLDEN_LIVE_RESET_CONFIRM:-}" != DELETE-LIVE-SRX-HIS-APPLICATION-STATE ] \
          || [ "${SRX_ACCEPT_NO_DATA_ROLLBACK:-}" != true ]; then
          echo "ERROR: destructive volume removal is prohibited in live scope" >&2
          echo "       use the guarded golden live-reset orchestrator" >&2
          exit 78
        fi
        ;;
    esac
  done
fi

# Orthanc is part of the normal RC3 build and deployment graph. This switch is
# resolved before release planning so build units and the detached snapshot see
# one decision. Honor deploy/site.env when unset in the caller's environment.
if [ -z "${ENABLE_ORTHANC:-}" ]; then
  ENABLE_ORTHANC="$(effective_config_value ENABLE_ORTHANC)"
fi
: "${ENABLE_ORTHANC:=true}"
for feature in ENABLE_ORTHANC; do
  case "${!feature}" in
    true|false) ;;
    *) echo "ERROR: $feature must be true or false" >&2; exit 2 ;;
  esac
  export "$feature"
done

if [ "${SRX_RELEASE_ACCEPTANCE_ELIGIBLE:-true}" = false ]; then
  echo "WARNING: this release is not eligible for RC3 or Golden acceptance" >&2
fi

case "$command" in
  scope-status)
    [ "$#" -eq 1 ] || { echo "usage: srx-compose.sh scope-status" >&2; exit 2; }
    python3 - "$SRX_DEPLOYMENT_SCOPE" "$COMPOSE_PROJECT_NAME" "$STATE_ROOT" "$BUILD_WORKTREES" "$SRX_BUILD_CACHE_ROOT" "$DEFAULT_LOCAL_ENV_FILE" <<'PY'
import json, sys
keys = ("scope", "composeProject", "stateRoot", "buildWorktrees", "buildCacheRoot", "secretsFile")
print(json.dumps(dict(zip(keys, sys.argv[1:])), sort_keys=True))
PY
    exit 0
    ;;
  deploy-release)
    [ "$#" -eq 2 ] || { echo "usage: srx-compose.sh deploy-release <release-id>" >&2; exit 2; }
    deploy_release_id="$2"
    command=deploy-release-schedule
    set -- "$command"
    ;;
  deploy-release-internal)
    [ "${SRX_DEPLOY_SNAPSHOT:-0}" = 1 ] || {
      echo "ERROR: deploy-release-internal is reserved for the exact-source scheduler" >&2
      exit 78
    }
    [ "$#" -eq 2 ] || { echo "ERROR: internal deploy-release requires one release ID" >&2; exit 2; }
    internal_release_id="$2"
    internal_manifest="$STATE_ROOT/releases/$internal_release_id/manifest.json"
    internal_source_revision="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["sourceRevision"])' "$internal_manifest")"
    activation_status=0
    SRX_RELEASE_CONVERGENCE_INTERNAL=1 \
      python3 "$REPO_ROOT/tools/release-state.py" activate \
        --state "$STATE_ROOT" "$internal_release_id" || activation_status=$?
    if [ "$activation_status" -ne 0 ]; then
      if [ "$deployment_test" = true ]; then
        deployment_activation_status="$activation_status"
        export SRX_RELEASE_TAG="$internal_release_id"
        export SRX_SOURCE_REVISION="$internal_source_revision"
        export DISTRO_PATH
        DISTRO_PATH="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["distroPath"])' "$internal_manifest")"
        record_deployment_test_gate activation mutation FAIL "$activation_status" activation
      else
        python3 "$REPO_ROOT/tools/release-state.py" lifecycle \
          --state "$STATE_ROOT" --status failed \
          --source-head "$internal_source_revision" --gate activate \
          --exit-code "$activation_status" "$internal_release_id" || true
        echo "SRX_RELEASE_FAILED release=$internal_release_id gate=activate exit=$activation_status" >&2
        exit "$activation_status"
      fi
    else
      record_deployment_test_gate activation mutation PASS 0
    fi
    set -- "$command"
    ;;
  activate)
    [ "$#" -eq 2 ] || { echo "usage: srx-compose.sh activate <release-id>" >&2; exit 2; }
    echo "ERROR: direct release activation is prohibited; use build or deploy-release" >&2
    exit 78
    ;;
esac

mapfile -t local_images < <(
  grep -Ev '^[[:space:]]*(#|$)' "$REPO_ROOT/deploy/local-source-images.txt"
)
if [ "$ENABLE_ORTHANC" != true ]; then
  filtered_images=()
  for image in "${local_images[@]}"; do
    case "$image" in orthanc|orthanc-auth-service) continue ;; esac
    filtered_images+=("$image")
  done
  local_images=("${filtered_images[@]}")
fi
active_value() {
  local key="$1" file="$2"
  [ -f "$file" ] || return 0
  sed -n "s/^${key}=//p" "$file" | tail -1
}

source_has_clinical_request_boundary() {
  local source="$1" status
  if ! git -C "$REPO_ROOT" cat-file -e "${CLINICAL_REQUEST_BOUNDARY_COMMIT}^{commit}" 2>/dev/null; then
    return 0
  fi
  if git -C "$REPO_ROOT" merge-base --is-ancestor \
      "$CLINICAL_REQUEST_BOUNDARY_COMMIT" "$source"; then
    return 0
  else
    status=$?
  fi
  [ "$status" -eq 1 ] && return 1
  echo "ERROR: cannot resolve clinical-request boundary ancestry for $source" >&2
  return "$status"
}

source_has_doctor_fee_boundary() {
  local source="$1" status
  if ! git -C "$REPO_ROOT" cat-file -e "${DOCTOR_FEE_BOUNDARY_COMMIT}^{commit}" 2>/dev/null; then
    return 0
  fi
  if git -C "$REPO_ROOT" merge-base --is-ancestor \
      "$DOCTOR_FEE_BOUNDARY_COMMIT" "$source"; then
    return 0
  else
    status=$?
  fi
  [ "$status" -eq 1 ] && return 1
  echo "ERROR: cannot resolve doctor-fee boundary ancestry for $source" >&2
  return "$status"
}

run_release_odoo_shell() {
  local release_root="$1" database="" value file
  shift
  for file in \
      "$release_root/ozone/ozone-docker-compose/.env" \
      "$release_root/deploy/golden.env" \
      "${SRX_HOST_CONFIG_ROOT:-$REPO_ROOT}/deploy/site.env" \
      "${SRX_LOCAL_ENV_FILE:-$DEFAULT_LOCAL_ENV_FILE}"; do
    value="$(active_value ODOO_DATABASE "$file")"
    [ -z "$value" ] || database="$value"
  done
  [ -n "$database" ] || {
    echo "ERROR: ODOO_DATABASE is absent from the deployment environment" >&2
    return 1
  }
  bash "$release_root/deploy/srx-compose.sh" run --rm --no-deps \
    --entrypoint /bin/bash -e "ODOO_DB_NAME=$database" "$@" odoo -lc '
      mkdir -p /etc/odoo
      envsubst < /etc/properties/odoo.conf > /etc/odoo/odoo.conf
      [ -d "${INITIALIZER_DATA_FILES_PATH:-}" ] || {
        echo "ERROR: Odoo initializer data directory is absent" >&2
        exit 2
      }
      shopt -s globstar nullglob
      initializer_files=("$INITIALIZER_DATA_FILES_PATH"/**/*.csv)
      [ "${#initializer_files[@]}" -gt 0 ] || {
        echo "ERROR: Odoo initializer contains no CSV files" >&2
        exit 2
      }
      for initializer_file in "${initializer_files[@]}"; do
        envsubst < "$initializer_file" | sponge "$initializer_file"
      done
      exec python3 /opt/odoo/odoo-bin shell \
        --config /etc/odoo/odoo.conf --without-demo=all \
        -d "${ODOO_DB_NAME:-odoo}" \
        --db_host "${HOST:-postgresql}" --db_port "${PORT:-5432}" \
        --db_user "$USER" --db_password "$PASSWORD" --no-http
    '
}

active_doctor_fee_completion_count() {
  run_release_odoo_shell "$REPO_ROOT" <<'PY' \
    | sed -n 's/^SRX_DOCTOR_FEE_COMPLETION_COUNT=//p'
count = env["sale.order.line"].search_count(
    [("srx_completion_source_version", "!=", False)]
)
print(f"SRX_DOCTOR_FEE_COMPLETION_COUNT={count}")
PY
}

odoo_reconciliation_performed=false
odoo_reconciliation_fingerprint() {
  local release_root="$1" addons
  addons="$(sed -n 's/^ODOO_ADDONS=//p' "$release_root/deploy/golden.env" | tail -n1)"
  [ -n "$addons" ] || return 2
  if [ "${ENABLE_SSO:-true}" = true ]; then
    addons+=",auth_oidc,auth_oauth_autologin,sso_user_roles"
  fi
  python3 - "$SRX_DEPLOYMENT_PLAN_PATH" "$addons" "${ENABLE_SSO:-true}" <<'PY'
import hashlib, json, sys
plan = json.load(open(sys.argv[1], encoding="utf-8"))
service = plan["serviceFingerprints"].get("odoo")
if not service:
    raise SystemExit("deployment plan has no Odoo service fingerprint")
payload = {"schemaVersion": 2, "serviceFingerprint": service,
           "addons": sys.argv[2].split(","), "sso": sys.argv[3]}
print(hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest())
PY
}

odoo_reconciliation_receipt_matches() {
  local release_root="$1" fingerprint
  fingerprint="$(odoo_reconciliation_fingerprint "$release_root")" || return $?
  bash "$release_root/deploy/srx-compose.sh" run --rm --no-deps \
    --entrypoint /bin/sh -e "SRX_ODOO_STATE_FINGERPRINT=$fingerprint" odoo -ec '
      test -r /mnt/checksums/srx-release-odoo-modules-v2.sha256
      test "$(cat /mnt/checksums/srx-release-odoo-modules-v2.sha256)" = "$SRX_ODOO_STATE_FINGERPRINT"
    '
}

reconcile_release_odoo_modules() {
  local release_root="$1" addons status=0 odoo_reconcile_log fingerprint
  addons="$(sed -n 's/^ODOO_ADDONS=//p' "$release_root/deploy/golden.env" | tail -n1)"
  [ -n "$addons" ] || {
    echo "ERROR: the canonical ODOO_ADDONS set is empty" >&2
    return 2
  }
  if [ "${ENABLE_SSO:-true}" = true ]; then
    addons+=",auth_oidc,auth_oauth_autologin,sso_user_roles"
  fi
  fingerprint="$(odoo_reconciliation_fingerprint "$release_root")" || return $?
  if odoo_reconciliation_receipt_matches "$release_root"; then
    odoo_reconciliation_performed=false
    echo "SRX_ODOO_RECONCILIATION=REUSE fingerprint=$fingerprint"
    return 0
  fi
  odoo_reconciliation_performed=true
  echo "SRX_ODOO_RECONCILIATION=RUN fingerprint=$fingerprint"
  bash "$release_root/deploy/srx-compose.sh" stop odoo || return $?
  mkdir -p "$STATE_ROOT/tmp" || return $?
  odoo_reconcile_log="$(mktemp "$STATE_ROOT/tmp/odoo-module-reconcile.XXXXXX.log")" \
    || return $?
  # The image entrypoint maps ADDONS_LIST to Odoo's native -i option. The
  # explicit -u below upgrades the same complete selection in this one gate.
  if bash "$release_root/deploy/srx-compose.sh" run --rm --no-deps \
      -e "ADDONS_LIST=$addons" odoo -u "$addons" --stop-after-init \
      2>&1 | tee "$odoo_reconcile_log"; then
    status=0
  else
    status="$?"
  fi
  if grep -Fq "odoo.modules.registry: Failed to load registry" "$odoo_reconcile_log" \
      || grep -Fq "odoo.service.server: Failed to initialize database" "$odoo_reconcile_log"; then
    echo "SRX_ODOO_RECONCILIATION_FATAL=registry-initialization" >&2
    [ "$status" -ne 0 ] || status=1
  fi
  rm -f "$odoo_reconcile_log"
  return "$status"
}

verify_release_odoo_modules_installed() {
  local release_root="$1" addons fingerprint
  addons="$(sed -n 's/^ODOO_ADDONS=//p' "$release_root/deploy/golden.env" | tail -n1)"
  [ -n "$addons" ] || {
    echo "ERROR: the canonical ODOO_ADDONS set is empty" >&2
    return 2
  }
  if [ "${ENABLE_SSO:-true}" = true ]; then
    addons+=",auth_oidc,auth_oauth_autologin,sso_user_roles"
  fi
  if run_release_odoo_shell "$release_root" \
    -e "SRX_SELECTED_ODOO_ADDONS=$addons" -e "SRX_ENABLE_SSO=${ENABLE_SSO:-true}" <<'PY'
import json
import os

addons = os.environ["SRX_SELECTED_ODOO_ADDONS"].split(",")
if not addons or any(not name for name in addons) or len(addons) != len(set(addons)):
    raise RuntimeError("selected Odoo addon list is empty or contains duplicates")
records = env["ir.module.module"].sudo().search([("name", "in", addons)])
states = {record.name: record.state for record in records}
invalid = {
    name: states.get(name, "missing")
    for name in addons
    if states.get(name) != "installed"
}
if invalid:
    raise RuntimeError(
        "missing or non-installed selected Odoo addons: "
        + json.dumps(invalid, sort_keys=True)
    )
print(f"SRX_ODOO_SELECTED_MODULES=PASS selected={len(addons)} installed={len(states)}")

if os.environ["SRX_ENABLE_SSO"] == "true":
    provider = env.ref("init.provider_keycloak", raise_if_not_found=False)
    if not provider or len(provider) != 1:
        raise RuntimeError("canonical Keycloak OAuth provider is absent")
    public_keycloak = os.environ.get("KEYCLOAK_URL", "").rstrip("/")
    if not public_keycloak:
        raise RuntimeError("public Keycloak URL is absent from Odoo runtime")
    expected_auth = f"{public_keycloak}/realms/sekmet/protocol/openid-connect/auth"
    expected_logout = f"{public_keycloak}/realms/sekmet/protocol/openid-connect/logout"
    if provider.auth_endpoint != expected_auth or provider.end_session_endpoint != expected_logout:
        raise RuntimeError(
            "canonical Keycloak OAuth provider endpoints are not converged"
        )
    print("SRX_ODOO_OAUTH_PROVIDER=PASS provider=init.provider_keycloak")

requests = env["srx.clinical.request"]
if requests._name != "srx.clinical.request":
    raise RuntimeError("clinical-request model readback failed")
if not callable(getattr(requests, "srx_apply_clinical_request", None)):
    raise RuntimeError("clinical-request RPC readback failed")
print("SRX_CLINICAL_REQUEST_BOUNDARY=PASS model=srx.clinical.request method=srx_apply_clinical_request")

finance = env["ir.module.module"].search(
    [("name", "=", "srx_hospital_finance")], limit=1
)
if not finance or finance.state != "installed":
    raise RuntimeError("hospital-finance addon is not installed")
if finance.latest_version != "17.0.2.1.18":
    raise RuntimeError(
        f"hospital-finance addon version is {finance.latest_version!r}, "
        "expected '17.0.2.1.18'"
    )
required = {
    "res.partner": {"srx_openmrs_provider_uuid", "srx_doctor_fee_mode", "srx_doctor_fee_value"},
    "res.company": {"srx_doctor_fee_expense_account_id", "srx_doctor_fee_journal_id"},
    "sale.order.line": {
        "srx_completion_source_version", "srx_completion_digest",
        "srx_performer_provider_uuid", "srx_doctor_fee_state",
    },
    "account.move": {
        "srx_doctor_fee_sale_line_id", "srx_doctor_fee_completion_version",
        "srx_doctor_fee_completion_digest",
    },
}
for model_name, field_names in required.items():
    missing_fields = field_names - set(env[model_name]._fields)
    if missing_fields:
        raise RuntimeError(f"{model_name} doctor-fee fields absent: {sorted(missing_fields)}")
lines = env["sale.order.line"]
if not callable(getattr(lines, "srx_apply_doctor_fee", None)):
    raise RuntimeError("doctor-fee RPC readback failed")
admitted = lines.search_count([("srx_completion_source_version", "!=", False)])
first = lines.search(
    [("srx_completion_source_version", "!=", False)],
    order="srx_completion_datetime asc, id asc",
    limit=1,
)
watermark = (
    f"version={first.srx_completion_source_version} completed_at={first.srx_completion_datetime}"
    if first else "absent"
)
print(
    "SRX_DOCTOR_FEE_ODOO_BOUNDARY=PASS "
    f"addon={finance.latest_version} method=srx_apply_doctor_fee "
    f"admitted={admitted} first_watermark={watermark}"
)

claims = env["ir.module.module"].search(
    [("name", "=", "srx_hospital_claims")], limit=1
)
if not claims or claims.state != "installed":
    raise RuntimeError("hospital-claims addon is not installed")
if claims.latest_version != "17.0.1.3.0":
    raise RuntimeError(
        f"hospital-claims addon version is {claims.latest_version!r}, expected '17.0.1.3.0'"
    )
occupancies = env["srx.bed.occupancy"]
if occupancies._name != "srx.bed.occupancy":
    raise RuntimeError("bed-occupancy model readback failed")
if not callable(getattr(occupancies, "srx_apply_bed_occupancy", None)):
    raise RuntimeError("bed-occupancy RPC readback failed")
cutover = env["ir.config_parameter"].sudo().get_param("srx.bed.occupancy.cutover_at")
if not cutover:
    raise RuntimeError("bed-occupancy cutover watermark is absent")
print(
    "SRX_BED_OCCUPANCY_ODOO_BOUNDARY=PASS "
    f"addon={claims.latest_version} model=srx.bed.occupancy "
    f"method=srx_apply_bed_occupancy cutover_at={cutover}"
)
PY
  then
    :
  else
    return $?
  fi
  if [ "$odoo_reconciliation_performed" = true ]; then
    fingerprint="$(odoo_reconciliation_fingerprint "$release_root")" || return $?
    bash "$release_root/deploy/srx-compose.sh" run --rm --no-deps \
      --entrypoint /bin/sh -e "SRX_ODOO_STATE_FINGERPRINT=$fingerprint" odoo -ec '
        # A module upgrade overwrites what these Initializer files set (it
        # deletes odoo_initializer-owned settings and reloads module actions),
        # so the next Odoo start reapplies them (HIS-0020 D222).
        rm -f /mnt/checksums/setting/*.checksum /mnt/checksums/company/*.checksum \
          /mnt/checksums/currency/*.checksum /mnt/checksums/partner/*.checksum
        umask 077
        temporary=/mnt/checksums/.srx-release-odoo-modules-v2.$$
        trap '\''rm -f "$temporary"'\'' EXIT
        printf "%s\\n" "$SRX_ODOO_STATE_FINGERPRINT" > "$temporary"
        mv "$temporary" /mnt/checksums/srx-release-odoo-modules-v2.sha256
        trap - EXIT
      '
    echo "SRX_ODOO_RECONCILIATION_RECEIPT=PASS fingerprint=$fingerprint"
  else
    echo "SRX_ODOO_RECONCILIATION_RECEIPT=REUSED"
  fi
}

# The seeded company currency and the Initializer settings survive a release
# (HIS-0020 D222): the company is in EGP, OdooBot is off for new users and the
# publisher cron stays inactive.
verify_release_odoo_setup() {
  local release_root="$1"
  run_release_odoo_shell "$release_root" <<'PY'
company = env.ref("base.main_company")
egp = env.ref("base.EGP")
if company.currency_id != egp or not egp.active:
    raise RuntimeError(f"company currency is {company.currency_id.name}, expected active EGP")
default = env["ir.default"].sudo()._get("res.users", "odoobot_state")
if default != "disabled":
    raise RuntimeError(f"new users' OdooBot state defaults to {default!r}, expected 'disabled'")
cron = env.ref("mail.ir_cron_module_update_notification").sudo()
if cron.active:
    raise RuntimeError("the publisher update-notification cron is active")
print(f"SRX_ODOO_SETUP=PASS company={company.name!r} currency={egp.name} odoobot=disabled publisher_cron=inactive")
PY
}

reconcile_release_odoo_outpatient_cash() {
  local release_root="$1" actor_uid
  # shellcheck source=../tools/sekmet-access-profiles.sh
  source "$release_root/tools/sekmet-access-profiles.sh"
  actor_uid="$(sekmet_profile_email hospital-admin)" || return $?
  [ -n "$actor_uid" ] || {
    echo "ERROR: hospital-admin has no canonical email" >&2
    return 2
  }
  run_release_odoo_shell "$release_root" \
    -e "SRX_OUTPATIENT_CASH_ACTOR_UID=$actor_uid" <<'PY'
import os

actor_uid = os.environ["SRX_OUTPATIENT_CASH_ACTOR_UID"]
providers = env["auth.oauth.provider"].sudo().search(
    [("client_id", "=", "sekmet-erp"), ("enabled", "=", True)]
)
if len(providers) != 1:
    raise RuntimeError("active sekmet-erp Odoo OAuth provider is ambiguous or absent")
actors = env["res.users"].sudo().search(
    [
        ("oauth_provider_id", "=", providers.id),
        ("oauth_uid", "=", actor_uid),
        ("active", "=", True),
    ]
)
if len(actors) != 1:
    raise RuntimeError("hospital-admin does not map to exactly one active Odoo user")
actor = actors
config = env.ref(
    "point_of_sale.pos_config_main",
    raise_if_not_found=False,
)
if not config or len(config) != 1:
    raise RuntimeError("native main POS configuration is absent")
company = env.ref("base.main_company")
# The additional desks own their cash methods (HIS-0020 D222); the main desk
# keeps the company's one native cash method.
methods = env["pos.payment.method"].sudo().search(
    [
        ("company_id", "=", company.id),
        ("active", "=", True),
        ("is_cash_count", "=", True),
    ]
) - env["pos.config"]._srx_extra_cash_payment_methods()
if len(methods) != 1:
    raise RuntimeError("main company must expose exactly one active native cash method")
active_states = ("opening_control", "opened")
legacy = env.ref(
    "srx_hospital_finance.pos_config_outpatient_cash",
    raise_if_not_found=False,
)
if legacy and legacy != config:
    legacy_sessions = env["pos.session"].sudo().search(
        [("config_id", "=", legacy.id), ("state", "in", active_states)]
    )
    if legacy_sessions:
        raise RuntimeError("retired duplicate Outpatient Cash Desk has an active session")
    if legacy.active:
        legacy.sudo().write({"active": False})
        env.cr.commit()
active_config_sessions = env["pos.session"].sudo().search(
    [("config_id", "=", config.id), ("state", "in", active_states)]
)
valid_pos_journal = (
    config.journal_id
    and config.journal_id.company_id == company
    and config.journal_id.type in ("general", "sale")
)
valid_invoice_journal = (
    config.invoice_journal_id
    and config.invoice_journal_id.company_id == company
    and config.invoice_journal_id.type == "sale"
)
if not valid_pos_journal or not valid_invoice_journal:
    raise RuntimeError("native main POS accounting journals are invalid")
if (
    config.active
    and config.company_id == company
    and config.payment_method_ids == methods
    and config.name != "Outpatient Cash Desk"
):
    config.sudo().write({"name": "Outpatient Cash Desk"})
    env.cr.commit()
configuration_is_exact = (
    config.active
    and config.name == "Outpatient Cash Desk"
    and config.company_id == company
    and config.payment_method_ids == methods
)
if active_config_sessions and not configuration_is_exact:
    raise RuntimeError("active Outpatient Cash Desk configuration has drifted")
if not active_config_sessions and not configuration_is_exact:
    config.sudo().write(
        {
            "active": True,
            "name": "Outpatient Cash Desk",
            "company_id": company.id,
            "payment_method_ids": [(6, 0, methods.ids)],
        }
    )
    env.cr.commit()
actor_sessions = env["pos.session"].sudo().search(
    [("user_id", "=", actor.id), ("state", "in", active_states)]
)
if len(actor_sessions) > 1:
    raise RuntimeError("hospital-admin has more than one active POS session")
if actor_sessions and actor_sessions.config_id != config:
    raise RuntimeError("hospital-admin has an active session on another POS configuration")
sessions = env["pos.session"].sudo().search(
    [
        ("config_id", "=", config.id),
        ("user_id", "=", actor.id),
        ("state", "in", active_states),
    ]
)
if len(sessions) > 1:
    raise RuntimeError("hospital-admin has more than one active Outpatient Cash Desk session")
if not sessions:
    conflicting = env["pos.session"].sudo().search(
        [("config_id", "=", config.id), ("state", "in", active_states)]
    )
    if conflicting:
        raise RuntimeError("Outpatient Cash Desk is active for another user")
    config.with_user(actor).open_ui()
    env.cr.commit()
    sessions = env["pos.session"].sudo().search(
        [
            ("config_id", "=", config.id),
            ("user_id", "=", actor.id),
            ("state", "in", active_states),
        ]
    )
if len(sessions) != 1:
    raise RuntimeError("Outpatient Cash Desk session activation failed")
extra_desks = env["pos.config"].sudo()._srx_ensure_cash_desks(config)
env.cr.commit()
if len(extra_desks) != 2 or any(
    len(desk.payment_method_ids.filtered("is_cash_count")) != 1 for desk in extra_desks
):
    raise RuntimeError("the additional outpatient cash desks are not converged")
print(f"SRX_OUTPATIENT_CASH_DESKS=PASS desks={1 + len(extra_desks)}")
print(
    "SRX_OUTPATIENT_CASH_ACTIVATION=PASS "
    f"config={config.id} method={methods.id} session={sessions.id} "
    f"state={sessions.state} actor={actor.id}"
)
PY
}

# Stage the Authority tools inside the Authority service, run one of them with
# the Keycloak admin service-account secret, and remove the stage again.
run_release_authority_tool() {
  local release_root="$1" tool="$2" status=0 cleanup_status=0 admin_secret
  shift 2
  local authority_stage=/tmp/srx-authority-release-reconcile
  local secret_file="${SRX_LOCAL_ENV_FILE:-$DEFAULT_LOCAL_ENV_FILE}"
  admin_secret="$(sed -n 's/^KEYCLOAK_ADMIN_SA_CLIENT_SECRET=//p' \
    "$secret_file" | tail -n1)"
  [ -n "$admin_secret" ] || {
    echo "ERROR: KEYCLOAK_ADMIN_SA_CLIENT_SECRET is absent from OpenBao materialization" >&2
    return 2
  }
  tar -C "$release_root" -cf - tools/reconcile-sekmet-authority.py \
    tools/verify-sekmet-authority.py contracts/sekmet-iam \
    | bash "$release_root/deploy/srx-compose.sh" exec -T sekmet-authority \
      sh -eu -c 'stage=/tmp/srx-authority-release-reconcile; if [ -d "$stage" ]; then find "$stage" -xdev -depth -delete; fi; mkdir -p "$stage"; tar -xf - -C "$stage"' \
    || return $?
  export KEYCLOAK_ADMIN_SA_CLIENT_SECRET="${admin_secret}"
  bash "$release_root/deploy/srx-compose.sh" exec -T \
    -e KEYCLOAK_ADMIN_SA_CLIENT_SECRET \
    -e KEYCLOAK_INTERNAL_URL=http://keycloak:8080 \
    sekmet-authority python3 "$authority_stage/tools/$tool" "$@" || status=$?
  bash "$release_root/deploy/srx-compose.sh" exec -T sekmet-authority \
    find "$authority_stage" -xdev -depth -delete || cleanup_status=$?
  unset KEYCLOAK_ADMIN_SA_CLIENT_SECRET admin_secret
  [ "$status" -eq 0 ] || return "$status"
  return "$cleanup_status"
}

reconcile_release_authority_organization() {
  local release_root="$1" authority_plan authority_digest
  authority_plan="$(python3 "$release_root/tools/reconcile-sekmet-authority.py")" || return $?
  authority_digest="$(python3 -c 'import json,sys; print(json.load(sys.stdin)["acceptDigest"])' \
    <<<"$authority_plan")" || return $?
  [ -n "$authority_digest" ] || {
    echo "ERROR: Authority reconciliation produced no accepted digest" >&2
    return 2
  }
  run_release_authority_tool "$release_root" reconcile-sekmet-authority.py \
    --apply --accept-digest "$authority_digest"
}

# The Authority readback resolves a role through an ordinary user. On an empty
# realm the first ordinary users are the managed profiles, which need the
# reconciled Authority organization first, so the readback follows them.
verify_release_authority_organization() {
  run_release_authority_tool "$1" verify-sekmet-authority.py
}

reconcile_release_managed_profiles() {
  local release_root="$1"
  bash "$release_root/tools/seed-sekmet-user.sh" golden-test &&
    bash "$release_root/tools/seed-sekmet-user.sh" hospital-admin
}

# Odoo, OpenMRS, SENAITE and Superset each create a managed profile's user and
# map its roles only at its first SSO sign-in, which reaches them through the
# restarted public proxy. Both protected profiles sign into all four on every
# release (HIS-0020 D211, D217); the access readback then proves both, and the
# outpatient cash desk opens as hospital-admin's Odoo user (D181).
signin_release_managed_profiles() {
  local release_root="$1"
  bash "$release_root/tools/seed-sekmet-user.sh" golden-test --sso-signin &&
    bash "$release_root/tools/seed-sekmet-user.sh" hospital-admin --sso-signin
}

overlay_analytics_runtime_files() {
  local distro="${1:?release distro required}" helper
  local target="$distro/srx-runtime/deploy"
  mkdir -p "$target"
  # These helpers execute directly from DISTRO_PATH; they are not Maven
  # artifacts. Copy them from the exact detached build snapshot after the
  # runtime artifact image is exported so script-only fixes never invalidate
  # the 239-module reactor, while the immutable release still owns their exact
  # bytes for activation, rollback and reconciliation receipts.
  for helper in analytics-one-shot-reconcile.sh \
    analytics-postgres-reconcile.sh kafka-topic-reconcile.sh; do
    cp -a "$REPO_ROOT/deploy/$helper" "$target/$helper"
  done
}

# A build always runs from a detached worktree at one exact revision. The lock
# prevents duplicate schedulers, while the detached tree lets normal pushes
# update /opt/srx-his without changing files underneath an active BuildKit DAG.
if [ "$build_command" = true ] && [ "${SRX_BUILD_SNAPSHOT:-0}" != 1 ]; then
  # Every exact-snapshot subprocess in this lifecycle needs the snapshot marker
  # and stable host root, not only the image-build subprocess. Export both once
  # so activate, Compose, reconciliation and readiness inherit the same owners.
  export SRX_BUILD_SNAPSHOT=1
  export SRX_PRIMARY_ROOT="$REPO_ROOT"
  mkdir -p "$STATE_ROOT/candidates" "$STATE_ROOT/history" "$BUILD_WORKTREES"
  exec 9>"$STATE_ROOT/build.lock"
  if ! flock -n 9; then
    echo "ERROR: another SRX HIS build owns $STATE_ROOT/build.lock" >&2
    exit 75
  fi

  # Hold this stable source-sync lock through Git cleanup, clean-source capture,
  # detached worktree creation and source-graph validation. Once the snapshot
  # is proven, main may advance freely without changing this lifecycle.
  source_sync_lock_owned=true
  SOURCE_SYNC_LOCK="${SRX_SOURCE_SYNC_LOCK:-/opt/srx-his-state/source-sync.lock}"
  mkdir -p "$(dirname "$SOURCE_SYNC_LOCK")"
  exec 6>"$SOURCE_SYNC_LOCK"
  flock 6

  # Refuse to begin a build without safe headroom. The preflight shares this
  # build lock and source-sync lock, so cleanup cannot race another scheduler,
  # its detached tree or a promotion fast-forward.
  bash "$REPO_ROOT/tools/srx-gc.sh" preflight --lock-held

  # One invocation owns exactly the revision observed here. A later primary
  # HEAD is reported after candidate formation; it never changes this build's
  # source or starts another build implicitly.
  {
    if [ -n "$(git -C "$REPO_ROOT" status --porcelain=v1 --untracked-files=all)" ]; then
      echo "ERROR: the VPS primary worktree must be clean before a build" >&2
      git -C "$REPO_ROOT" status --short >&2
      exit 86
    fi

    source_revision="$(git -C "$REPO_ROOT" rev-parse HEAD)"
    build_id="$(date -u +%Y%m%dT%H%M%SZ)-$$"
    release_tag="git-${source_revision:0:12}-$build_id"
    initialize_deployment_test_ledger "$release_tag" "$source_revision"
    snapshot="$BUILD_WORKTREES/.snapshot"
    old_tag="$(active_value SRX_RELEASE_TAG "$ACTIVE_RELEASE")"
    if [ -e "$snapshot" ]; then
      git -C "$snapshot" rev-parse --is-inside-work-tree >/dev/null 2>&1 || {
        echo "ERROR: persistent build snapshot is not a registered Git worktree: $snapshot" >&2
        exit 86
      }
      if [ -n "$(git -C "$snapshot" status --porcelain=v1 --untracked-files=all)" ]; then
        echo "ERROR: persistent build snapshot is dirty: $snapshot" >&2
        git -C "$snapshot" status --short >&2
        exit 86
      fi
      git -C "$snapshot" switch --detach "$source_revision" >/dev/null
      echo "SRX_BUILD_SNAPSHOT=REUSED source=$source_revision path=$snapshot"
    else
      git -C "$REPO_ROOT" worktree add --detach "$snapshot" "$source_revision" >/dev/null
      echo "SRX_BUILD_SNAPSHOT=CREATED source=$source_revision path=$snapshot"
    fi
    cleanup_release_namespace() {
      for name in "${local_images[@]}"; do
        docker image rm "srx-his/$name:$release_tag" >/dev/null 2>&1 || true
      done
      candidate_path="$STATE_ROOT/candidates/$release_tag.env"
      plan_path="$STATE_ROOT/candidates/$release_tag.plan.json"
      release_path="$STATE_ROOT/releases/$release_tag"
      rm -f -- "$candidate_path" "$candidate_path.tmp" "$plan_path"
      if [ -d "$release_path" ]; then
        find "$release_path" -xdev -depth -delete
      fi
    }
    cleanup_build() {
      # Failed and diagnostic builds never retain image tags. A successful
      # release build proves completeness by atomically writing its candidate.
      if [ "$command" = build-check ] || [ ! -f "$STATE_ROOT/candidates/$release_tag.env" ]; then
        cleanup_release_namespace
      fi
      finalize_deployment_test_ledger
    }
    trap cleanup_build EXIT INT TERM

    require_snapshot_clean() {
      local changes
      changes="$(git -C "$snapshot" status --porcelain=v1 --untracked-files=all)"
      [ -z "$changes" ] || {
        echo "ERROR: build mutated persistent source snapshot: $snapshot" >&2
        git -C "$snapshot" status --short >&2
        return 86
      }
    }

    # Validate the reviewed graph from the immutable source owner, never from
    # the primary checkout that promotion is allowed to advance after unlock.
    # This is the authoritative missing-module boundary, not a runtime test.
    python3 "$snapshot/tools/application-component-graph.py" check
    [ "$source_sync_lock_owned" = false ] || flock -u 6

    release_plan=""
    runtime_artifacts_context=""
    if [ "$command" = build ]; then
      release_plan="$STATE_ROOT/candidates/$release_tag.plan.json"
      python3 "$snapshot/tools/release-state.py" plan \
        --repo "$snapshot" --state "$STATE_ROOT" --release "$release_tag" \
        --source "$source_revision" --output "$release_plan" "${@:2}"

      # Reuse is allowed only when the active manifest's content digest and
      # immutable image ID both match. The planner never seeds by tag alone.
      while IFS='|' read -r name _target image_id from_release; do
        [ -n "$name" ] || continue
        source_image="srx-his/$name:$from_release"
        actual_id="$(docker image inspect --format '{{.Id}}' "$source_image")"
        if [ "$actual_id" != "$image_id" ]; then
          echo "ERROR: active receipt drift for $name: expected $image_id, got $actual_id" >&2
          exit 1
        fi
        docker image tag "$source_image" "srx-his/$name:$release_tag"
      done < <(python3 "$snapshot/tools/release-state.py" list-units --plan "$release_plan" --action reuse)

      # The docker-container BuildKit driver cannot consume a daemon-only image
      # as a named context. Export it only when a planned runtime target reuses
      # the active Maven artifact bundle.
      if python3 "$snapshot/tools/release-state.py" list-units --plan "$release_plan" --action build \
          | grep -Eq '\|(openmrs-runtime|analytics-runtime)$'; then
        [ -n "$old_tag" ] || { echo "ERROR: active runtime artifact tag is absent" >&2; exit 1; }
        runtime_artifacts_context="$STATE_ROOT/runtime-contexts/$old_tag"
        bash "$REPO_ROOT/tools/export-runtime-build-context.sh" \
          "srx-his/runtime-artifacts:$old_tag" "$runtime_artifacts_context"
      fi
    fi
    build_args=("$@")
    for i in "${!build_args[@]}"; do
      case "${build_args[$i]}" in
        eip-openmrs-orthanc)
          [ "$ENABLE_ORTHANC" = true ] || {
            echo "ERROR: eip-openmrs-orthanc requires ENABLE_ORTHANC=true" >&2
            exit 2
          }
          build_args[$i]=eip-client
          ;;
        eip-odoo-openmrs|eip-openmrs-senaite)
          build_args[$i]=eip-client
          ;;
      esac
    done

    set +e
    SRX_LOCAL_ENV_FILE="${SRX_LOCAL_ENV_FILE:-$DEFAULT_LOCAL_ENV_FILE}" \
    SRX_STATE_ROOT="$STATE_ROOT" \
    SRX_BUILD_CACHE_ROOT="$SRX_BUILD_CACHE_ROOT" \
    SRX_DEPLOYMENT_SCOPE="$SRX_DEPLOYMENT_SCOPE" \
    COMPOSE_PROJECT_NAME="$COMPOSE_PROJECT_NAME" \
    SRX_RELEASE_TAG="$release_tag" \
    SRX_SOURCE_REVISION="$source_revision" \
    SRX_RUNTIME_ARTIFACTS_CONTEXT="$runtime_artifacts_context" \
    SRX_RELEASE_PLAN="$release_plan" \
    DISTRO_PATH="$STATE_ROOT/releases/$old_tag/distro" \
      bash "$snapshot/deploy/srx-compose.sh" "${build_args[@]}"
    build_rc=$?
    set -e

    post_build_gc() {
      # GC owns host release/build state and may remove completed detached
      # worktrees. Execute it from the stable primary checkout so it cannot
      # delete the source directory of its own running script.
      if ! bash "$REPO_ROOT/tools/srx-gc.sh" post-build --lock-held; then
        echo "WARNING: post-build garbage collection failed; build result is unchanged" >&2
      fi
    }
    if [ "$build_rc" -ne 0 ]; then
      deployment_test_gate_recorded candidate-formation ||
        record_deployment_test_gate candidate-formation build BLOCKED "$build_rc" build-jobs
      record_blocked_deployment_pipeline candidate-formation
      post_build_gc
      cleanup_build
      trap - EXIT INT TERM
      exit "$build_rc"
    fi

    if [ "$command" = build-check ]; then
      require_snapshot_clean
      post_build_gc
      cleanup_build
      trap - EXIT INT TERM
      echo "Scoped build check passed; no candidate was created or promoted" >&2
      exit 0
    fi

    candidate="$STATE_ROOT/candidates/$release_tag.env"
    if [ ! -f "$candidate" ]; then
      record_deployment_test_gate candidate-formation build FAIL 1 candidate-absent
      record_blocked_deployment_pipeline candidate-formation
      echo "ERROR: build produced no release candidate" >&2
      cleanup_release_namespace
      post_build_gc
      cleanup_build
      trap - EXIT INT TERM
      exit 1
    fi
    record_deployment_test_gate candidate-formation build PASS 0

    lifecycle() {
      python3 "$snapshot/tools/release-state.py" lifecycle \
        --state "$STATE_ROOT" "$@" "$release_tag"
    }
    finish_build_invocation() {
      post_build_gc
      cleanup_build
      trap - EXIT INT TERM
    }
    fail_release_step() {
      local gate="$1" status="$2"
      lifecycle --status failed --source-head "$source_revision" \
        --gate "$gate" --exit-code "$status" || true
      echo "SRX_RELEASE_FAILED release=$release_tag gate=$gate exit=$status" >&2
      echo "The exact release state is retained for diagnosis; no automatic application or data rollback was attempted." >&2
      finish_build_invocation
      exit "$status"
    }
    run_release_step() {
      local gate="$1"
      shift
      local status=0
      set +e
      "$@"
      status=$?
      set -e
      [ "$status" -eq 0 ] || fail_release_step "$gate" "$status"
    }

    run_release_step snapshot-cleanliness require_snapshot_clean

    if [ "$build_only" = true ]; then
      lifecycle --status build_only --source-head "$source_revision"
      finish_build_invocation
      echo "Complete inert candidate: $release_tag" >&2
      exit 0
    fi

    # Formation and deployment share the same detached source. The internal
    # command is also the only implementation used for adoption and rollback,
    # so the default build cannot drift from existing-release convergence.
    deployment_status=0
    set +e
    SRX_DEPLOY_SNAPSHOT=1 \
      bash "$snapshot/deploy/srx-compose.sh" deploy-release-internal "$release_tag"
    deployment_status=$?
    set -e
    if [ "$deployment_status" -ne 0 ]; then
      finish_build_invocation
      exit "$deployment_status"
    fi
    run_release_step snapshot-cleanliness require_snapshot_clean
    finish_build_invocation
    exit 0
  }
fi

# Existing-release deployment runs from the selected release's exact source,
# not the moving primary checkout. This preserves one convergence implementation
# for adoption and rollback without requiring an operator to check out old code.
if [ "$command" = deploy-release-schedule ]; then
  deploy_manifest="$STATE_ROOT/releases/$deploy_release_id/manifest.json"
  [ -f "$deploy_manifest" ] || {
    echo "ERROR: no completed manifest for $deploy_release_id: $deploy_manifest" >&2
    exit 78
  }
  deploy_source_revision="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["sourceRevision"])' "$deploy_manifest")"
  initialize_deployment_test_ledger "$deploy_release_id" "$deploy_source_revision"
  trap finalize_deployment_test_ledger EXIT
  deploy_secret_file="${SRX_LOCAL_ENV_FILE:-$DEFAULT_LOCAL_ENV_FILE}"
  [ -f "$deploy_secret_file" ] || {
    echo "ERROR: OpenBao materialization is absent: $deploy_secret_file" >&2
    exit 78
  }
  git -C "$REPO_ROOT" cat-file -e "$deploy_source_revision^{commit}" || {
    echo "ERROR: release source commit is absent locally: $deploy_source_revision" >&2
    exit 78
  }
  deploy_active_source_revision="$(python3 - "$STATE_ROOT" <<'PY'
import json
import pathlib
import sys

state = pathlib.Path(sys.argv[1])
live_path = state / "live-stack.json"
manifest_path = None
if live_path.exists():
    live = json.loads(live_path.read_text(encoding="utf-8"))
    manifest_path = pathlib.Path(live["manifestPath"])
if manifest_path is None or not manifest_path.exists():
    active_path = state / "active-release.env"
    if active_path.exists():
        values = dict(
            line.split("=", 1) for line in active_path.read_text(encoding="utf-8").splitlines()
            if line and not line.startswith("#") and "=" in line
        )
        manifest_path = state / "releases" / values.get("SRX_RELEASE_TAG", "") / "manifest.json"
if manifest_path is not None and manifest_path.exists():
    print(json.loads(manifest_path.read_text(encoding="utf-8"))["sourceRevision"])
PY
)"
  if [ -n "$deploy_active_source_revision" ]; then
    active_boundary_status=0
    source_has_clinical_request_boundary "$deploy_active_source_revision" \
      || active_boundary_status=$?
    if [ "$active_boundary_status" -eq 0 ]; then
      target_boundary_status=0
      source_has_clinical_request_boundary "$deploy_source_revision" \
        || target_boundary_status=$?
      if [ "$target_boundary_status" -eq 1 ]; then
        echo "SRX_CLINICAL_REQUEST_BOUNDARY_COMPATIBILITY=FAIL active=$deploy_active_source_revision target=$deploy_source_revision" >&2
        exit 78
      fi
      [ "$target_boundary_status" -eq 0 ] || exit "$target_boundary_status"
    elif [ "$active_boundary_status" -ne 1 ]; then
      exit "$active_boundary_status"
    fi

    active_doctor_fee_status=0
    source_has_doctor_fee_boundary "$deploy_active_source_revision" \
      || active_doctor_fee_status=$?
    if [ "$active_doctor_fee_status" -eq 0 ]; then
      target_doctor_fee_status=0
      source_has_doctor_fee_boundary "$deploy_source_revision" \
        || target_doctor_fee_status=$?
      if [ "$target_doctor_fee_status" -eq 1 ]; then
        doctor_fee_completion_count="$(active_doctor_fee_completion_count)" || {
          echo "ERROR: cannot read active doctor-fee completion watermark" >&2
          exit 78
        }
        case "$doctor_fee_completion_count" in
          ''|*[!0-9]*)
            echo "ERROR: invalid active doctor-fee completion watermark: $doctor_fee_completion_count" >&2
            exit 78
            ;;
        esac
        if [ "$doctor_fee_completion_count" -gt 0 ]; then
          echo "SRX_DOCTOR_FEE_BOUNDARY_COMPATIBILITY=FAIL active=$deploy_active_source_revision target=$deploy_source_revision admitted=$doctor_fee_completion_count" >&2
          exit 78
        fi
        echo "SRX_DOCTOR_FEE_BOUNDARY_COMPATIBILITY=PASS target=$deploy_source_revision admitted=0"
      fi
      [ "$target_doctor_fee_status" -eq 0 ] \
        || [ "$target_doctor_fee_status" -eq 1 ] \
        || exit "$target_doctor_fee_status"
    elif [ "$active_doctor_fee_status" -ne 1 ]; then
      exit "$active_doctor_fee_status"
    fi
  fi

  mkdir -p "$STATE_ROOT/history" "$BUILD_WORKTREES"
  exec 9>"$STATE_ROOT/build.lock"
  if ! flock -n 9; then
    echo "ERROR: another SRX HIS build or deployment owns $STATE_ROOT/build.lock" >&2
    exit 75
  fi
  SOURCE_SYNC_LOCK="${SRX_SOURCE_SYNC_LOCK:-$STATE_ROOT/source-sync.lock}"
  mkdir -p "$(dirname "$SOURCE_SYNC_LOCK")"
  exec 6>"$SOURCE_SYNC_LOCK"
  flock 6
  if [ -n "$(git -C "$REPO_ROOT" status --porcelain=v1 --untracked-files=all)" ]; then
    echo "ERROR: the VPS primary worktree must be clean before release deployment" >&2
    git -C "$REPO_ROOT" status --short >&2
    exit 86
  fi
  deploy_snapshot="$BUILD_WORKTREES/.deploy-snapshot"
  if [ -e "$deploy_snapshot" ]; then
    git -C "$deploy_snapshot" rev-parse --is-inside-work-tree >/dev/null 2>&1 || {
      echo "ERROR: persistent deploy snapshot is not a registered Git worktree: $deploy_snapshot" >&2
      exit 86
    }
    if [ -n "$(git -C "$deploy_snapshot" status --porcelain=v1 --untracked-files=all)" ]; then
      echo "ERROR: persistent deploy snapshot is dirty: $deploy_snapshot" >&2
      git -C "$deploy_snapshot" status --short >&2
      exit 86
    fi
    git -C "$deploy_snapshot" switch --detach "$deploy_source_revision" >/dev/null
    echo "SRX_DEPLOY_SNAPSHOT=REUSED source=$deploy_source_revision path=$deploy_snapshot"
  else
    git -C "$REPO_ROOT" worktree add --detach "$deploy_snapshot" "$deploy_source_revision" >/dev/null
    echo "SRX_DEPLOY_SNAPSHOT=CREATED source=$deploy_source_revision path=$deploy_snapshot"
  fi
  flock -u 6

  set +e
  SRX_DEPLOY_SNAPSHOT=1 \
  SRX_PRIMARY_ROOT="$REPO_ROOT" \
  SRX_LOCAL_ENV_FILE="${SRX_LOCAL_ENV_FILE:-$DEFAULT_LOCAL_ENV_FILE}" \
  SRX_STATE_ROOT="$STATE_ROOT" \
  SRX_BUILD_CACHE_ROOT="$SRX_BUILD_CACHE_ROOT" \
  SRX_DEPLOYMENT_SCOPE="$SRX_DEPLOYMENT_SCOPE" \
  COMPOSE_PROJECT_NAME="$COMPOSE_PROJECT_NAME" \
    bash "$deploy_snapshot/deploy/srx-compose.sh" deploy-release-internal "$deploy_release_id"
  deploy_status=$?
  set -e
  if [ -n "$(git -C "$deploy_snapshot" status --porcelain=v1 --untracked-files=all)" ]; then
    echo "ERROR: release deployment mutated its exact-source snapshot: $deploy_snapshot" >&2
    git -C "$deploy_snapshot" status --short >&2
    exit 86
  fi
  finalize_deployment_test_ledger
  trap - EXIT
  exit "$deploy_status"
fi

# Runtime commands resolve one complete promoted image namespace. A build
# snapshot receives these values explicitly and never reads the active pointer.
if [ "$build_command" = false ] && [ -f "$ACTIVE_RELEASE" ] \
    && { [ "$command" != deploy-release-internal ] || [ "$deployment_activation_status" -eq 0 ]; }; then
  # Generated internally as KEY=value lines; DISTRO_PATH selects the writable
  # release-scoped runtime copy, never the immutable release template.
  # shellcheck disable=SC1090
  set -a
  source "$ACTIVE_RELEASE"
  set +a
fi
# Exported so compose files can use ${REPO_ROOT}/... for bind-mount sources
# instead of relative paths: compose's cross-file merge resolves a relative
# path against the last-merged file's directory, not the file that declares
# it, so a relative path is only safe within a single file's own keys.
export REPO_ROOT
FILE_LIST="$REPO_ROOT/deploy/compose/docker-compose-files.txt"
# D20 makes SSO part of the golden topology. Operators can still render the
# non-SSO recovery shape explicitly with ENABLE_SSO=false, but the supported
# default is the complete SSO deployment.
: "${ENABLE_SSO:=true}"
if [ "$ENABLE_ORTHANC" = true ]; then
  export SRX_SPA_CONFIG_URLS=/configs/referenceapplication/config.json,/configs/referenceapplication-demo/config.json,/configs/ozone-frontend-config-orthanc.json,/configs/ozone-frontend-config-sso-orthanc.json
else
  export SRX_SPA_CONFIG_URLS=/configs/referenceapplication/config.json,/configs/referenceapplication-demo/config.json,/configs/ozone-frontend-config.json,/configs/ozone-frontend-config-sso.json
fi

# The ~28 per-service paths (OPENMRS_MODULES_PATH, ODOO_EXTRA_ADDONS, ...) are
# all derived from DISTRO_PATH by Ozone's own exportPaths(). Source it rather
# than restate it - one definition, and it stays correct when upstream changes.
#
# DISTRO_PATH is the *built* distro tree (the output of building ozone/ozone/distro),
# not a source directory. Until that build exists, `config` resolves but `up` has
# nothing to mount.
export DISTRO_PATH="${DISTRO_PATH:-$REPO_ROOT/deploy/distro}"
# The openmrs backend build's local Maven repo (tools/build-m2-distro-repo.sh) -
# a dedicated, isolated repo, not the default ~/.m2, so its content is safe to
# COPY into an image layer. See docker-compose-build.yml's additional_contexts.
# A content-addressed manifest-only context keeps the frontend dependency layer
# cached across ordinary source/rebranding edits and includes new workspaces
# automatically. It lives outside the worktree, so cache state cannot dirty Git.
#
# Only the commands that actually resolve docker-compose-build.yml's
# additional_contexts need these. `config` is included because the rendered
# output is a project gate and must not contain empty context paths; ordinary
# runtime commands (up, ps, logs, ...) do not read them and should not pay to
# re-stat every workspace manifest.
#
# They are still always exported, even when empty: Compose interpolates them
# while parsing the build file for every command, and an *unset* variable makes
# it warn on each one. Verified on the VPS - ps, logs and config all exit 0 with
# them unset, so this is warning hygiene, not a parse requirement.
: "${SRX_FRONTEND_DEPS_CONTEXT:=}"
: "${SRX_FRONTEND_BUILD_CONTEXT:=}"
export SRX_FRONTEND_DEPS_CONTEXT SRX_FRONTEND_BUILD_CONTEXT
case "$command" in
  build|build-check|config)
    export SRX_FRONTEND_DEPS_CONTEXT
    SRX_FRONTEND_DEPS_CONTEXT="$($REPO_ROOT/tools/refresh-frontend-deps-context.sh "$REPO_ROOT")"
    export SRX_FRONTEND_BUILD_CONTEXT
    SRX_FRONTEND_BUILD_CONTEXT="$(bash "$REPO_ROOT/tools/refresh-frontend-build-context.sh" "$REPO_ROOT")"
    ;;
esac
TERM="${TERM:-dumb}" source "$REPO_ROOT/ozone/ozone-docker-compose/scripts/utils.sh"
exportPaths >/dev/null

# OpenBao is the sole deployment-secret authority. Ozone's .env is retained as
# imported public/bootstrap configuration; deploy/site.env (optional, gitignored)
# holds host-specific non-secret settings (hostnames, timezone, DEMO=false);
# the transient OpenBao materialization is the only credential override and
# later --env-file precedence is deliberate.
env_args=(
  --env-file "$REPO_ROOT/ozone/ozone-docker-compose/.env"
  --env-file "$REPO_ROOT/deploy/golden.env"
)
if [ -f "$site_env_file" ]; then
  env_args+=(--env-file "$site_env_file")
fi
# The SEKMET sign-in page pre-fills the protected profile SEKMET IAM names when
# DEMO=true for fast post-deployment evaluation; setting DEMO=false in
# deploy/site.env cleanly disables autofill for production deployments.
resolve_signin_autofill() {
  local secrets="$1" profile variable effective_demo="${DEMO:-}" cfg_file found
  if [ -z "$effective_demo" ]; then
    for cfg_file in "$REPO_ROOT/deploy/golden.env" "${SRX_HOST_CONFIG_ROOT:-$REPO_ROOT}/deploy/site.env"; do
      [ -f "$cfg_file" ] || continue
      found="$(sed -n 's/^DEMO=//p' "$cfg_file" | tail -n1)"
      [ -z "$found" ] || effective_demo="$found"
    done
  fi
  effective_demo="$(printf '%s' "${effective_demo:-true}" | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]')"
  if [ "$effective_demo" = "false" ]; then
    SEKMET_DEMO_LOGIN_USERNAME=""
    SEKMET_DEMO_LOGIN_PASSWORD=""
    export SEKMET_DEMO_LOGIN_USERNAME SEKMET_DEMO_LOGIN_PASSWORD
    return 0
  fi
  # shellcheck source=../tools/sekmet-access-profiles.sh
  source "$REPO_ROOT/tools/sekmet-access-profiles.sh"
  profile="$(sekmet_signin_autofill_profile)"
  SEKMET_DEMO_LOGIN_USERNAME="$(sekmet_profile_username "$profile")"
  variable="$(sekmet_profile_password_variable "$profile")"
  SEKMET_DEMO_LOGIN_PASSWORD=""
  if [ -f "$secrets" ]; then
    SEKMET_DEMO_LOGIN_PASSWORD="$(sed -n "s/^${variable}=//p" "$secrets" | tail -n1)"
  fi
  export SEKMET_DEMO_LOGIN_USERNAME SEKMET_DEMO_LOGIN_PASSWORD
}

local_env_file="${SRX_LOCAL_ENV_FILE:-$DEFAULT_LOCAL_ENV_FILE}"
resolve_signin_autofill "$local_env_file"
if [ -f "$local_env_file" ]; then
  env_args+=(--env-file "$local_env_file")
else
  echo "ERROR: OpenBao materialization is absent: $local_env_file" >&2
  echo "       repair failed srx-his-openbao.service boot convergence" >&2
  echo "       sample credentials are never a live fallback" >&2
  exit 78
fi

file_args=()
orthanc_cleanup_file_args=()
while read -r f; do
  [ -n "$f" ] || continue
  case "$f" in \#*) continue ;; esac
  if [ "$ENABLE_SSO" != "true" ]; then
    case "$f" in
      *-sso.yml|*/docker-compose-keycloak.yml) continue ;;
    esac
  fi
  [ -f "$REPO_ROOT/$f" ] || { echo "missing compose file: $f" >&2; exit 1; }
  orthanc_cleanup_file_args+=(-f "$REPO_ROOT/$f")
  if [ "$ENABLE_ORTHANC" != true ]; then
    case "$f" in
      */docker-compose-orthanc.yml|\
      */docker-compose-eip-openmrs-orthanc.yml|*/docker-compose-eip-openmrs-orthanc-sso.yml|\
      deploy/compose/docker-compose-orthanc-proxy.yml) continue ;;
    esac
  fi
  file_args+=(-f "$REPO_ROOT/$f")
done < "$FILE_LIST"

profile_args=()
if [ "$ENABLE_ORTHANC" = true ]; then
  profile_args+=(--profile orthanc)
fi
echo "SCOPE=$SRX_DEPLOYMENT_SCOPE PROJECT=$COMPOSE_PROJECT_NAME ENABLE_SSO=$ENABLE_SSO ENABLE_ORTHANC=$ENABLE_ORTHANC -> ${#file_args[@]} arguments, $(( ${#file_args[@]} / 2 )) compose file(s)" >&2
compose=(docker compose --project-name "$COMPOSE_PROJECT_NAME" "${profile_args[@]}" "${env_args[@]}" "${file_args[@]}")
orthanc_cleanup_compose=(docker compose --project-name "$COMPOSE_PROJECT_NAME" "${profile_args[@]}" --profile orthanc "${env_args[@]}" "${orthanc_cleanup_file_args[@]}")

# Compose shape is decidable from the rendered configuration alone, so a wiring
# mistake must fail in seconds rather than after the reactor, the image build
# and activation have already run. It sits here because this is the first point
# at which the compose invocation exists: placing it earlier, beside the disk
# and worktree preflight, left it calling an array that had not been built yet.
# The reactor and image build are still far downstream, so it remains early.
# These assertions were removed from tools/verify-d20-runtime.sh in the same
# change, leaving one owner rather than a copy.
if [ "$build_command" = true ]; then
  "${compose[@]}" config --format json \
    | python3 "$REPO_ROOT/tools/check-compose-shape.py" --compose-json - \
        --pacs-host "${ORTHANC_HOSTNAME:-$(effective_config_value ORTHANC_HOSTNAME)}" \
        --storage-quota "${ORTHANC_MAXIMUM_STORAGE_SIZE_MB:-$(effective_config_value ORTHANC_MAXIMUM_STORAGE_SIZE_MB)}" || {
    echo "SRX_RELEASE_FAILED gate=compose-shape exit=1" >&2
    exit 1
  }
fi

analytics_services=(analytics-migration kafka-setup analytics-connect-setup superset-init)
declare -A analytics_digest=()
declare -A analytics_before_id=()
declare -A analytics_needs_record=()

analytics_variable_prefix() {
  case "$1" in
    analytics-migration) printf SRX_ANALYTICS_MIGRATION ;;
    kafka-setup) printf SRX_KAFKA_SETUP ;;
    analytics-connect-setup) printf SRX_ANALYTICS_CONNECT_SETUP ;;
    superset-init) printf SRX_SUPERSET_INIT ;;
    *) return 2 ;;
  esac
}

prepare_analytics_reconciliation() {
  case "${SRX_RECONCILE_FORCE:-0}" in 0|1) ;; *) echo "ERROR: SRX_RECONCILE_FORCE must be 0 or 1" >&2; return 2;; esac
  local service digest prefix container state receipt_state skip run_token
  for service in "${analytics_services[@]}"; do
    digest="$(python3 "$REPO_ROOT/tools/analytics-reconciliation.py" digest \
      --repo "$REPO_ROOT" --state "$STATE_ROOT" --distro "$DISTRO_PATH" \
      --environment "$local_env_file" --service "$service")"
    analytics_digest[$service]="$digest"
    container="$("${compose[@]}" ps -a -q "$service" | tail -n1)"
    analytics_before_id[$service]="$container"
    state=""
    if [ -n "$container" ]; then
      state="$(docker inspect -f '{{.State.Status}}:{{.State.ExitCode}}' "$container")"
    fi
    receipt_state="$(python3 "$REPO_ROOT/tools/analytics-reconciliation.py" status \
      --state "$STATE_ROOT" --service "$service" --digest "$digest")"
    skip=0
    run_token="run-$(date -u +%Y%m%dT%H%M%S%NZ)-$$-$service"
    analytics_needs_record[$service]=1
    if [ "${SRX_RECONCILE_FORCE:-0}" != 1 ] && [ "$receipt_state" = hit ] && [ "$state" = exited:0 ]; then
      skip=1
      run_token=receipt-hit
      analytics_needs_record[$service]=0
    else
      # A changed or forced run cannot leave old success evidence behind. If
      # the native body fails, the next invocation must run it again.
      python3 "$REPO_ROOT/tools/analytics-reconciliation.py" invalidate \
        --state "$STATE_ROOT" --service "$service"
    fi
    prefix="$(analytics_variable_prefix "$service")"
    printf -v "${prefix}_DIGEST" '%s' "$digest"
    printf -v "${prefix}_SKIP" '%s' "$skip"
    printf -v "${prefix}_RUN_TOKEN" '%s' "$run_token"
    export "${prefix}_DIGEST" "${prefix}_SKIP" "${prefix}_RUN_TOKEN"
  done
}

finalize_analytics_reconciliation() {
  local compose_status="${1:-0}" service before current state exit_code deadline
  for service in "${analytics_services[@]}"; do
    [ "${analytics_needs_record[$service]:-0}" = 1 ] || continue
    before="${analytics_before_id[$service]:-}"
    current="$("${compose[@]}" ps -a -q "$service" | tail -n1)"
    # A scoped `up` may not include this one-shot. Only a newly created
    # container can prove that the invalidated native owner ran.
    [ -n "$current" ] && [ "$current" != "$before" ] || continue
    deadline=$((SECONDS + 300))
    while :; do
      read -r state exit_code < <(docker inspect -f '{{.State.Status}} {{.State.ExitCode}}' "$current")
      case "$state" in
        exited)
          [ "$exit_code" = 0 ] || {
            echo "ANALYTICS_RECONCILE=FAIL service=$service exit=$exit_code" >&2
            "${compose[@]}" logs --tail 80 "$service" >&2 || true
            return 1
          }
          break
          ;;
        created)
          if [ "$compose_status" -ne 0 ]; then
            echo "ANALYTICS_RECONCILE_DEFER service=$service reason=compose-failed-before-start"
            continue 2
          fi
          ;;
        running|restarting) ;;
        *) echo "ANALYTICS_RECONCILE=FAIL service=$service state=$state" >&2; return 1 ;;
      esac
      [ "$SECONDS" -lt "$deadline" ] || {
        echo "ANALYTICS_RECONCILE=FAIL service=$service reason=timeout" >&2
        return 1
      }
      sleep 2
    done
    python3 "$REPO_ROOT/tools/analytics-reconciliation.py" record \
      --state "$STATE_ROOT" --service "$service" --digest "${analytics_digest[$service]}"
    echo "ANALYTICS_RECONCILE_RECEIPT=PASS service=$service"
  done
}

if [ "$build_command" = true ]; then
  export SRX_RELEASE_TAG SRX_SOURCE_REVISION SRX_MAVEN_INPUT_REVISION SRX_MAVEN_SOURCE_CONTEXT SRX_RUNTIME_ARTIFACTS_CONTEXT
  SRX_MAVEN_INPUT_REVISION="$(bash "$REPO_ROOT/tools/maven-input-revision.sh" "$REPO_ROOT")"
  SRX_MAVEN_SOURCE_CONTEXT="$SRX_BUILD_CACHE_ROOT/maven-contexts/$SRX_MAVEN_INPUT_REVISION"
  bash "$REPO_ROOT/tools/export-maven-build-context.sh" \
    "$REPO_ROOT" "$SRX_MAVEN_SOURCE_CONTEXT" "$SRX_MAVEN_INPUT_REVISION"
  export BUILDX_BUILDER
  BUILDX_BUILDER="$(bash "$REPO_ROOT/tools/ensure-buildkit-builder.sh" "$REPO_ROOT")"

  # Production artifacts stay in BuildKit. The existing Maven test catalogue
  # command is the one exception: upstream OpenMRS EIP and Ozone Flink tests
  # require a Docker daemon, so run them from this exact detached snapshot in
  # one disposable toolchain container while retaining the lifecycle lock.
  if [ "$command" = build-check ] && [ "$#" -eq 2 ] \
      && [ "$2" = runtime-artifacts ] \
      && [ "${SRX_MAVEN_TEST_MODE:-package}" = run ]; then
    [ "$ENABLE_ORTHANC" = true ] || {
      echo "ERROR: Maven qualification requires ENABLE_ORTHANC=true" >&2
      exit 2
    }
    case "${SRX_MAVEN_TEST_MODULES:-}" in
      *[!A-Za-z0-9_.:,-]*)
        echo "ERROR: SRX_MAVEN_TEST_MODULES must be a comma-separated Maven project list" >&2
        exit 2
        ;;
    esac
    maven_toolchain_image="srx-his/maven-test-toolchain:$SRX_RELEASE_TAG"
    maven_toolchain_name="srx-maven-qualification-${SRX_SOURCE_REVISION:0:12}-$$"
    maven_test_repository="$SRX_BUILD_CACHE_ROOT/maven-test-repository"
    mkdir -p "$maven_test_repository"

    docker buildx build \
      --builder "$BUILDX_BUILDER" \
      --progress=plain \
      --load \
      --target maven-test-toolchain \
      --tag "$maven_toolchain_image" \
      --file "$SRX_MAVEN_SOURCE_CONTEXT/deploy/build/maven-artifacts.Dockerfile" \
      "$SRX_MAVEN_SOURCE_CONTEXT"

    # JDK_JAVA_OPTIONS below is exactly the module opens the production OpenMRS Tomcat catalina.sh sets.
    maven_qualification_status=0
    set +e
    docker run --rm \
      --name "$maven_toolchain_name" \
      --network host \
      --volume /var/run/docker.sock:/var/run/docker.sock \
      --volume "$REPO_ROOT:$REPO_ROOT" \
      --volume "$maven_test_repository:/root/.m2" \
      --workdir "$REPO_ROOT" \
      --env "SRX_SOURCE_ROOT=$REPO_ROOT" \
      --env "SRX_SOURCE_REVISION=$SRX_SOURCE_REVISION" \
      --env "SRX_MAVEN_TEST_MODULES=${SRX_MAVEN_TEST_MODULES:-}" \
      --env "JDK_JAVA_OPTIONS=--add-opens java.base/java.lang=ALL-UNNAMED --add-opens java.base/java.lang.invoke=ALL-UNNAMED --add-opens java.base/java.lang.reflect=ALL-UNNAMED --add-opens java.base/java.io=ALL-UNNAMED --add-opens java.base/java.util=ALL-UNNAMED --add-opens java.base/java.util.concurrent=ALL-UNNAMED --add-opens java.rmi/sun.rmi.transport=ALL-UNNAMED" \
      "$maven_toolchain_image" bash -eu -o pipefail -c '
        baseline_containers=/tmp/srx-maven-baseline-containers
        current_containers=/tmp/srx-maven-current-containers
        new_containers=/tmp/srx-maven-new-containers
        docker ps -aq --no-trunc | sort -u > "$baseline_containers"
        web_network_preexisting=false
        if docker network inspect web >/dev/null 2>&1; then
          web_network_preexisting=true
        fi
        cleanup_qualification() {
          status=$?
          trap - EXIT INT TERM
          cleanup_status=0
          deadline=$((SECONDS + 30))
          while :; do
            docker ps -aq --no-trunc | sort -u > "$current_containers"
            comm -13 "$baseline_containers" "$current_containers" > "$new_containers"
            [ ! -s "$new_containers" ] && break
            [ "$SECONDS" -lt "$deadline" ] || break
            sleep 2
          done
          if [ -s "$new_containers" ]; then
            echo "MAVEN_QUALIFICATION_CLEANUP=FAIL retained-containers" >&2
            while IFS= read -r retained_container; do
              docker ps -a --no-trunc --filter "id=$retained_container" >&2 || true
            done < "$new_containers"
            cleanup_status=70
          fi
          if [ "$web_network_preexisting" = false ] \
              && docker network inspect web >/dev/null 2>&1; then
            web_endpoints="$(docker network inspect --format "{{len .Containers}}" web)"
            if [ "$web_endpoints" = 0 ]; then
              docker network rm web >/dev/null || cleanup_status=70
            else
              echo "MAVEN_QUALIFICATION_CLEANUP=FAIL network=web endpoints=$web_endpoints" >&2
              cleanup_status=70
            fi
          fi
          if [ "$cleanup_status" -eq 0 ]; then
            echo "MAVEN_QUALIFICATION_SIBLING_CLEANUP=PASS"
          elif [ "$status" -eq 0 ]; then
            status=$cleanup_status
          fi
          exit "$status"
        }
        trap cleanup_qualification EXIT
        trap "exit 130" INT
        trap "exit 143" TERM

        mvn --version
        java -version
        docker version --format "docker-client={{.Client.Version}} docker-server={{.Server.Version}}"
        find "$MAVEN_HOME/lib" -maxdepth 1 -type f -name "maven-resolver-*.jar" \
          -printf "resolver-jar=%f\n" | sort
        python3 tools/maven-cache-lineage.py migrate "$SRX_SOURCE_ROOT" \
          --test-mode run --profiles distro,frontend,orthanc
        # The phases below select their own projects; keep the unused selection
        # list out of the bind-mounted snapshot, whose cleanliness is checked last.
        bash tools/prepare-maven-incremental-outputs.sh \
          "$SRX_SOURCE_ROOT" prepare run distro,frontend,orthanc \
          /tmp/srx-maven-selected-projects

        maven_args=(
          -B -T 4 --fail-at-end -P distro,frontend,orthanc
          -Darchetype.test.skip=true
          -Daether.named.diagnostic.enabled=true
          --no-transfer-progress
          -Dproject.build.sourceEncoding=UTF-8
          -Djacoco.skip=true
          -Dmaven.javadoc.skip=true
          -Dmaven.source.skip=true
          -Dspotless.check.skip=true
          -Dspotless.apply.skip=true
          -Dformatter.skip=true
          -Dimpsort.skip=true
          -Dlicense.skip=true
          -Dsurefire.timeout=1800
          "-Dsrx.source.revision=$SRX_SOURCE_REVISION"
        )
        run_maven_phase() {
          label="$1"
          shift
          phase_status=0
          set +e
          mvn "${maven_args[@]}" "$@" install
          phase_status=$?
          set -e
          if [ "$phase_status" -eq 0 ]; then
            echo "MAVEN_QUALIFICATION_PHASE=PASS owner=$label"
          else
            echo "MAVEN_QUALIFICATION_PHASE=FAIL owner=$label status=$phase_status" >&2
          fi
          return "$phase_status"
        }

        report_failed_classes() {
          # Failsafe integration tests (*IT) report beside surefire; both decide the verdict.
          find "$SRX_SOURCE_ROOT" \( -path "*/target/surefire-reports/TEST-*.xml" \
            -o -path "*/target/failsafe-reports/TEST-*.xml" \) \
            -newer "$1" -print0 \
            | xargs -0 -r grep -l -E "<testsuite [^>]*(failures|errors)=\"[1-9]" | sort || true
        }

        # Module-scoped diagnostic (SRX_MAVEN_TEST_MODULES): the same snapshot, toolchain
        # and JVM opens, but only the selected projects run their tests; what they need
        # is built without tests. It never finalizes cache lineage and is never the
        # full qualification verdict.
        if [ -n "${SRX_MAVEN_TEST_MODULES:-}" ]; then
          echo "MAVEN_QUALIFICATION_SCOPE=modules projects=$SRX_MAVEN_TEST_MODULES"
          # Keep going: a project that fails to build only blocks its own dependents.
          scoped_status=0
          run_maven_phase scoped-dependencies -pl "$SRX_MAVEN_TEST_MODULES" -am -DskipTests || scoped_status=$?
          touch /tmp/srx-scoped-tests.start
          run_maven_phase scoped-tests -pl "$SRX_MAVEN_TEST_MODULES" \
            -Dmaven.test.failure.ignore=true || scoped_status=$?
          failed_reports="$(report_failed_classes /tmp/srx-scoped-tests.start)"
          if [ -n "$failed_reports" ]; then
            printf "%s\n" "$failed_reports" \
              | sed -E "s#.*/TEST-(.*)\.xml#MAVEN_QUALIFICATION_TEST_FAIL class=\1#" >&2
            echo "MAVEN_QUALIFICATION_PHASE=FAIL owner=scoped-tests classes=$(printf "%s\n" "$failed_reports" | wc -l)" >&2
          else
            echo "MAVEN_QUALIFICATION_PHASE=PASS owner=scoped-tests"
          fi
          [ "$scoped_status" -eq 0 ] || exit "$scoped_status"
          [ -z "$failed_reports" ] || exit 1
          exit 0
        fi

        eip_status=0
        flink_status=0
        run_maven_phase openmrs-eip -pl :openmrs-eip -am || eip_status=$?
        run_maven_phase flink-jobs -pl :flink-jobs -am || flink_status=$?
        if [ "$eip_status" -ne 0 ] || [ "$flink_status" -ne 0 ]; then
          echo "MAVEN_QUALIFICATION_PHASE=BLOCKED owner=root-reactor eip=$eip_status flink=$flink_status" >&2
          exit 1
        fi

        # Every module is built and tested even when tests of a dependency fail; the
        # surefire reports written by this run then decide the test verdict.
        root_status=0
        # The OpenMRS EIP and Flink projects were built, tested and installed by their own phases;
        # testing them again inside the parallel root reactor only re-ran their Docker-heavy suites
        # under contention. The root reactor resolves them from the installed artifacts.
        root_exclusions="$(python3 -c "
import re, sys
def artifacts(directory, parent_group=None):
    pom = open(directory + \"/pom.xml\").read()
    parent = re.search(r\"<parent>.*?</parent>\", pom, flags=re.S)
    own = pom.replace(parent.group(0), \"\", 1) if parent else pom
    group = re.search(r\"<groupId>([^<]+)</groupId>\", own)
    if group and own.index(group.group(0)) < own.index(\"<artifactId>\"):
        group = group.group(1)
    else:
        group = re.search(r\"<groupId>([^<]+)</groupId>\", parent.group(0)).group(1) if parent else parent_group
    found = [group + \":\" + re.search(r\"<artifactId>([^<]+)</artifactId>\", own).group(1)]
    for module in re.findall(r\"<module>([^<]+)</module>\", own):
        found += artifacts(directory + \"/\" + module, group)
    return found
print(\",\".join(\"!\" + a for d in sys.argv[1:] for a in artifacts(d)))
" integration/openmrs-eip analytics/ozone-flink-jobs)"
        echo "MAVEN_QUALIFICATION_ROOT_EXCLUDES=$root_exclusions"
        touch /tmp/srx-root-reactor.start
        run_maven_phase root-reactor -pl "$root_exclusions" -Dmaven.test.failure.ignore=true || root_status=$?
        failed_reports="$(report_failed_classes /tmp/srx-root-reactor.start)"
        if [ -n "$failed_reports" ]; then
          printf "%s\n" "$failed_reports" \
            | sed -E "s#.*/TEST-(.*)\.xml#MAVEN_QUALIFICATION_TEST_FAIL class=\1#" >&2
          echo "MAVEN_QUALIFICATION_PHASE=FAIL owner=root-reactor-tests classes=$(printf "%s\n" "$failed_reports" | wc -l)" >&2
        else
          echo "MAVEN_QUALIFICATION_PHASE=PASS owner=root-reactor-tests"
        fi
        [ "$root_status" -eq 0 ] || exit "$root_status"
        bash tools/verify-openmrs-omod-outputs.sh "$SRX_SOURCE_ROOT"
        bash tools/verify-openmrs-distro-provenance.sh "$SRX_SOURCE_ROOT"
        # Failed tests must run again next time, so their lineage is not finalized.
        [ -z "$failed_reports" ] || exit 1
        bash tools/prepare-maven-incremental-outputs.sh "$SRX_SOURCE_ROOT" finalize
      '
    maven_qualification_status=$?
    set -e

    maven_outer_cleanup_status=0
    retained_toolchain="$(docker ps -aq --filter "name=^/${maven_toolchain_name}$")"
    if [ -n "$retained_toolchain" ]; then
      docker rm -f "$retained_toolchain" >/dev/null || maven_outer_cleanup_status=70
      echo "MAVEN_QUALIFICATION_CLEANUP=FAIL retained-toolchain=$retained_toolchain" >&2
      maven_outer_cleanup_status=70
    fi
    if ! docker image rm "$maven_toolchain_image" >/dev/null; then
      echo "MAVEN_QUALIFICATION_CLEANUP=FAIL retained-image=$maven_toolchain_image" >&2
      maven_outer_cleanup_status=70
    fi
    if [ "$maven_outer_cleanup_status" -eq 0 ]; then
      echo "MAVEN_QUALIFICATION_CLEANUP=PASS"
    elif [ "$maven_qualification_status" -eq 0 ]; then
      maven_qualification_status=$maven_outer_cleanup_status
    fi
    snapshot_changes="$(git -C "$REPO_ROOT" status --porcelain=v1 --untracked-files=all)"
    if [ -n "$snapshot_changes" ]; then
      echo "MAVEN_QUALIFICATION_SOURCE=FAIL mutated-snapshot=$REPO_ROOT" >&2
      git -C "$REPO_ROOT" status --short >&2
      [ "$maven_qualification_status" -ne 0 ] || maven_qualification_status=86
    else
      echo "MAVEN_QUALIFICATION_SOURCE=PASS source=$SRX_SOURCE_REVISION"
    fi
    exit "$maven_qualification_status"
  fi

  bake_targets=()
  bake_cache_targets=()
  compose_targets=()
  compose_cache_targets=()
  if [ "$command" = build ] && [ -n "${SRX_RELEASE_PLAN:-}" ]; then
    # The exact release plan is also the sole cache reachability graph. Build
    # selected units normally and solve reused units with cache-only outputs in
    # the same detached build job set. Cleanup never re-resolves Git later.
    for planned_action in build reuse; do
      while IFS='|' read -r _name target _image_id _from_release; do
        [ -n "$target" ] || continue
        case "$target" in
          runtime-artifacts|openmrs|openmrs-runtime|eip-client|fhir-odoo|demo-data|senaite-base|senaite|analytics|analytics-runtime|analytics-connect|analytics-connect-setup|superset|orthanc|orthanc-auth-service)
            if [ "$planned_action" = build ]; then
              bake_targets+=("$target")
            else
              bake_cache_targets+=("$target")
            fi
            ;;
          keycloak|sekmet-authority|frontend|odoo|env-substitution|backup)
            if [ "$planned_action" = build ]; then
              compose_targets+=("$target")
            else
              compose_cache_targets+=("$target")
            fi
            ;;
          *)
            echo "ERROR: release plan contains unknown executor target: $target" >&2
            exit 2
            ;;
        esac
      done < <(python3 "$REPO_ROOT/tools/release-state.py" list-units --plan "$SRX_RELEASE_PLAN" --action "$planned_action")
    done
  elif [ "$command" = build-check ] && [ "$#" -eq 1 ]; then
    echo "ERROR: build-check requires at least one scoped service" >&2
    exit 2
  elif [ "$command" = build ] && [ "$#" -eq 1 ]; then
    bake_targets=(source-dag)
    [ "$ENABLE_ORTHANC" != true ] || bake_targets=(source-dag-with-orthanc)
    compose_targets=(
      keycloak sekmet-authority frontend odoo env-substitution backup
    )
  else
    for target in "${@:2}"; do
      case "$target" in
        -* )
          echo "ERROR: build options are not accepted by the project scheduler; select services only" >&2
          exit 2
          ;;
        openmrs)
          # A release-forming scoped build already seeded runtime-artifacts
          # from the complete active namespace. Rebuild only the runtime image;
          # build-check and full builds still exercise the source reactor DAG.
          bake_target=openmrs
          [ "$command" = build ] && bake_target=openmrs-runtime
          [[ " ${bake_targets[*]} " == *" $bake_target "* ]] || bake_targets+=("$bake_target")
          ;;
        analytics)
          # The streaming JAR/config come from the complete active artifact
          # bundle; a scoped image repair must not rebuild the Maven reactor.
          bake_target=analytics
          [ "$command" = build ] && bake_target=analytics-runtime
          [[ " ${bake_targets[*]} " == *" $bake_target "* ]] || bake_targets+=("$bake_target")
          ;;
        orthanc|orthanc-auth-service)
          [ "$ENABLE_ORTHANC" = true ] || {
            echo "ERROR: $target is disabled; use ENABLE_ORTHANC=true to build PACS" >&2
            exit 2
          }
          [[ " ${bake_targets[*]} " == *" $target "* ]] || bake_targets+=("$target")
          ;;
        eip-client|fhir-odoo|demo-data|senaite|runtime-artifacts|senaite-base|analytics-connect|analytics-connect-setup|superset|frontend-tests)
          [[ " ${bake_targets[*]} " == *" $target "* ]] || bake_targets+=("$target")
          ;;
        keycloak|sekmet-authority|frontend|odoo|env-substitution|backup)
          [[ " ${compose_targets[*]} " == *" $target "* ]] || compose_targets+=("$target")
          ;;
        *)
          echo "ERROR: unknown or upstream-only build target: $target" >&2
          exit 2
          ;;
      esac
    done
  fi

  if [ "$command" = build ]; then
    mkdir -p "$STATE_ROOT/releases/$SRX_RELEASE_TAG"
    SRX_GC_EXACT_BUILD_INTERNAL=1 SRX_BUILDX_BUILDER="$BUILDX_BUILDER" \
      bash "$REPO_ROOT/tools/srx-gc.sh" cache-capture --lock-held \
        --release "$SRX_RELEASE_TAG" --source "$SRX_SOURCE_REVISION"
  fi

  # HIS-0032 D5: the Orthanc image is one bake target, so a failing stage would
  # cancel its siblings. In --deployment-test only, each Orthanc build owner
  # (every "build-*" stage of the Orthanc Dockerfile) is solved independently as
  # a cache-only result after the shared framework producer, and each outcome is
  # a named ledger gate. The release-forming image solve that follows is
  # unchanged, and normal builds stay fail-fast.
  collect_orthanc_owner_stages() {
    local dockerfile="$REPO_ROOT/imaging/orthanc-builder/docker/orthanc/Dockerfile"
    local producer=build-orthanc-framework-native stage
    local -a stages=() pids=()
    mapfile -t stages < <(sed -n 's/^FROM .* AS \(build-[a-z0-9-]*\)$/\1/p' "$dockerfile")
    [[ " ${stages[*]} " == *" $producer "* ]] || {
      echo "ERROR: Orthanc framework producer stage $producer is missing" >&2
      exit 1
    }
    # shellcheck source=../tools/build-job-control.sh
    source "$REPO_ROOT/tools/build-job-control.sh"
    orthanc_owner_solve() {
      docker buildx bake \
        --allow=fs.read="$REPO_ROOT" \
        --builder "$BUILDX_BUILDER" \
        --set "orthanc.target=$1" \
        --set "orthanc.output=type=cacheonly" \
        -f "$REPO_ROOT/deploy/build/docker-bake.hcl" orthanc
    }
    orthanc_owner_solve "$producer" &
    srx_wait_build_jobs --keep-going "orthanc-owner-$producer=$!" || true
    for stage in "${stages[@]}"; do
      [ "$stage" != "$producer" ] || continue
      orthanc_owner_solve "$stage" &
      pids+=("orthanc-owner-$stage=$!")
    done
    srx_wait_build_jobs --keep-going "${pids[@]}" || true
  }

  # Submit the source dependency DAG and independent Compose targets together.
  # The dedicated BuildKit daemon, not shell worker counts, enforces the global
  # concurrency limit across both submissions; the exact value is
  # `max-parallelism` in deploy/build/buildkitd.toml.
  build_pids=()
  if [ "$deployment_test" = true ]; then
    if [ "$ENABLE_ORTHANC" = true ] &&
       [[ " ${bake_targets[*]} " == *" source-dag-with-orthanc "* ||
          " ${bake_targets[*]} " == *" orthanc "* ]]; then
      collect_orthanc_owner_stages
    fi
    for target in "${bake_targets[@]}"; do
      docker buildx bake \
        --allow=fs.read="$REPO_ROOT" \
        --builder "$BUILDX_BUILDER" \
        -f "$REPO_ROOT/deploy/build/docker-bake.hcl" "$target" &
      build_pids+=("$target=$!")
    done
    for target in "${bake_cache_targets[@]}"; do
      docker buildx bake \
        --allow=fs.read="$REPO_ROOT" \
        --builder "$BUILDX_BUILDER" \
        --set "$target.output=type=cacheonly" \
        -f "$REPO_ROOT/deploy/build/docker-bake.hcl" "$target" &
      build_pids+=("$target-cache=$!")
    done
    for target in "${compose_targets[@]}"; do
      "${compose[@]}" build "$target" &
      build_pids+=("$target=$!")
    done
    for target in "${compose_cache_targets[@]}"; do
      (
        "${compose[@]}" build --print "$target" \
          | docker buildx bake \
              --allow=fs.read="$REPO_ROOT" \
              --allow=fs.read="$SRX_BUILD_CACHE_ROOT" \
              --builder "$BUILDX_BUILDER" \
              --set '*.output=type=cacheonly' -f -
      ) &
      build_pids+=("$target-cache=$!")
    done
  else
    bake_pid=""
    compose_pid=""
    compose_cache_pid=""
    all_bake_targets=("${bake_targets[@]}" "${bake_cache_targets[@]}")
    if [ "${#all_bake_targets[@]}" -gt 0 ]; then
      bake_cache_args=()
      for target in "${bake_cache_targets[@]}"; do
        bake_cache_args+=(--set "$target.output=type=cacheonly")
      done
      docker buildx bake \
        --allow=fs.read="$REPO_ROOT" \
        --builder "$BUILDX_BUILDER" \
        "${bake_cache_args[@]}" \
        -f "$REPO_ROOT/deploy/build/docker-bake.hcl" \
        "${all_bake_targets[@]}" &
      bake_pid=$!
    fi
    if [ "${#compose_targets[@]}" -gt 0 ]; then
      "${compose[@]}" build "${compose_targets[@]}" &
      compose_pid=$!
    fi
    if [ "${#compose_cache_targets[@]}" -gt 0 ]; then
      (
        "${compose[@]}" build --print "${compose_cache_targets[@]}" \
          | docker buildx bake \
              --allow=fs.read="$REPO_ROOT" \
              --allow=fs.read="$SRX_BUILD_CACHE_ROOT" \
              --builder "$BUILDX_BUILDER" \
              --set '*.output=type=cacheonly' -f -
      ) &
      compose_cache_pid=$!
    fi
    [ -z "$bake_pid" ] || build_pids+=("$bake_pid")
    [ -z "$compose_pid" ] || build_pids+=("$compose_pid")
    [ -z "$compose_cache_pid" ] || build_pids+=("$compose_cache_pid")
  fi
  # shellcheck source=../tools/build-job-control.sh
  source "$REPO_ROOT/tools/build-job-control.sh"
  build_jobs_rc=0
  if [ "$deployment_test" = true ]; then
    srx_wait_build_jobs --keep-going "${build_pids[@]}" || build_jobs_rc=$?
  else
    srx_wait_build_jobs "${build_pids[@]}" || build_jobs_rc=$?
  fi
  if [ "$build_jobs_rc" -ne 0 ]; then
    record_deployment_test_gate candidate-formation build BLOCKED \
      "$build_jobs_rc" "build-${SRX_BUILD_FIRST_FAILED_TARGET:-build-jobs}"
    exit "$build_jobs_rc"
  fi

  if [ "$command" = build-check ]; then
    echo "Scoped build targets passed: ${*:2}" >&2
    exit 0
  fi

  image_inventory_status=0
  for name in "${local_images[@]}"; do
    if docker image inspect "srx-his/$name:$SRX_RELEASE_TAG" >/dev/null 2>&1; then
      record_deployment_test_gate "image-$name" build PASS 0
    else
      echo "ERROR: incomplete release; missing srx-his/$name:$SRX_RELEASE_TAG" >&2
      record_deployment_test_gate "image-$name" build FAIL 1 image-absent
      image_inventory_status=1
      [ "$deployment_test" = true ] || exit 1
    fi
  done
  [ "$image_inventory_status" -eq 0 ] || exit "$image_inventory_status"

  release_dir="$STATE_ROOT/releases/$SRX_RELEASE_TAG"
  mkdir -p "$release_dir" "$STATE_ROOT/candidates"
  runtime_artifacts_from_release="$(
    python3 "$REPO_ROOT/tools/release-state.py" list-units \
      --plan "$SRX_RELEASE_PLAN" --action reuse \
      | awk -F'|' '$1 == "runtime-artifacts" { print $4 }'
  )"
  runtime_artifacts_reuse_distro=""
  if [ -n "$runtime_artifacts_from_release" ]; then
    runtime_artifacts_reuse_distro="$STATE_ROOT/releases/$runtime_artifacts_from_release/distro"
  fi
  bash "$REPO_ROOT/tools/export-runtime-artifacts.sh" \
    "srx-his/runtime-artifacts:$SRX_RELEASE_TAG" "$release_dir/distro" \
    "$runtime_artifacts_reuse_distro"
  overlay_analytics_runtime_files "$release_dir/distro"

  candidate="$STATE_ROOT/candidates/$SRX_RELEASE_TAG.env"
  candidate_tmp="$candidate.tmp"
  python3 "$REPO_ROOT/tools/release-state.py" finalize \
    --repo "$REPO_ROOT" --state "$STATE_ROOT" --plan "$SRX_RELEASE_PLAN" \
    --distro "$release_dir/distro" >/dev/null
  {
    printf 'SRX_RELEASE_TAG=%s\n' "$SRX_RELEASE_TAG"
    printf 'SRX_SOURCE_REVISION=%s\n' "$SRX_SOURCE_REVISION"
    printf 'DISTRO_PATH=%s\n' "$release_dir/distro"
  } > "$candidate_tmp"
  mv "$candidate_tmp" "$candidate"
  echo "Complete candidate: $candidate" >&2
  if ! SRX_GC_EXACT_BUILD_INTERNAL=1 SRX_BUILDX_BUILDER="$BUILDX_BUILDER" \
      bash "$REPO_ROOT/tools/srx-gc.sh" cache-finalize --lock-held \
        --release "$SRX_RELEASE_TAG" --source "$SRX_SOURCE_REVISION"; then
    echo "WARNING: exact-build cache compaction is pending; the candidate remains complete" >&2
  fi
  exit 0
fi

if [ "$command" = deploy-release-internal ]; then
  release_tag="${SRX_RELEASE_TAG:-}"
  source_revision="${SRX_SOURCE_REVISION:-}"
  [ -n "$release_tag" ] && [ -n "$source_revision" ] || {
    echo "ERROR: activated release metadata is incomplete" >&2
    exit 78
  }
  current_revision="$(git -C "$REPO_ROOT" rev-parse HEAD)"
  [ "$current_revision" = "$source_revision" ] || {
    echo "ERROR: release $release_tag was formed from $source_revision but this checkout is $current_revision" >&2
    echo "       exact-source convergence is required; synchronize the VPS source first" >&2
    exit 78
  }
  [ -z "$(GIT_OPTIONAL_LOCKS=0 git -C "$REPO_ROOT" status --porcelain --untracked-files=normal)" ] || {
    echo "ERROR: the release convergence checkout is dirty" >&2
    exit 78
  }
  export SRX_RELEASE_CONVERGENCE_INTERNAL=1

  backup_scheduler_id=""
  pause_backup_scheduler_for_release() {
    local deadline
    local -a backup_schedulers
    mapfile -t backup_schedulers < <(
      docker ps -q \
        --filter "label=com.docker.compose.project=$COMPOSE_PROJECT_NAME" \
        --filter "label=com.docker.compose.service=backup"
    )
    [ "${#backup_schedulers[@]}" -le 1 ] || {
      echo "ERROR: multiple live backup schedulers belong to $COMPOSE_PROJECT_NAME" >&2
      return 1
    }
    [ "${#backup_schedulers[@]}" -eq 1 ] || return 0

    backup_scheduler_id="${backup_schedulers[0]}"
    docker stop --time 30 "$backup_scheduler_id" >/dev/null
    deadline=$((SECONDS + 600))
    while docker ps -q \
      --filter "label=restic-compose-backup.process-${COMPOSE_PROJECT_NAME}=True" \
      | grep -q .; do
      [ "$SECONDS" -lt "$deadline" ] || {
        echo "ERROR: active backup process did not finish within 600 seconds" >&2
        return 1
      }
      sleep 2
    done
    echo "SRX_BACKUP_LIFECYCLE_EXCLUSION=PASS scheduler=$backup_scheduler_id"
  }
  resume_backup_scheduler_after_release_failure() {
    local status=$?
    trap - EXIT INT TERM
    if [ -n "$backup_scheduler_id" ] \
        && docker container inspect "$backup_scheduler_id" >/dev/null 2>&1 \
        && [ "$(docker container inspect --format '{{.State.Running}}' "$backup_scheduler_id")" != true ]; then
      docker start "$backup_scheduler_id" >/dev/null || \
        echo "ERROR: failed to resume prior backup scheduler $backup_scheduler_id" >&2
    fi
    exit "$status"
  }
  resume_backup_scheduler_for_release() {
    local current_scheduler=""
    if [ -n "$backup_scheduler_id" ] \
        && docker container inspect "$backup_scheduler_id" >/dev/null 2>&1 \
        && [ "$(docker container inspect --format '{{.State.Running}}' "$backup_scheduler_id")" != true ]; then
      docker start "$backup_scheduler_id" >/dev/null
    fi
    current_scheduler="$(docker ps -q \
      --filter "label=com.docker.compose.project=$COMPOSE_PROJECT_NAME" \
      --filter "label=com.docker.compose.service=backup" | head -n2)"
    [ "$(printf '%s\n' "$current_scheduler" | sed -e '/^$/d' | wc -l)" -le 1 ] || {
      echo "ERROR: multiple backup schedulers are running after release convergence" >&2
      return 1
    }
    echo "SRX_BACKUP_LIFECYCLE_RESUME=PASS scheduler=${current_scheduler:-none}"
  }
  trap resume_backup_scheduler_after_release_failure EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM

  deploy_lifecycle() {
    python3 "$REPO_ROOT/tools/release-state.py" lifecycle \
      --state "$STATE_ROOT" "$@" "$release_tag"
  }
  export SRX_DEPLOYMENT_PLAN_PATH="$STATE_ROOT/releases/$release_tag/deployment-plan.json"
  deployment_plan_mode=full
  deployment_recreate=()
  prepare_release_deployment_plan() {
    mapfile -t current_containers < <("${compose[@]}" ps -a -q)
    "${compose[@]}" config --format json \
      | python3 "$REPO_ROOT/tools/release-state.py" deployment-plan \
          --state "$STATE_ROOT" --compose-config - \
          --output "$SRX_DEPLOYMENT_PLAN_PATH" "${current_containers[@]}"
    deployment_plan_mode="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["mode"])' "$SRX_DEPLOYMENT_PLAN_PATH")"
    mapfile -t deployment_recreate < <(
      python3 -c 'import json,sys; print("\n".join(json.load(open(sys.argv[1], encoding="utf-8"))["recreate"]))' "$SRX_DEPLOYMENT_PLAN_PATH"
    )
  }
  # The next build plans selective convergence from these fingerprints. They
  # are computed from this release's own Compose model, never from a later
  # checkout, which is why release-status stays read-only (D214).
  observe_release_runtime() {
    local -a runtime_containers
    mapfile -t runtime_containers < <("${compose[@]}" ps -a -q)
    "${compose[@]}" config --format json \
      | python3 "$REPO_ROOT/tools/release-state.py" observe \
          --state "$STATE_ROOT" --repo "$REPO_ROOT" --compose-config - \
          "${runtime_containers[@]}"
  }
  release_service_recreate() {
    local service="$1" candidate
    case "$service" in
      odoo|eip-odoo-openmrs)
        [ "$odoo_reconciliation_performed" != true ] || return 0
        ;;
    esac
    [ "$deployment_plan_mode" = full ] && return 0
    for candidate in "${deployment_recreate[@]}"; do
      [ "$candidate" != "$service" ] || return 0
    done
    return 1
  }
  hold_release_service() {
    local service="$1"
    if release_service_recreate "$service"; then
      bash "$REPO_ROOT/deploy/srx-compose.sh" stop "$service"
    else
      echo "SRX_RELEASE_SERVICE_HOLD=SKIP service=$service reason=exact-fingerprint"
    fi
  }
  hold_release_odoo_eip() {
    if release_service_recreate eip-odoo-openmrs \
        || ! odoo_reconciliation_receipt_matches "$REPO_ROOT"; then
      bash "$REPO_ROOT/deploy/srx-compose.sh" stop eip-odoo-openmrs
    else
      echo "SRX_RELEASE_SERVICE_HOLD=SKIP service=eip-odoo-openmrs reason=exact-fingerprint-and-odoo-receipt"
    fi
  }
  converge_release_service() {
    local service="${!#}"
    set -- "${@:1:$#-1}"
    if release_service_recreate "$service"; then
      bash "$REPO_ROOT/deploy/srx-compose.sh" up -d --pull never "$@" "$service"
    else
      bash "$REPO_ROOT/deploy/srx-compose.sh" ps --status running --services \
        | grep -Fxq "$service" || return 1
      echo "SRX_RELEASE_SERVICE_RECREATE=SKIP service=$service reason=exact-fingerprint"
    fi
  }
  reconcile_release_analytics_connectors() {
    bash "$REPO_ROOT/deploy/srx-compose.sh" run --rm --no-deps \
      --entrypoint /bin/bash analytics-connect-setup \
      /opt/setup-connect.sh --recover-failed
  }
  declare -A deployment_test_gate_status=()
  declare -A deployment_test_gate_root=()
  deployment_test_first_failure=""
  deployment_test_first_exit=0
  if [ "$deployment_test" = true ]; then
    if [ "$deployment_activation_status" -eq 0 ]; then
      deployment_test_gate_status[activation]=PASS
    else
      deployment_test_gate_status[activation]=FAIL
      deployment_test_gate_root[activation]=activation
      deployment_test_first_failure=activation
      deployment_test_first_exit="$deployment_activation_status"
    fi
  fi
  deployment_test_gate_kind() {
    case "$1" in
      activation|backup-lifecycle-exclusion|deployment-selection|odoo-eip-hold|senaite-eip-hold|orthanc-eip-hold|orthanc-service-deprojection|compose-convergence|identity-reconciliation|authority-organization-reconciliation|managed-profile-reconciliation|managed-profile-sso-signin|proxy-restart|backup-lifecycle-resume) printf mutation ;;
      odoo-database-readiness|openmrs-readiness|odoo-eip-exact-release|senaite-readiness|orthanc-eip-identity-refresh|senaite-eip-exact-release) printf service ;;
      odoo-module-reconciliation|odoo-outpatient-cash-reconciliation|analytics-connector-reconciliation|d20-reconciliation|senaite-profile-reconciliation) printf reconciliation ;;
      *) printf readback ;;
    esac
  }
  deployment_test_gate_dependencies() {
    case "$1" in
      backup-lifecycle-exclusion|lifecycle-deploying) printf 'activation' ;;
      deployment-selection) printf 'activation backup-lifecycle-exclusion' ;;
      odoo-database-readiness|odoo-eip-hold|senaite-eip-hold) printf 'deployment-selection' ;;
      odoo-module-reconciliation) printf 'odoo-database-readiness odoo-eip-hold' ;;
      odoo-state-readback) printf 'odoo-module-reconciliation' ;;
      doctor-fee-route-readback|senaite-route-readback) printf 'activation' ;;
      orthanc-eip-hold|orthanc-service-deprojection) printf 'activation backup-lifecycle-exclusion' ;;
      compose-convergence)
        if [ "$ENABLE_ORTHANC" = true ]; then
          printf 'backup-lifecycle-exclusion odoo-eip-hold senaite-eip-hold odoo-module-reconciliation odoo-state-readback orthanc-eip-hold'
        else
          printf 'backup-lifecycle-exclusion odoo-eip-hold senaite-eip-hold odoo-module-reconciliation odoo-state-readback orthanc-service-deprojection'
        fi
        ;;
      analytics-connector-reconciliation) printf 'compose-convergence' ;;
      openmrs-readiness|senaite-readiness|identity-reconciliation) printf 'compose-convergence' ;;
      bed-occupancy-openmrs-readback) printf 'openmrs-readiness' ;;
      odoo-eip-exact-release) printf 'compose-convergence openmrs-readiness odoo-state-readback doctor-fee-route-readback bed-occupancy-openmrs-readback' ;;
      d20-reconciliation) printf 'compose-convergence odoo-eip-exact-release' ;;
      senaite-profile-reconciliation) printf 'senaite-readiness d20-reconciliation' ;;
      orthanc-eip-authorization-preflight) printf 'identity-reconciliation compose-convergence orthanc-eip-hold' ;;
      orthanc-eip-identity-refresh) printf 'orthanc-eip-authorization-preflight identity-reconciliation openmrs-readiness d20-reconciliation orthanc-eip-hold' ;;
      orthanc-eip-first-start) printf 'orthanc-eip-identity-refresh' ;;
      authority-organization-reconciliation) printf 'identity-reconciliation compose-convergence' ;;
      managed-profile-reconciliation) printf 'identity-reconciliation authority-organization-reconciliation' ;;
      authority-organization-readback) printf 'managed-profile-reconciliation' ;;
      proxy-restart) printf 'compose-convergence' ;;
      managed-profile-sso-signin) printf 'managed-profile-reconciliation proxy-restart odoo-state-readback' ;;
      managed-profile-access-readback) printf 'managed-profile-sso-signin' ;;
      odoo-outpatient-cash-reconciliation) printf 'managed-profile-sso-signin odoo-state-readback' ;;
      odoo-setup-readback) printf 'compose-convergence odoo-state-readback' ;;
      o3-readiness) printf 'compose-convergence proxy-restart' ;;
      senaite-eip-exact-release) printf 'senaite-eip-hold openmrs-readiness senaite-readiness d20-reconciliation senaite-profile-reconciliation identity-reconciliation senaite-route-readback' ;;
      senaite-current-state) printf 'senaite-eip-exact-release' ;;
      runtime-observation) printf 'senaite-current-state' ;;
      release-status) printf 'senaite-current-state' ;;
      provenance) printf 'senaite-current-state' ;;
      d20-runtime) printf 'compose-convergence analytics-connector-reconciliation senaite-current-state' ;;
      backup-lifecycle-resume) printf '' ;;
      *) printf '' ;;
    esac
  }
  record_deployment_test_not_applicable() {
    local gate="$1" kind
    [ "$deployment_test" = true ] || return 0
    kind="$(deployment_test_gate_kind "$gate")"
    deployment_test_gate_status[$gate]=NOT_APPLICABLE
    record_deployment_test_gate "$gate" "$kind" NOT_APPLICABLE 0
  }
  fail_deploy_release_step() {
    local gate="$1" status="$2"
    deploy_lifecycle --status failed --source-head "$source_revision" \
      --gate "$gate" --exit-code "$status" || true
    echo "SRX_RELEASE_FAILED release=$release_tag gate=$gate exit=$status" >&2
    echo "The exact selected release remains active for diagnosis; no automatic application or data rollback was attempted." >&2
    exit "$status"
  }
  run_deploy_release_step() {
    local gate="$1"
    shift
    local status=0 kind dependency dependency_status blocker=""
    if [ "$deployment_test" = true ]; then
      kind="$(deployment_test_gate_kind "$gate")"
      for dependency in $(deployment_test_gate_dependencies "$gate"); do
        dependency_status="${deployment_test_gate_status[$dependency]:-BLOCKED}"
        if [ "$dependency_status" != PASS ]; then
          blocker="${deployment_test_gate_root[$dependency]:-$dependency}"
          deployment_test_gate_status[$gate]=BLOCKED
          deployment_test_gate_root[$gate]="$blocker"
          record_deployment_test_gate "$gate" "$kind" BLOCKED 0 "$blocker"
          if [ -z "$deployment_test_first_failure" ]; then
            deployment_test_first_failure="$blocker"
            deployment_test_first_exit=78
          fi
          return 0
        fi
      done
      set +e
      "$@"
      status=$?
      set -e
      if [ "$status" -eq 0 ]; then
        deployment_test_gate_status[$gate]=PASS
        record_deployment_test_gate "$gate" "$kind" PASS 0
      else
        deployment_test_gate_status[$gate]=FAIL
        deployment_test_gate_root[$gate]="$gate"
        record_deployment_test_gate "$gate" "$kind" FAIL "$status" "$gate"
        if [ -z "$deployment_test_first_failure" ]; then
          deployment_test_first_failure="$gate"
          deployment_test_first_exit="$status"
        fi
      fi
      return 0
    fi
    set +e
    "$@"
    status=$?
    set -e
    [ "$status" -eq 0 ] || fail_deploy_release_step "$gate" "$status"
  }
  verify_orthanc_eip_preflight() {
    bash "$REPO_ROOT/deploy/srx-compose.sh" run --rm --no-deps \
      --entrypoint /bin/sh eip-openmrs-orthanc -ec '
        token_body="$(wget -qO- \
          --header="Content-Type: application/x-www-form-urlencoded" \
          --post-data="grant_type=client_credentials&client_id=${OAUTH_CLIENT_ID}&client_secret=${OAUTH_CLIENT_SECRET}&scope=${OAUTH_CLIENT_SCOPE}" \
          "${OAUTH_ACCESS_TOKEN_URL}")"
        token="$(printf "%s" "$token_body" | sed -n "s/.*\"access_token\":\"\([^\"]*\)\".*/\1/p")"
        [ -n "$token" ] || {
          echo "ORTHANC_EIP_PREFLIGHT=FAIL gate=token-issuance" >&2
          exit 1
        }
        for resource in studies worklists; do
          response="$(mktemp)"
          headers="$(mktemp)"
          wget -q -S -O "$response" \
            --header="Authorization: Bearer ${token}" \
            --header="Accept: application/json" \
            "http://orthanc:8042/${resource}" 2>"$headers" || true
          code="$(awk '\''/^  HTTP\// {value=$2} END {print value}'\'' "$headers")"
          [ "$code" = 200 ] && grep -q '\''^[[:space:]]*\['\'' "$response" || {
            rm -f "$response" "$headers"
            echo "ORTHANC_EIP_PREFLIGHT=FAIL gate=authenticated-${resource} http=${code:-none}" >&2
            exit 1
          }
          rm -f "$response" "$headers"
        done
        echo "ORTHANC_EIP_PREFLIGHT=PASS token=issued auth_service=accepted studies_http=200 worklists_http=200"
      '
  }
  verify_orthanc_eip_first_start() {
    local started_at="$1" attempt logs cursor_state
    if ! release_service_recreate eip-openmrs-orthanc; then
      bash "$REPO_ROOT/deploy/srx-compose.sh" ps --status running --services \
        | grep -Fxq eip-openmrs-orthanc || return 1
      cursor_state="$(bash "$REPO_ROOT/deploy/srx-compose.sh" exec -T eip-openmrs-orthanc \
        sh -eu -c 'test -s /eip-home/.orthanc-changes-cursor && echo present')" || return $?
      [ "$cursor_state" = present ] || return 1
      echo "ORTHANC_EIP_FIRST_START=PASS reuse=exact-fingerprint cursor=present"
      return 0
    fi
    for attempt in $(seq 1 18); do
      logs="$(bash "$REPO_ROOT/deploy/srx-compose.sh" logs --since "$started_at" \
        --no-color eip-openmrs-orthanc 2>&1 || true)"
      if grep -Eq 'statusCode: (401|403)|HTTP[^[:cntrl:]]* (401|403)' <<<"$logs"; then
        printf '%s\n' "$logs" >&2
        echo "ORTHANC_EIP_FIRST_START=FAIL authorization_rejection=true" >&2
        return 1
      fi
      if grep -Fq 'ORTHANC_CURRENT_STATE_CONVERGENCE=PASS' <<<"$logs" \
          && grep -Fq 'Orthanc changes poll completed' <<<"$logs"; then
        cursor_state="$(bash "$REPO_ROOT/deploy/srx-compose.sh" exec -T eip-openmrs-orthanc \
          sh -eu -c 'test -s /eip-home/.orthanc-changes-cursor && echo present')" || {
          echo "ORTHANC_EIP_FIRST_START=FAIL reason=cursor-readback" >&2
          return 1
        }
        [ "$cursor_state" = present ] || {
          echo "ORTHANC_EIP_FIRST_START=FAIL reason=cursor-absent" >&2
          return 1
        }
        echo "ORTHANC_EIP_FIRST_START=PASS authorization_rejections=0 watcher=active reconciliation=complete cursor=present"
        return 0
      fi
      sleep 10
    done
    printf '%s\n' "$logs" >&2
    echo "ORTHANC_EIP_FIRST_START=FAIL reason=convergence-timeout" >&2
    return 1
  }
  verify_doctor_fee_route_boundary() {
    local route_dir="$DISTRO_PATH/binaries/eip-odoo-openmrs" route_sha
    local -a route_jars=()
    mapfile -t route_jars < <(
      find "$route_dir" -maxdepth 1 -type f -name 'eip-odoo-openmrs-*.jar' -print
    )
    [ "${#route_jars[@]}" -eq 1 ] || {
      echo "SRX_DOCTOR_FEE_ROUTE_BOUNDARY=FAIL jars=${#route_jars[@]} directory=$route_dir" >&2
      return 1
    }
    route_sha="$(sha256sum "${route_jars[0]}" | cut -d' ' -f1)"
    echo "SRX_DOCTOR_FEE_ROUTE_BOUNDARY=PASS jar=$(basename "${route_jars[0]}") sha256=$route_sha"
  }
  verify_senaite_route_boundary() {
    local route_dir="$DISTRO_PATH/binaries/eip-openmrs-senaite" route_sha
    local -a route_jars=()
    mapfile -t route_jars < <(
      find "$route_dir" -maxdepth 1 -type f -name 'eip-openmrs-senaite-*.jar' -print
    )
    [ "${#route_jars[@]}" -eq 1 ] || {
      echo "SRX_SENAITE_ROUTE_BOUNDARY=FAIL jars=${#route_jars[@]} directory=$route_dir" >&2
      return 1
    }
    route_sha="$(sha256sum "${route_jars[0]}" | cut -d' ' -f1)"
    echo "SRX_SENAITE_ROUTE_BOUNDARY=PASS jar=$(basename "${route_jars[0]}") sha256=$route_sha"
  }
  verify_senaite_current_state() {
    local started_at="$1" attempt logs cursor_state
    if ! release_service_recreate eip-openmrs-senaite; then
      bash "$REPO_ROOT/deploy/srx-compose.sh" ps --status running --services \
        | grep -Fxq eip-openmrs-senaite || return 1
      cursor_state="$(bash "$REPO_ROOT/deploy/srx-compose.sh" exec -T eip-openmrs-senaite \
        sh -eu -c 'test -s /eip-home/.senaite-analysis-request.cursor && echo present')" || return $?
      [ "$cursor_state" = present ] || return 1
      echo "SRX_SENAITE_CURRENT_STATE=PASS reuse=exact-fingerprint cursor=present"
      return 0
    fi
    for attempt in $(seq 1 60); do
      logs="$(bash "$REPO_ROOT/deploy/srx-compose.sh" logs --since "$started_at" --no-color \
        eip-openmrs-senaite 2>&1 || true)"
      if grep -Fq 'SENAITE_CURRENT_STATE_CONVERGENCE=PASS' <<<"$logs"; then
        cursor_state="$(bash "$REPO_ROOT/deploy/srx-compose.sh" exec -T eip-openmrs-senaite \
          sh -eu -c 'test -s /eip-home/.senaite-analysis-request.cursor && echo present')" || {
          bash "$REPO_ROOT/deploy/srx-compose.sh" stop eip-openmrs-senaite >/dev/null 2>&1 || true
          echo "SRX_SENAITE_CURRENT_STATE=FAIL reason=cursor-readback" >&2
          return 1
        }
        [ "$cursor_state" = present ] || {
          bash "$REPO_ROOT/deploy/srx-compose.sh" stop eip-openmrs-senaite >/dev/null 2>&1 || true
          echo "SRX_SENAITE_CURRENT_STATE=FAIL reason=cursor-absent" >&2
          return 1
        }
        echo "SRX_SENAITE_CURRENT_STATE=PASS cursor=present"
        return 0
      fi
      if ! bash "$REPO_ROOT/deploy/srx-compose.sh" ps --status running --services \
          | grep -Fxq eip-openmrs-senaite; then
        echo "$logs" >&2
        bash "$REPO_ROOT/deploy/srx-compose.sh" stop eip-openmrs-senaite >/dev/null 2>&1 || true
        echo "SRX_SENAITE_CURRENT_STATE=FAIL reason=pair-not-running" >&2
        return 1
      fi
      sleep 10
    done
    echo "$logs" >&2
    bash "$REPO_ROOT/deploy/srx-compose.sh" stop eip-openmrs-senaite >/dev/null 2>&1 || true
    echo "SRX_SENAITE_CURRENT_STATE=FAIL reason=convergence-timeout" >&2
    return 1
  }
  verify_bed_occupancy_openmrs_boundary() {
    bash "$REPO_ROOT/deploy/srx-compose.sh" exec -T mysql sh -eu -c '
      readback="$(mariadb --protocol=tcp -h 127.0.0.1 \
        -u "$OPENMRS_DB_USER" -p"$OPENMRS_DB_PASSWORD" "$OPENMRS_DB_NAME" -Nse \
        "SELECT CONCAT(
           (SELECT COUNT(*)
              FROM liquibasechangelog
             WHERE id = '\''SRX_20260912_6'\'' AND author = '\''sekmet'\''), '\''|'\'',
           (SELECT COUNT(*)
              FROM bed_patient_assignment_map
             WHERE voided = 0
               AND date_stopped IS NULL
               AND (
                   revision IS NULL OR revision < 0
                   OR bed_uuid_snapshot IS NULL
                   OR bed_type_uuid_snapshot IS NULL
                   OR ward_location_uuid_snapshot IS NULL
               )))")"
      [ "$readback" = "1|0" ] || {
        echo "SRX_BED_OCCUPANCY_OPENMRS_BOUNDARY=FAIL state=$readback" >&2
        exit 1
      }
      echo "SRX_BED_OCCUPANCY_OPENMRS_BOUNDARY=PASS changeset=SRX_20260912_6 active_incomplete=0"
    '
  }
  # OpenMRS's first start on an empty database runs after the servlet container
  # has initialised, so module servlets (OAuth2 login) cannot register until the
  # next start (HIS-0020 D209). Under build --cold (D210), restart OpenMRS once
  # when initialization left the OAuth2 login endpoint unregistered; then
  # require it. A normal build only waits.
  openmrs_oauth2login_status() {
    bash "$REPO_ROOT/deploy/srx-compose.sh" exec -T openmrs \
      curl -s -o /dev/null -w '%{http_code}' http://localhost:8080/openmrs/oauth2login 2>/dev/null || true
  }
  ensure_openmrs_ready() {
    bash "$REPO_ROOT/tools/wait-openmrs-initialization.sh" || return
    # Only a first start on an empty application state (build --cold) runs
    # the InitializationFilter path that defers servlet registration.
    if [ "${SRX_COLD_START:-0}" = 1 ] && [ "$(openmrs_oauth2login_status)" = 404 ]; then
      echo "OPENMRS_WEB_REGISTRATION=RESTART reason=first-start-servlet-context"
      bash "$REPO_ROOT/deploy/srx-compose.sh" restart openmrs || return
      bash "$REPO_ROOT/tools/wait-openmrs-initialization.sh" || return
      if [ "$(openmrs_oauth2login_status)" = 404 ]; then
        echo "OPENMRS_WEB_REGISTRATION=FAIL endpoint=/openmrs/oauth2login" >&2
        return 1
      fi
      echo "OPENMRS_WEB_REGISTRATION=PASS endpoint=/openmrs/oauth2login"
    fi
    verify_native_address_hierarchy_ready
  }
  native_address_hierarchy_target() {
    local target="$DISTRO_PATH/configs/openmrs/initializer_config/addresshierarchy/addresshierarchy.csv"
    [ -s "$target" ] || {
      echo "SRX_ADDRESS_HIERARCHY=FAIL reason=release-input-absent" >&2
      return 1
    }
    head -n1 "$target" | cut -d, -f1 | cut -d% -f1
  }
  native_address_hierarchy_state() {
    bash "$REPO_ROOT/deploy/srx-compose.sh" exec -T mysql sh -eu -c '
      mariadb -N -B -uroot -p"$MYSQL_ROOT_PASSWORD" openmrs -e "
        SELECT CONCAT(
          (SELECT COUNT(*) FROM patient WHERE voided=0),0x7c,
          (SELECT COUNT(*) FROM person_address WHERE voided=0),0x7c,
          (SELECT COUNT(*) FROM address_hierarchy_address_to_entry_map),0x7c,
          (SELECT COUNT(*) FROM address_hierarchy_entry WHERE parent_id IS NULL AND name=0xD985D8B5D8B1),0x7c,
          (SELECT COUNT(*) FROM address_hierarchy_entry WHERE parent_id IS NULL AND name=0x43616d626f646961),0x7c,
          (SELECT COUNT(*) FROM address_hierarchy_entry)
        )"
    '
  }
  verify_native_address_hierarchy_transition() {
    local target_root observed patients addresses links egypt cambodia entries backup
    target_root="$(native_address_hierarchy_target)" || return
    case "$target_root" in
      مصر|Cambodia) ;;
      *) echo "SRX_ADDRESS_HIERARCHY=FAIL reason=unknown-release-root" >&2; return 1 ;;
    esac
    if [ "${SRX_COLD_START:-0}" = 1 ]; then
      [ "$target_root" = مصر ] || {
        echo "SRX_ADDRESS_HIERARCHY=FAIL reason=cold-candidate-not-egyptian" >&2
        return 1
      }
      return 0
    fi
    bash "$REPO_ROOT/deploy/srx-compose.sh" ps --status running --services \
      | grep -Fxq mysql || {
      echo "SRX_ADDRESS_HIERARCHY=FAIL reason=warm-mysql-not-running" >&2
      return 1
    }
    observed="$(native_address_hierarchy_state)" || return
    IFS='|' read -r patients addresses links egypt cambodia entries <<<"$observed"
    if [ "$egypt" -gt 0 ] && [ "$target_root" != مصر ]; then
      echo "SRX_ADDRESS_HIERARCHY=FAIL reason=incompatible-cambodian-rollback" >&2
      return 1
    fi
    if [ "$target_root" = مصر ] && [ "$cambodia" -gt 0 ]; then
      [ "$addresses" = 0 ] && [ "$links" = 0 ] || {
        echo "SRX_ADDRESS_HIERARCHY=FAIL reason=retained-address-state patients=$patients addresses=$addresses links=$links" >&2
        return 1
      }
      release_service_recreate openmrs || {
        echo "SRX_ADDRESS_HIERARCHY=FAIL reason=openmrs-not-selected-for-recreation" >&2
        return 1
      }
      umask 077
      mkdir -p "$STATE_ROOT/manual-backups"
      backup="$STATE_ROOT/manual-backups/pre-egypt-address-$(date -u +%Y%m%dT%H%M%SZ)-$$.sql.gz"
      bash "$REPO_ROOT/deploy/srx-compose.sh" exec -T mysql sh -eu -c '
        exec mariadb-dump --single-transaction -uroot -p"$MYSQL_ROOT_PASSWORD" openmrs \
          address_hierarchy_entry address_hierarchy_level \
          address_hierarchy_address_to_entry_map person_address
      ' | gzip -9 >"$backup" || return
      gzip -t "$backup" || return
      echo "SRX_ADDRESS_HIERARCHY=BACKED_UP path=$backup old_entries=$entries"
    fi
  }
  verify_native_address_hierarchy_ready() {
    local target_root observed patients addresses links egypt cambodia entries
    target_root="$(native_address_hierarchy_target)" || return
    observed="$(native_address_hierarchy_state)" || return
    IFS='|' read -r patients addresses links egypt cambodia entries <<<"$observed"
    if [ "$target_root" = مصر ]; then
      [ "$egypt" = 1 ] && [ "$cambodia" = 0 ] && [ "$entries" = 393 ] || {
        echo "SRX_ADDRESS_HIERARCHY=FAIL reason=egyptian-native-readback roots=$egypt/$cambodia entries=$entries" >&2
        return 1
      }
      echo "SRX_ADDRESS_HIERARCHY=PASS country=Egypt governorates=27 districts=365"
    fi
  }
  converge_release_compose() {
    local first_up_status=0 service
    verify_native_address_hierarchy_transition || return
    local -a selected_services=()
    if [ "$deployment_plan_mode" != full ]; then
      for service in "${deployment_recreate[@]}"; do
        case "$service" in
          eip-odoo-openmrs|eip-openmrs-senaite|eip-openmrs-orthanc) continue ;;
        esac
        selected_services+=("$service")
      done
      if [ "$odoo_reconciliation_performed" = true ] \
          && [[ " ${selected_services[*]} " != *" odoo "* ]]; then
        selected_services+=(odoo)
      fi
      if [ "${#selected_services[@]}" -eq 0 ]; then
        echo "SRX_COMPOSE_CONVERGENCE=SKIP reason=exact-fingerprints"
        return 0
      fi
      echo "SRX_COMPOSE_CONVERGENCE=SELECTIVE services=${selected_services[*]}"
      bash "$REPO_ROOT/deploy/srx-compose.sh" up -d --pull never --no-deps \
        --force-recreate "${selected_services[@]}"
      return
    fi
    local -a up_args=("${eip_hold_args[@]}") targeted_args=("${eip_hold_args[@]}") held=() argument
    if [ "${SRX_COLD_START:-0}" = 1 ]; then
      # Under build --cold (HIS-0020 D210) held EIPs are left out of `up`:
      # each depends on a healthy OpenMRS, and even scaled to zero Compose
      # fails the whole call once the first start's long import marks OpenMRS
      # unhealthy. Their release steps start them after openmrs-readiness.
      for argument in "${eip_hold_args[@]}"; do
        [ "$argument" = --scale ] || held+=("${argument%=0}")
      done
      mapfile -t up_args < <(
        bash "$REPO_ROOT/deploy/srx-compose.sh" config --services \
          | grep -vxF -e '' "${held[@]/#/-e}"
      )
      if [ "${#up_args[@]}" -eq 0 ]; then
        echo "ERROR: the release defines no services to converge" >&2
        return 1
      fi
      targeted_args=()
    fi
    # Capture without toggling errexit: this gate runs under
    # run_deploy_release_step's set +e, and re-enabling errexit here would make
    # a failed convergence pass exit before the gate records the failure.
    bash "$REPO_ROOT/deploy/srx-compose.sh" up -d --pull never --force-recreate --remove-orphans \
      "${up_args[@]}" || first_up_status=$?
    if [ "$first_up_status" -ne 0 ]; then
      echo "SRX_FIRST_UP_INCOMPLETE release=$release_tag exit=$first_up_status; running the required convergence pass" >&2
      bash "$REPO_ROOT/deploy/srx-compose.sh" up -d --pull never --remove-orphans \
        "${up_args[@]}"
      return
    fi
    mapfile -t created_services < <(
      bash "$REPO_ROOT/deploy/srx-compose.sh" ps -a --status created --services \
        | sed -e '/^[[:space:]]*$/d' | grep -vxF -e '' "${held[@]/#/-e}"
    )
    if [ "${#created_services[@]}" -eq 0 ]; then
      echo "SRX_COMPOSE_CONVERGENCE=SKIP reason=no-created-services"
    else
      echo "SRX_COMPOSE_CONVERGENCE=TARGETED services=${created_services[*]}"
      bash "$REPO_ROOT/deploy/srx-compose.sh" up -d --pull never \
        "${targeted_args[@]}" "${created_services[@]}"
    fi
  }

  run_deploy_release_step backup-lifecycle-exclusion \
    pause_backup_scheduler_for_release
  run_deploy_release_step lifecycle-deploying \
    deploy_lifecycle --status deploying --source-head "$source_revision"
  run_deploy_release_step deployment-selection \
    prepare_release_deployment_plan
  run_deploy_release_step odoo-database-readiness \
    env SRX_RELEASE_CONVERGENCE_INTERNAL=1 \
      bash "$REPO_ROOT/deploy/srx-compose.sh" up -d --pull never postgresql
  run_deploy_release_step odoo-eip-hold \
    hold_release_odoo_eip
  run_deploy_release_step senaite-eip-hold \
    hold_release_service eip-openmrs-senaite
  run_deploy_release_step odoo-module-reconciliation \
    reconcile_release_odoo_modules "$REPO_ROOT"
  run_deploy_release_step odoo-state-readback \
    verify_release_odoo_modules_installed "$REPO_ROOT"
  run_deploy_release_step doctor-fee-route-readback \
    verify_doctor_fee_route_boundary
  if [ "$ENABLE_ORTHANC" != true ]; then
    # Compose ignores services whose profile is inactive, so `up
    # --remove-orphans` does not deproject already-running profile containers.
    # Target the three native services through the complete reviewed model;
    # `rm --stop --force` preserves their named persistent volumes.
    run_deploy_release_step orthanc-service-deprojection \
      "${orthanc_cleanup_compose[@]}" rm --stop --force \
        eip-openmrs-orthanc orthanc orthanc-auth-service
    record_deployment_test_not_applicable orthanc-eip-hold
  fi
  eip_hold_args=()
  release_service_recreate eip-odoo-openmrs && eip_hold_args+=(--scale eip-odoo-openmrs=0)
  release_service_recreate eip-openmrs-senaite && eip_hold_args+=(--scale eip-openmrs-senaite=0)
  if [ "$ENABLE_ORTHANC" = true ]; then
    run_deploy_release_step orthanc-eip-hold \
      hold_release_service eip-openmrs-orthanc
    release_service_recreate eip-openmrs-orthanc && eip_hold_args+=(--scale eip-openmrs-orthanc=0)
    record_deployment_test_not_applicable orthanc-service-deprojection
  fi
  run_deploy_release_step compose-convergence converge_release_compose
  run_deploy_release_step analytics-connector-reconciliation \
    reconcile_release_analytics_connectors
  run_deploy_release_step openmrs-readiness ensure_openmrs_ready
  run_deploy_release_step bed-occupancy-openmrs-readback \
    verify_bed_occupancy_openmrs_boundary
  run_deploy_release_step odoo-eip-exact-release \
    converge_release_service --no-deps --force-recreate --wait --wait-timeout 180 \
      eip-odoo-openmrs
  run_deploy_release_step senaite-readiness \
    converge_release_service --no-deps --force-recreate --wait --wait-timeout 600 senaite
  run_deploy_release_step d20-reconciliation \
    bash "$REPO_ROOT/tools/reconcile-d20-state.sh"
  run_deploy_release_step senaite-profile-reconciliation \
    bash "$REPO_ROOT/tools/reconcile-senaite-profile.sh"
  run_deploy_release_step identity-reconciliation \
    bash "$REPO_ROOT/tools/reconcile-sekmet-identity.sh"
  if [ "$ENABLE_ORTHANC" = true ]; then
    run_deploy_release_step orthanc-eip-authorization-preflight \
      verify_orthanc_eip_preflight
    orthanc_eip_started_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    run_deploy_release_step orthanc-eip-identity-refresh \
      converge_release_service --no-deps \
        --force-recreate --wait --wait-timeout 180 eip-openmrs-orthanc
    run_deploy_release_step orthanc-eip-first-start \
      verify_orthanc_eip_first_start "$orthanc_eip_started_at"
  else
    record_deployment_test_not_applicable orthanc-eip-authorization-preflight
    record_deployment_test_not_applicable orthanc-eip-identity-refresh
    record_deployment_test_not_applicable orthanc-eip-first-start
  fi
  run_deploy_release_step authority-organization-reconciliation \
    reconcile_release_authority_organization "$REPO_ROOT"
  run_deploy_release_step managed-profile-reconciliation \
    reconcile_release_managed_profiles "$REPO_ROOT"
  run_deploy_release_step authority-organization-readback \
    verify_release_authority_organization "$REPO_ROOT"
  run_deploy_release_step proxy-restart \
    converge_release_service --no-deps --force-recreate proxy
  run_deploy_release_step managed-profile-sso-signin \
    signin_release_managed_profiles "$REPO_ROOT"
  run_deploy_release_step managed-profile-access-readback \
    bash "$REPO_ROOT/tools/verify-sekmet-access-profiles.sh" --scope "$SRX_DEPLOYMENT_SCOPE"
  run_deploy_release_step odoo-outpatient-cash-reconciliation \
    reconcile_release_odoo_outpatient_cash "$REPO_ROOT"
  run_deploy_release_step odoo-setup-readback \
    verify_release_odoo_setup "$REPO_ROOT"
  run_deploy_release_step o3-readiness \
    bash "$REPO_ROOT/tools/verify-o3-enabled-surface.sh"
  run_deploy_release_step senaite-route-readback \
    verify_senaite_route_boundary
  senaite_eip_started_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  run_deploy_release_step senaite-eip-exact-release \
    converge_release_service --no-deps --force-recreate eip-openmrs-senaite
  run_deploy_release_step senaite-current-state \
    verify_senaite_current_state "$senaite_eip_started_at"
  run_deploy_release_step runtime-observation \
    observe_release_runtime
  run_deploy_release_step release-status \
    bash "$REPO_ROOT/deploy/srx-compose.sh" release-status
  run_deploy_release_step provenance \
    bash "$REPO_ROOT/tools/check-provenance.sh"
  run_deploy_release_step d20-runtime \
    bash "$REPO_ROOT/tools/verify-d20-runtime.sh"
  run_deploy_release_step backup-lifecycle-resume \
    resume_backup_scheduler_for_release
  trap - EXIT INT TERM
  if [ "$deployment_test" = true ] && [ -n "$deployment_test_first_failure" ]; then
    deployment_test_gate_status[ready]=BLOCKED
    deployment_test_gate_root[ready]="$deployment_test_first_failure"
    record_deployment_test_gate ready terminal BLOCKED 0 "$deployment_test_first_failure"
    deploy_lifecycle --status failed --source-head "$source_revision" \
      --gate "$deployment_test_first_failure" --exit-code "$deployment_test_first_exit" || true
    echo "SRX_RELEASE_FAILED release=$release_tag gate=$deployment_test_first_failure exit=$deployment_test_first_exit" >&2
    echo "The exact selected release remains active for diagnosis; no automatic application or data rollback was attempted." >&2
    exit "$deployment_test_first_exit"
  fi
  record_deployment_test_gate ready terminal PASS 0
  deploy_lifecycle --status ready --source-head "$source_revision"
  echo "SRX_RELEASE_READY release=$release_tag source=$source_revision" >&2
  exit 0
fi

if [ "$command" = up ]; then
  prepare_analytics_reconciliation
  compose_status=0
  "${compose[@]}" "$@" || compose_status=$?
  finalize_status=0
  finalize_analytics_reconciliation "$compose_status" || finalize_status=$?
  if [ "$compose_status" -ne 0 ]; then
    exit "$compose_status"
  fi
  if [ "$finalize_status" -ne 0 ]; then
    exit "$finalize_status"
  fi
  mapfile -t observed_containers < <("${compose[@]}" ps -a -q)
  if [ "${SRX_RELEASE_CONVERGENCE_INTERNAL:-0}" != 1 ] \
      && [ "${#observed_containers[@]}" -gt 0 ] \
      && [ -f "$STATE_ROOT/live-stack.json" ]; then
    # Loud on purpose: this is the one place that tells you whether the deploy
    # you just ran actually matches your current source, instead of relying on
    # checking the website or remembering to run a separate verification step.
    "${compose[@]}" config --format json \
      | python3 "$REPO_ROOT/tools/release-state.py" observe \
          --state "$STATE_ROOT" --repo "$REPO_ROOT" --fail-on-drift \
          --compose-config - "${observed_containers[@]}"
  fi
  exit 0
fi

if [ "$command" = release-status ]; then
  # A status query observes running containers and image IDs only. It never
  # re-fingerprints the release from this checkout's Compose model, which may
  # be newer than the release (HIS-0020 D214).
  mapfile -t observed_containers < <("${compose[@]}" ps -a -q)
  if [ "${#observed_containers[@]}" -gt 0 ] && [ -f "$STATE_ROOT/live-stack.json" ]; then
    python3 "$REPO_ROOT/tools/release-state.py" observe \
      --state "$STATE_ROOT" --repo "$REPO_ROOT" \
      "${observed_containers[@]}" >/dev/null
  fi
  shift
  exec python3 "$REPO_ROOT/tools/release-state.py" status --state "$STATE_ROOT" "$@"
fi

exec "${compose[@]}" "$@"
