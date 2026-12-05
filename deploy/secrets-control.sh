#!/usr/bin/env bash
# OpenBao control-plane owner. Invoke only through deploy/srx-compose.sh secrets.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SECRETS_STATE="${SRX_SECRETS_STATE_ROOT:-/opt/srx-his-secrets-state}"
STATIC_SEAL_KEY="$SECRETS_STATE/openbao-static-seal.key"
APPROLE_SECRET_ID="$SECRETS_STATE/openbao-approle-secret-id"
ROLE_ID_FILE="$SECRETS_STATE/openbao-role-id"
OPENBAO_VOLUME=srx-his-secrets_openbao-data
OPENBAO_AUDIT_VOLUME=srx-his-secrets_openbao-audit
SETUP_STATE="$REPO_ROOT/deploy/secrets/setup-state"
OPENBAO_IMAGE=srx-his/openbao:2.6.1
if [ -z "${SRX_SOURCE_REVISION:-}" ]; then
  SRX_SOURCE_REVISION="$(
    git -c "safe.directory=$REPO_ROOT" -C "$REPO_ROOT" rev-parse HEAD
  )" || {
    echo "ERROR: cannot resolve exact OpenBao source revision" >&2
    exit 78
  }
fi
[[ "$SRX_SOURCE_REVISION" =~ ^[0-9a-f]{40}$ ]] || {
  echo "ERROR: invalid OpenBao source revision: $SRX_SOURCE_REVISION" >&2
  exit 78
}
export SRX_SOURCE_REVISION
COMPOSE=(docker compose --project-name srx-his-secrets \
  --file "$REPO_ROOT/deploy/secrets/docker-compose.yml")

build_openbao_image() {
  local builder build_state lock_fd
  build_state="${SRX_STATE_ROOT:-/opt/srx-his-state}"
  mkdir -p "$build_state"
  exec {lock_fd}>"$build_state/build.lock"
  flock "$lock_fd"
  builder="$(SRX_STATE_ROOT="$build_state" \
    bash "$REPO_ROOT/tools/ensure-buildkit-builder.sh" "$REPO_ROOT")"
  echo "OPENBAO_BUILDER=$builder"
  BUILDX_BUILDER="$builder" "${COMPOSE[@]}" build --pull=false openbao
  flock -u "$lock_fd"
  exec {lock_fd}>&-
}

validate_custody_file() {
  local path="$1" expected_size="${2:-}"
  [ -f "$path" ] && [ ! -L "$path" ] || {
    echo "ERROR: OpenBao custody file is absent or not regular: $path" >&2
    return 78
  }
  [ "$(stat -c '%U:%a' "$path")" = root:400 ] || {
    echo "ERROR: OpenBao custody file must be root-owned mode 0400: $path" >&2
    return 78
  }
  if [ -n "$expected_size" ] && [ "$(stat -c %s "$path")" != "$expected_size" ]; then
    echo "ERROR: OpenBao custody file has invalid size: $path" >&2
    return 78
  fi
}

# Cold tar of one stopped OpenBao volume; the archive is readable only by root.
archive_volume() {
  local volume="$1" target_dir="$2" name="$3"
  docker volume inspect "$volume" >/dev/null 2>&1 || {
    echo "ERROR: OpenBao volume is absent: $volume" >&2
    return 78
  }
  docker run --rm --network none --read-only --cap-drop ALL \
    --cap-add DAC_READ_SEARCH --user 0:0 \
    --entrypoint /bin/sh \
    --volume "$volume:/source:ro" \
    --volume "$target_dir:/backup" \
    "$OPENBAO_IMAGE" -c \
    'umask 077; cd /source; tar -czf "/backup/$1" .' sh "$name"
  [ -s "$target_dir/$name" ] || {
    echo "ERROR: OpenBao volume archive is empty: $target_dir/$name" >&2
    return 78
  }
  tar -tzf "$target_dir/$name" >/dev/null
  chmod 0400 "$target_dir/$name"
}

