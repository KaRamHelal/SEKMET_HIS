#!/usr/bin/env bash
# Manual-only, exact-scope teardown of live application state and of
# OpenBao's setup state, which the next build restores exactly from
# deploy/secrets/setup-state (HIS-0020 D216). Completed release and build
# acceleration state are deliberately preserved.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STATE_ROOT="${SRX_STATE_ROOT:-/opt/srx-his-state}"
BUILD_WORKTREES="${SRX_BUILD_WORKTREES:-/opt/srx-his-build-worktrees}"
EVIDENCE_DIR="${SRX_GOLDEN_EVIDENCE_DIR:-}"
CONFIRM=""
ACCEPT_ROLLBACK=false
EXPECTED_SOURCE=""
EXPECTED_RELEASE=""
CHECK_ONLY=false

usage() {
  echo "usage: $0 --check --expected-source <sha> --expected-release <release-id|none>" >&2
  echo "       $0 --confirm DELETE-LIVE-SRX-HIS-APPLICATION-STATE --accept-no-data-rollback --expected-source <sha> --expected-release <release-id|none>" >&2
}
while (($#)); do
  case "$1" in
    --check) CHECK_ONLY=true; shift ;;
    --confirm) CONFIRM="${2:-}"; shift 2 ;;
    --accept-no-data-rollback) ACCEPT_ROLLBACK=true; shift ;;
    --expected-source) EXPECTED_SOURCE="${2:-}"; shift 2 ;;
    --expected-release) EXPECTED_RELEASE="${2:-}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) usage; exit 2 ;;
  esac
done

[ -f "$ROOT/deploy/srx-compose.sh" ] || { echo "ERROR: live reset must run from a valid repository checkout" >&2; exit 78; }
[ "${SRX_DEPLOYMENT_SCOPE:-live}" = live ] || { echo "ERROR: live reset requires live scope" >&2; exit 78; }
[ "$STATE_ROOT" = /opt/srx-his-state ] || { echo "ERROR: unexpected state root: $STATE_ROOT" >&2; exit 78; }
[ "$BUILD_WORKTREES" = /opt/srx-his-build-worktrees ] || { echo "ERROR: unexpected build-worktree root: $BUILD_WORKTREES" >&2; exit 78; }
[ -n "$EXPECTED_SOURCE" ] && [ -n "$EXPECTED_RELEASE" ] || { echo "ERROR: expected source and release are required" >&2; exit 78; }
if [ "$CHECK_ONLY" = true ]; then
  [ -z "$CONFIRM" ] && [ "$ACCEPT_ROLLBACK" = false ] || {
    echo "ERROR: --check cannot be combined with destructive confirmation" >&2
    exit 78
  }
