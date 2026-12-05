#!/usr/bin/env bash
# Re-run warm-volume and generated-config reconciliation before D20 activation.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
COMPOSE=(bash deploy/srx-compose.sh)
HELPERS=(env-substitution keycloak-db-reconcile eip-db-reconcile analytics-db-reconcile)
: "${ENABLE_ORTHANC:=true}"
for feature in ENABLE_ORTHANC; do
  case "${!feature}" in true|false) ;; *) echo "$feature must be true or false" >&2; exit 2;; esac
done
STATE_ROOT="${SRX_STATE_ROOT:-/opt/srx-his-state}"
RECEIPT_ROOT="$STATE_ROOT/reconciliation"
RECEIPT="$RECEIPT_ROOT/d20-state.hmac"
RECEIPT_KEY="$STATE_ROOT/receipt.key"

mkdir -p "$RECEIPT_ROOT"
if [ ! -f "$RECEIPT_KEY" ]; then
  umask 077
  head -c 32 /dev/urandom > "$RECEIPT_KEY"
fi
chmod 600 "$RECEIPT_KEY"

# The receipt includes source-owned helper definitions, deployment environment
# and the active release manifest. It is HMACed with a VPS-only key so neither
# generated credentials nor low-entropy passwords are exposed by the receipt.
input_receipt="$(python3 - "$ROOT" "$RECEIPT_KEY" "$STATE_ROOT/live-stack.json" "$ENABLE_ORTHANC" <<'PY'
import hashlib, hmac, json, os, pathlib, subprocess, sys
root, key_path, live_path = map(pathlib.Path, sys.argv[1:4])
enable_orthanc = sys.argv[4]
paths = [
    "deploy/compose/docker-compose-d20.yml",
    "deploy/compose/docker-compose-analytics.yml",
    "deploy/env-substitution",
    "deploy/keycloak-db-reconcile.sh",
    "deploy/eip-mysql-reconcile.sh",
    "deploy/analytics-postgres-reconcile.sh",
    "deploy/golden.env",
]
tracked = subprocess.check_output(
    ["git", "ls-files", "-s", "--", *paths], cwd=root
)
payload = bytearray(tracked)
for cfg_root in (os.environ.get("SRX_HOST_CONFIG_ROOT"), os.environ.get("SRX_PRIMARY_ROOT"), str(root)):
    if not cfg_root:
        continue
    site_env = pathlib.Path(cfg_root) / "deploy/site.env"
    if site_env.is_file():
        payload.extend(b"\0deploy/site.env\0" + site_env.read_bytes())
        break
for name, value in (("ENABLE_ORTHANC", enable_orthanc),):
    payload.extend(b"\0" + name.encode() + b"\0" + value.encode())
environment = pathlib.Path(os.environ.get("SRX_LOCAL_ENV_FILE", "/run/srx-his/secrets/application.env"))
if environment.exists():
    payload.extend(b"\0.openbao-materialization\0" + environment.read_bytes())
if live_path.exists():
    live = json.loads(live_path.read_text(encoding="utf-8"))
    manifest = json.loads(pathlib.Path(live["manifestPath"]).read_text(encoding="utf-8"))
    relevant = {
        name: manifest["buildUnits"][name]["imageId"]
        for name in ("env-substitution", "keycloak", "eip-client", "analytics")
    }
    payload.extend(b"\0release-inputs\0" + json.dumps(relevant, sort_keys=True).encode())
print(hmac.new(key_path.read_bytes(), payload, hashlib.sha256).hexdigest())
PY
)"

if [ "${SRX_RECONCILE_FORCE:-0}" != 1 ] && [ -f "$RECEIPT" ] \
    && [ "$(cat "$RECEIPT")" = "$input_receipt" ]; then
  helpers_complete=true
  for service in "${HELPERS[@]}"; do
    cid="$("${COMPOSE[@]}" ps -a -q "$service" | tail -n1)"
    if [ -z "$cid" ] || [ "$(docker inspect -f '{{.State.Status}}:{{.State.ExitCode}}' "$cid")" != "exited:0" ]; then
      helpers_complete=false
      break
    fi
  done
  if [ "$helpers_complete" = true ]; then
    echo "D20_RECONCILE=SKIP reason=input-receipt-unchanged helpers=${HELPERS[*]}"
    exit 0
  fi
fi

# Preserve each helper's declared healthy database dependency. This is
# required on an empty state root, where PostgreSQL and MariaDB do not exist
# yet; bypassing dependencies makes the helpers fail before reconciliation.
"${COMPOSE[@]}" up -d --pull never --force-recreate "${HELPERS[@]}"

deadline=$((SECONDS + 120))
while :; do
  pending=0
  for service in "${HELPERS[@]}"; do
    cid="$("${COMPOSE[@]}" ps -a -q "$service" | tail -n1)"
    [ -n "$cid" ] || {
      echo "D20_RECONCILE=FAIL service=$service reason=no-container" >&2
      exit 1
    }
    read -r state exit_code < <(docker inspect -f '{{.State.Status}} {{.State.ExitCode}}' "$cid")
    case "$state" in
      exited)
        [ "$exit_code" = 0 ] || {
          echo "D20_RECONCILE=FAIL service=$service exit=$exit_code" >&2
          "${COMPOSE[@]}" logs --tail 80 "$service" >&2 || true
          exit 1
        }
        ;;
      created|running|restarting)
        pending=1
        ;;
      *)
        echo "D20_RECONCILE=FAIL service=$service state=$state" >&2
        exit 1
        ;;
    esac
  done
  [ "$pending" = 0 ] && break
  [ "$SECONDS" -lt "$deadline" ] || {
    echo "D20_RECONCILE=FAIL reason=timeout" >&2
    exit 1
  }
  sleep 2
done

receipt_tmp="$RECEIPT.tmp.$$"
printf '%s\n' "$input_receipt" > "$receipt_tmp"
mv "$receipt_tmp" "$RECEIPT"
echo "D20_RECONCILE=PASS helpers=${HELPERS[*]}"