# Extract one tracked archive into a freshly created, empty OpenBao volume.
restore_volume() {
  local volume="$1" archive="$2"
  [ -z "$(docker run --rm --network none --entrypoint /bin/sh --volume "$volume:/target" \
    "$OPENBAO_IMAGE" -c 'ls -A /target')" ] || {
    echo "ERROR: refusing to restore into a non-empty OpenBao volume: $volume" >&2
    return 78
  }
  docker run --rm --network none --cap-drop ALL \
    --cap-add CHOWN --cap-add DAC_OVERRIDE --cap-add FOWNER --user 0:0 \
    --entrypoint /bin/sh \
    --volume "$volume:/target" \
    --volume "$SETUP_STATE:/setup:ro" \
    "$OPENBAO_IMAGE" -c 'cd /target && tar -xzpf "/setup/$1"' sh "$archive"
}

# Place one tracked custody file, or prove the present one is identical.
install_custody() {
  local source="$1" target="$2" mode="$3"
  if [ -e "$target" ]; then
    cmp -s "$source" "$target" || {
      echo "ERROR: $target differs from the tracked OpenBao setup state" >&2
      return 78
    }
    return 0
  fi
  install -m "$mode" -o root -g root "$source" "$target"
}

# OpenBao precedes every build and deploy-release. On a fresh host without an
# offline setup-state capture, secrets ensure bootstraps fresh local custody
# and secrets; when an optional offline capture manifest is present, it
# restores/verifies that exact match.
export SRX_SECRETS_STATE_ROOT="$SECRETS_STATE"

resolve_demo_mode() {
  local demo_mode="${DEMO:-}" env_file val
  if [ -z "$demo_mode" ]; then
    for env_file in "$REPO_ROOT/deploy/golden.env" "${SRX_PRIMARY_ROOT:-$REPO_ROOT}/deploy/site.env"; do
      [ -f "$env_file" ] || continue
      val="$(sed -n 's/^DEMO=//p' "$env_file" | tail -n1)"
      [ -z "$val" ] || demo_mode="$val"
    done
  fi
  printf '%s' "${demo_mode:-true}" | tr -d '\r' | tr -d '[:space:]'
}

# Fresh-host OpenBao bootstrap: generates a brand-new 32-byte static seal key,
# initializes OpenBao, generates all declared KV v2 deployment secrets and
# AppRole custody under $SECRETS_STATE, revokes the initial root token, and
# materializes application.env. Idempotent when custody already exists.
bootstrap_fresh_openbao() {
  local demo_mode
  demo_mode="$(resolve_demo_mode)"
  install -d -m 0700 -o root -g root "$SECRETS_STATE"
  if [ ! -f "$STATIC_SEAL_KEY" ]; then
    (umask 0377; head -c 32 /dev/urandom > "$STATIC_SEAL_KEY")
    chown root:root "$STATIC_SEAL_KEY"
    chmod 0400 "$STATIC_SEAL_KEY"
  fi
  docker image inspect "$OPENBAO_IMAGE" >/dev/null 2>&1 || build_openbao_image
  "${COMPOSE[@]}" up -d --pull never openbao
  DEMO="$demo_mode" python3 "$REPO_ROOT/tools/openbao-secrets.py" bootstrap-fresh \
    --confirm BOOTSTRAP-FRESH-SRX-HIS-OPENBAO \
    --demo "$demo_mode" \
    --recovery-key-file "$SECRETS_STATE/openbao-recovery.key"
  echo "OPENBAO_SETUP_STATE=BOOTSTRAPPED"
}