else
  [ "$CONFIRM" = DELETE-LIVE-SRX-HIS-APPLICATION-STATE ] || { echo "ERROR: exact live reset confirmation is required" >&2; exit 78; }
  [ "$ACCEPT_ROLLBACK" = true ] || { echo "ERROR: --accept-no-data-rollback is required" >&2; exit 78; }
  case "$EVIDENCE_DIR" in
    /opt/srx-his-golden-evidence/*) ;;
    *) echo "ERROR: set SRX_GOLDEN_EVIDENCE_DIR below /opt/srx-his-golden-evidence" >&2; exit 78 ;;
  esac
  [ ! -e "$EVIDENCE_DIR/reset.status" ] || { echo "ERROR: reset receipt already exists" >&2; exit 73; }
fi

[ "$(git -C "$ROOT" branch --show-current)" = main ] || { echo "ERROR: VPS checkout must be on main" >&2; exit 78; }
[ -z "$(git -C "$ROOT" status --porcelain=v1 --untracked-files=all)" ] || { echo "ERROR: VPS checkout is dirty" >&2; exit 86; }
[ "$(git -C "$ROOT" rev-parse HEAD)" = "$EXPECTED_SOURCE" ] || { echo "ERROR: source revision mismatch" >&2; exit 79; }
# A cold rebuild needs nothing the previous release left behind (HIS-0020
# D200). The active release is named only to bind the operator to the state
# being replaced; with no active receipt left (first reconstruction after an
# interrupted reset), residual application state is still removable.
ACTIVE="$STATE_ROOT/active-release.env"
ACTIVE_SOURCE=""
if [ "$EXPECTED_RELEASE" = none ]; then
  [ ! -f "$ACTIVE" ] || { echo "ERROR: an active release exists; name it with --expected-release" >&2; exit 79; }
else
  [ -f "$ACTIVE" ] || { echo "ERROR: active release receipt is absent; use --expected-release none" >&2; exit 69; }
  active_value() { sed -n "s/^$1=//p" "$ACTIVE" | tail -n1; }
  ACTIVE_SOURCE="$(active_value SRX_SOURCE_REVISION)"
  git -C "$ROOT" merge-base --is-ancestor "$ACTIVE_SOURCE" "$EXPECTED_SOURCE" || {
    echo "ERROR: active source is not an ancestor of the reconstruction source" >&2; exit 79;
  }
  [ "$(active_value SRX_RELEASE_TAG)" = "$EXPECTED_RELEASE" ] || { echo "ERROR: active release mismatch" >&2; exit 79; }
fi

# The previous release's manifest, distro, receipts and images are recorded as
# found (present or absent), never required. Teardown must leave every recorded
# fact unchanged; the before/after inventory comparison below is the
# fail-closed proof.
RELEASE_MANIFEST="$STATE_ROOT/releases/$EXPECTED_RELEASE/manifest.json"

application_counts() {
  local containers volumes networks
  containers="$(docker ps -aq --filter 'label=com.docker.compose.project=ozone-docker-compose' | wc -l)"
  volumes="$(docker volume ls -q --filter 'label=com.docker.compose.project=ozone-docker-compose' | wc -l)"
  networks="$(docker network ls -q --filter 'label=com.docker.compose.project=ozone-docker-compose' | wc -l)"
  printf 'containers=%s volumes=%s networks=%s' "$containers" "$volumes" "$networks"
}

build_state_inventory() {
  local builder cache_bytes
  builder=absent
  docker buildx inspect srx-his >/dev/null 2>&1 && builder=present
  cache_bytes="$(du -sb "$STATE_ROOT/cache" 2>/dev/null | awk '{print $1}' || printf 0)"
  local manifest_sha=absent
  [ -f "$RELEASE_MANIFEST" ] && manifest_sha="$(sha256sum "$RELEASE_MANIFEST" | cut -d' ' -f1)"
  printf 'release=%s\nmanifest_sha256=%s\ncache_bytes=%s\nbuilder=%s\n' \
    "$EXPECTED_RELEASE" "$manifest_sha" "$cache_bytes" "$builder"
  if [ "$builder" = present ]; then
    # The reset proves no cache record is removed. Record attributes such as
    # Size and UsageCount change without any removal (HIS-0020 D214).
    docker buildx du --builder srx-his --format json | python3 -c '
import hashlib, json, sys
records = sorted(json.loads(line)["ID"] for line in sys.stdin)
print(f"buildkit_records={len(records)}")
print(f"buildkit_inventory_sha256={hashlib.sha256(json.dumps(records).encode()).hexdigest()}")
'
  fi
  if [ -f "$RELEASE_MANIFEST" ]; then
    local name image expected actual
    while IFS='|' read -r name image expected; do
      [ -n "$name" ] || continue
      actual="$(docker image inspect --format '{{.Id}}' "$image" 2>/dev/null || true)"
      printf 'image=%s|%s|%s|image_actual=%s\n' "$name" "$image" "$expected" "${actual:-absent}"
    done < <(python3 - "$RELEASE_MANIFEST" <<'PY'
import json, pathlib, sys
manifest = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
for name, unit in sorted((manifest.get("buildUnits") or {}).items()):
    print(f'{name}|{unit["image"]}|{unit["imageId"]}')
PY
    )
  fi
  for path in \
    "$STATE_ROOT/cache" \
    "$STATE_ROOT/candidates" \
    "$STATE_ROOT/releases/$EXPECTED_RELEASE" \
    "$STATE_ROOT/runtime-distros/$EXPECTED_RELEASE" \
    "$BUILD_WORKTREES" \
    "$ROOT/.m2-distro-repo"; do
    if [ -e "$path" ]; then
      stat -c 'protected=%n|type=%F|mode=%a' "$path"
    else
      printf 'protected=%s|absent\n' "$path"
    fi
  done
}

OPENBAO_VOLUMES=(srx-his-secrets_openbao-data srx-his-secrets_openbao-audit)
OPENBAO_CUSTODY=(openbao-static-seal.key openbao-approle-secret-id openbao-role-id)
OPENBAO_UNIT=/etc/systemd/system/srx-his-openbao.service

secret_state_inventory() {
  local volume name
  for volume in "${OPENBAO_VOLUMES[@]}"; do
    docker volume inspect --format 'secret_volume={{.Name}}|created={{.CreatedAt}}|role={{index .Labels "org.srx-his.data-role"}}' \
      "$volume" 2>/dev/null || printf 'secret_volume=%s|absent\n' "$volume"
  done
  docker image inspect --format 'secret_image={{index .RepoTags 0}}|id={{.Id}}' srx-his/openbao:2.6.1 \
    2>/dev/null || printf 'secret_image=srx-his/openbao:2.6.1|absent\n'
  for name in "${OPENBAO_CUSTODY[@]}"; do
    stat -c 'secret_custody=%n|mode=%a|size=%s' "/opt/srx-his-secrets-state/$name" \
      2>/dev/null || printf 'secret_custody=%s|absent\n' "$name"
  done
  [ -e "$OPENBAO_UNIT" ] && printf 'secret_boot_unit=present\n' || printf 'secret_boot_unit=absent\n'
}

if [ "$CHECK_ONLY" = true ]; then
  printf 'LIVE_GOLDEN_RESET_CHECK=PASS source=%s release=%s %s build_state=recorded\n' \
    "$EXPECTED_SOURCE" "$EXPECTED_RELEASE" "$(application_counts)"
  build_state_inventory
  secret_state_inventory
  exit 0
fi

mkdir -p "$STATE_ROOT" "$EVIDENCE_DIR"
exec 8>"$STATE_ROOT/golden-live-reset.lock"
flock -n 8 || { echo "ERROR: another golden live reset owns the lock" >&2; exit 75; }
exec 9>"$STATE_ROOT/build.lock"
flock -n 9 || { echo "ERROR: an SRX HIS build is active" >&2; exit 75; }
SECRETS_STATE="${SRX_SECRETS_STATE_ROOT:-/opt/srx-his-secrets-state}"
[ "$SECRETS_STATE" = /opt/srx-his-secrets-state ] || {
  echo "ERROR: unexpected secret state root: $SECRETS_STATE" >&2
  exit 78
}
mkdir -p "$SECRETS_STATE"
exec 7>"$SECRETS_STATE/lifecycle.lock"
flock -n 7 || { echo "ERROR: another deployment or secret lifecycle operation is active" >&2; exit 75; }
export SRX_SECRET_LIFECYCLE_LOCK_HELD=1

build_state_inventory >"$EVIDENCE_DIR/pre-reset-build-state.txt"
secret_state_inventory >"$EVIDENCE_DIR/pre-reset-secret-state.txt"

# Preserve only non-secret metadata proving the external inputs and active
# manifest existed immediately before teardown. The operator has explicitly
# accepted that application data has no rollback through this command.
{
  printf 'active_source=%s\nreconstruction_source=%s\nrelease=%s\n' \
    "$ACTIVE_SOURCE" "$EXPECTED_SOURCE" "$EXPECTED_RELEASE"
  if docker volume inspect srx-his-secrets_openbao-data >/dev/null 2>&1; then
    docker volume inspect --format 'secret_volume={{.Name}} role={{index .Labels "org.srx-his.data-role"}}' \
      srx-his-secrets_openbao-data
  fi
  for file in sekmet-origin.crt sekmet-origin.key; do
    [ -f "$ROOT/deploy/tls/$file" ] && stat -c "tls_file=$file mode=%a size=%s" "$ROOT/deploy/tls/$file"
  done
  if [ -f "$ROOT/deploy/tls/sekmet-origin.crt" ]; then
    openssl x509 -in "$ROOT/deploy/tls/sekmet-origin.crt" -noout \
      -fingerprint -sha256 -dates -ext subjectAltName
    openssl x509 -in "$ROOT/deploy/tls/sekmet-origin.crt" -pubkey -noout \
      | sha256sum | sed 's/^/tls_cert_pubkey_sha256=/'
  fi
  if [ -f "$ROOT/deploy/tls/sekmet-origin.key" ]; then
    openssl pkey -in "$ROOT/deploy/tls/sekmet-origin.key" -pubout 2>/dev/null \
      | sha256sum | sed 's/^/tls_key_pubkey_sha256=/'
  fi
} >"$EVIDENCE_DIR/preserved-inputs.txt"
if ! bash "$ROOT/deploy/srx-compose.sh" release-status --json \
    >"$EVIDENCE_DIR/pre-reset-release-status.json"; then
  echo "PRE_RESET_RELEASE_STATUS=STALE active_source=$ACTIVE_SOURCE reconstruction_source=$EXPECTED_SOURCE" \
    >"$EVIDENCE_DIR/pre-reset-stale.status"
fi

export SRX_GOLDEN_LIVE_RESET_CONFIRM="$CONFIRM"
export SRX_ACCEPT_NO_DATA_ROLLBACK=true
bash "$ROOT/deploy/srx-compose.sh" down -v --remove-orphans

# Compose only sees resources in the current file set. Remove residual objects
# solely when their exact Compose project label proves ownership.
PROJECT=ozone-docker-compose
mapfile -t residual_containers < <(
  docker ps -aq --filter "label=com.docker.compose.project=$PROJECT" | LC_ALL=C sort -u
)
for container in "${residual_containers[@]}"; do
  actual="$(docker container inspect --format '{{ index .Config.Labels "com.docker.compose.project" }}' "$container")"
  [ "$actual" = "$PROJECT" ] || { echo "ERROR: refusing residual container $container with project $actual" >&2; exit 78; }
  docker container rm -f -- "$container" >/dev/null
done

mapfile -t residual_volumes < <(
  docker volume ls -q --filter "label=com.docker.compose.project=$PROJECT" | LC_ALL=C sort -u
)
for volume in "${residual_volumes[@]}"; do
  actual="$(docker volume inspect --format '{{ index .Labels "com.docker.compose.project" }}' "$volume")"
  [ "$actual" = "$PROJECT" ] || { echo "ERROR: refusing residual volume $volume with project $actual" >&2; exit 78; }
  docker volume rm -- "$volume" >/dev/null
done

mapfile -t residual_networks < <(
  docker network ls -q --filter "label=com.docker.compose.project=$PROJECT" | LC_ALL=C sort -u
)
for network in "${residual_networks[@]}"; do
  actual="$(docker network inspect --format '{{ index .Labels "com.docker.compose.project" }}' "$network")"
  [ "$actual" = "$PROJECT" ] || { echo "ERROR: refusing residual network $network with project $actual" >&2; exit 78; }
  docker network rm -- "$network" >/dev/null
done

if docker ps -aq --filter "label=com.docker.compose.project=$PROJECT" | grep -q . \
  || docker volume ls -q --filter "label=com.docker.compose.project=$PROJECT" | grep -q . \
  || docker network ls -q --filter "label=com.docker.compose.project=$PROJECT" | grep -q .; then
  echo "ERROR: live Compose project resources remain after bounded cleanup" >&2
  exit 1
fi

for target in "$ROOT/ozone/ozone-docker-compose/restic_data"; do
  [ -e "$target" ] || continue
  case "$target" in
    "$ROOT/ozone/ozone-docker-compose/restic_data") ;;
    *) echo "ERROR: refusing unsafe reset target: $target" >&2; exit 78 ;;
  esac
  find "$target" -xdev -depth -delete
done

for target in \
  "$STATE_ROOT/active-release.env" \
  "$STATE_ROOT/live-stack.json" \
  "$STATE_ROOT/receipt.key" \
  "$STATE_ROOT/reconciliation"; do
  [ -e "$target" ] || continue
  case "$target" in
    /opt/srx-his-state/active-release.env|\
    /opt/srx-his-state/live-stack.json|\
    /opt/srx-his-state/receipt.key|\
    /opt/srx-his-state/reconciliation) ;;
    *) echo "ERROR: refusing unsafe application-state target: $target" >&2; exit 78 ;;
  esac
  find "$target" -xdev -depth -delete
done

bash "$ROOT/tools/verify-empty-secret-bootstrap.sh"

# OpenBao is tracked setup state (HIS-0020 D216): remove it after the
# application teardown, which still needed its materialization, so the next
# build proves the exact restore from deploy/secrets/setup-state.
systemctl disable --now srx-his-openbao.service >/dev/null 2>&1 || true
rm -f -- "$OPENBAO_UNIT"
systemctl daemon-reload
docker compose --project-name srx-his-secrets \
  --file "$ROOT/deploy/secrets/docker-compose.yml" down --volumes --remove-orphans
for name in "${OPENBAO_CUSTODY[@]}"; do
  rm -f -- "$SECRETS_STATE/$name"
done
rm -f -- /run/srx-his/secrets/application.env
build_state_inventory >"$EVIDENCE_DIR/post-reset-build-state.txt"
secret_state_inventory >"$EVIDENCE_DIR/post-reset-secret-state.txt"
cmp "$EVIDENCE_DIR/pre-reset-build-state.txt" "$EVIDENCE_DIR/post-reset-build-state.txt" || {
  echo "ERROR: protected build state changed during application reset" >&2
  exit 1
}
if grep -Eq '^secret_(volume|custody)=[^|]*\|(created|mode)=|^secret_boot_unit=present' \
    "$EVIDENCE_DIR/post-reset-secret-state.txt"; then
  echo "ERROR: OpenBao setup state remains after the reset" >&2
  exit 1
fi
printf 'LIVE_GOLDEN_RESET=PASS active_source=%s reconstruction_source=%s release=%s %s mode=application-and-secret-state build_state=preserved secret_state=removed\n' \
  "$ACTIVE_SOURCE" "$EXPECTED_SOURCE" "$EXPECTED_RELEASE" "$(application_counts)" \
  | tee "$EVIDENCE_DIR/reset.status"