ensure_setup_state() {
  local manifest="$SETUP_STATE/manifest.json" mode demo_mode
  if [ ! -f "$manifest" ]; then
    if docker volume inspect "$OPENBAO_VOLUME" >/dev/null 2>&1 && [ -f "$STATIC_SEAL_KEY" ] && [ -f "$APPROLE_SECRET_ID" ]; then
      demo_mode="$(resolve_demo_mode)"
      docker image inspect "$OPENBAO_IMAGE" >/dev/null 2>&1 || build_openbao_image
      "${COMPOSE[@]}" up -d --pull never openbao
      python3 "$REPO_ROOT/tools/openbao-secrets.py" wait-unsealed
      DEMO="$demo_mode" python3 "$REPO_ROOT/tools/openbao-secrets.py" extend-generated --demo "$demo_mode"
      echo "OPENBAO_SETUP_STATE=VERIFIED"
      return 0
    fi
    bootstrap_fresh_openbao
    return 0
  fi
  python3 "$REPO_ROOT/tools/openbao-secrets.py" verify-setup-files --manifest "$manifest"
  install -d -m 0700 -o root -g root "$SECRETS_STATE"
  if docker volume inspect "$OPENBAO_VOLUME" >/dev/null 2>&1; then
    mode=VERIFIED
  else
    mode=RESTORED
    if docker volume inspect "$OPENBAO_AUDIT_VOLUME" >/dev/null 2>&1; then
      echo "ERROR: OpenBao audit volume exists without its data volume" >&2
      return 78
    fi
  fi
  install_custody "$SETUP_STATE/openbao-static-seal.key" "$STATIC_SEAL_KEY" 0400
  install_custody "$SETUP_STATE/openbao-approle-secret-id" "$APPROLE_SECRET_ID" 0400
  install_custody "$SETUP_STATE/openbao-role-id" "$ROLE_ID_FILE" 0644
  docker image inspect "$OPENBAO_IMAGE" >/dev/null 2>&1 || build_openbao_image
  if [ "$mode" = RESTORED ]; then
    "${COMPOSE[@]}" create openbao
    restore_volume "$OPENBAO_VOLUME" openbao-data.tar.gz
    restore_volume "$OPENBAO_AUDIT_VOLUME" openbao-audit.tar.gz
  fi
  "${COMPOSE[@]}" up -d --pull never openbao
  python3 "$REPO_ROOT/tools/openbao-secrets.py" verify-setup-state --manifest "$manifest"
  echo "OPENBAO_SETUP_STATE=$mode"
}

# Capture the running OpenBao state to an offline directory outside Git. The
# service stops only for the cold volume copies and is restarted on any exit.
capture_setup_state() {
  local output="$1"
  case "$output" in
    /*) ;;
    *) echo "ERROR: capture output must be an absolute path" >&2; return 2 ;;
  esac
  case "$output/" in
    "$REPO_ROOT"/*) echo "ERROR: capture output must be outside the repository checkout" >&2; return 2 ;;
  esac
  [ ! -e "$output" ] || { echo "ERROR: capture output already exists: $output" >&2; return 2; }
  validate_custody_file "$STATIC_SEAL_KEY" 32
  validate_custody_file "$APPROLE_SECRET_ID"
  [ -f "$ROLE_ID_FILE" ] || { echo "ERROR: OpenBao role ID is absent: $ROLE_ID_FILE" >&2; return 78; }
  install -d -m 0700 -o root -g root "$output"
  python3 "$REPO_ROOT/tools/openbao-secrets.py" document-digest >"$output/.document-before.json"
  trap '"${COMPOSE[@]}" up -d --pull never openbao >/dev/null 2>&1 || true' EXIT
  "${COMPOSE[@]}" stop openbao
  archive_volume "$OPENBAO_VOLUME" "$output" openbao-data.tar.gz
  archive_volume "$OPENBAO_AUDIT_VOLUME" "$output" openbao-audit.tar.gz
  install -m 0400 -o root -g root "$STATIC_SEAL_KEY" "$output/openbao-static-seal.key"
  install -m 0400 -o root -g root "$APPROLE_SECRET_ID" "$output/openbao-approle-secret-id"
  install -m 0444 -o root -g root "$ROLE_ID_FILE" "$output/openbao-role-id"
  "${COMPOSE[@]}" up -d --pull never openbao
  trap - EXIT
  python3 "$REPO_ROOT/tools/openbao-secrets.py" wait-unsealed
  python3 "$REPO_ROOT/tools/openbao-secrets.py" document-digest >"$output/.document-after.json"
  cmp -s "$output/.document-before.json" "$output/.document-after.json" || {
    echo "ERROR: the OpenBao document changed during capture" >&2
    return 78
  }
  python3 "$REPO_ROOT/tools/openbao-secrets.py" capture-manifest --dir "$output" \
    --document "$output/.document-after.json" --source "$SRX_SOURCE_REVISION"
  rm -f "$output/.document-before.json" "$output/.document-after.json"
  echo "OPENBAO_SETUP_CAPTURE=PASS output=$output"
}
command="${1:-}"
shift || true

case "$command" in
  import-legacy|enable-auto-boot|rotate)
    echo "ERROR: secrets $command is historical; OpenBao is managed automatically by secrets ensure" >&2
    exit 2
    ;;
esac

case "$command" in
  init|extend-generated|boot|ensure|capture-setup-state|verify-setup-state)
    install -d -m 0700 "$SECRETS_STATE"
    exec 9>"$SECRETS_STATE/lifecycle.lock"
    flock -n 9 || { echo "ERROR: another deployment or secret lifecycle operation is active" >&2; exit 75; }
    ;;
esac

case "$command" in
  status)
    [ "$#" -eq 0 ] || { echo "usage: srx-compose.sh secrets status" >&2; exit 2; }
    exec python3 "$REPO_ROOT/tools/openbao-secrets.py" status
    ;;
  build-check)
    [ "$#" -eq 0 ] || { echo "usage: srx-compose.sh secrets build-check" >&2; exit 2; }
    build_openbao_image
    docker image inspect srx-his/openbao:2.6.1 >/dev/null
    echo "OPENBAO_SOURCE_BUILD=PASS image=srx-his/openbao:2.6.1 source=$SRX_SOURCE_REVISION"
    ;;
  init)
    [ "$#" -eq 0 ] || { echo "usage: srx-compose.sh secrets init" >&2; exit 2; }
    bootstrap_fresh_openbao
    ;;
  boot)
    [ "$#" -eq 0 ] || { echo "usage: srx-compose.sh secrets boot" >&2; exit 2; }
    validate_custody_file "$STATIC_SEAL_KEY" 32
    validate_custody_file "$APPROLE_SECRET_ID"
    "${COMPOSE[@]}" up -d --pull never openbao
    if [ -f "$SETUP_STATE/manifest.json" ]; then
      exec python3 "$REPO_ROOT/tools/openbao-secrets.py" verify-setup-state
    fi
    python3 "$REPO_ROOT/tools/openbao-secrets.py" wait-unsealed
    exec python3 "$REPO_ROOT/tools/openbao-secrets.py" materialize
    ;;
  ensure)
    [ "$#" -eq 0 ] || { echo "usage: srx-compose.sh secrets ensure" >&2; exit 2; }
    ensure_setup_state
    # The boot owner takes the lifecycle lock itself; release ours first.
    exec 9>&-
    exec bash "$REPO_ROOT/tools/install-srx-openbao-boot.sh" "$REPO_ROOT"
    ;;
  extend-generated)
    demo_mode="$(resolve_demo_mode)"
    exec env DEMO="$demo_mode" python3 "$REPO_ROOT/tools/openbao-secrets.py" "$command" --demo "$demo_mode" "$@"
    ;;
  materialize)
    exec python3 "$REPO_ROOT/tools/openbao-secrets.py" "$command" "$@"
    ;;
  capture-setup-state)
    [ "$#" -eq 2 ] && [ "$1" = --output ] || {
      echo "usage: srx-compose.sh secrets capture-setup-state --output <absolute-dir>" >&2
      exit 2
    }
    capture_setup_state "$2"
    ;;
  verify-setup-state)
    exec python3 "$REPO_ROOT/tools/openbao-secrets.py" verify-setup-state "$@"
    ;;
  *)
    echo "usage: srx-compose.sh secrets {status|build-check|init|ensure|boot|materialize|extend-generated|capture-setup-state|verify-setup-state}" >&2
    exit 2
    ;;
esac
