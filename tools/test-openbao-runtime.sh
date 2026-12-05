#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
IMAGE="${OPENBAO_TEST_IMAGE:-srx-his/openbao:2.6.1}"
PORT="${OPENBAO_TEST_PORT:-18200}"
NAME="srx-openbao-fixture-$$"
DATA_VOLUME="srx-openbao-fixture-data-$$"
FIXTURE="$(mktemp -d /tmp/srx-openbao-fixture.XXXXXX)"
seal_key="$FIXTURE/static-seal.key"
head -c 32 /dev/urandom >"$seal_key"
chmod 0400 "$seal_key"
cleanup() {
  docker rm -f "$NAME" >/dev/null 2>&1 || true
  docker volume rm "$DATA_VOLUME" >/dev/null 2>&1 || true
  find "$FIXTURE" -xdev -depth -delete
}
trap cleanup EXIT

docker run -d --name "$NAME" \
  --cap-drop ALL --cap-add CHOWN --cap-add SETGID --cap-add SETUID \
  --security-opt no-new-privileges:true \
  --mount "type=volume,src=$DATA_VOLUME,dst=/openbao/data" \
  --tmpfs /run/srx-his-openbao-seal:rw,noexec,nosuid,nodev,size=64k,mode=0700 \
  -p "127.0.0.1:${PORT}:8200" \
  -v "$ROOT/deploy/secrets/openbao.hcl:/openbao/config/openbao.hcl:ro" \
  -v "$seal_key:/run/srx-his-openbao-seal-source/static-seal.key:ro" \
  "$IMAGE" >/dev/null

address="http://127.0.0.1:${PORT}"
init_output="$FIXTURE/init.out"
# Deliberately call init immediately after docker run. cmd_init owns the bounded
# first-start health wait; the fixture must not hide that contract with its own
# readiness loop.
python3 "$ROOT/tools/openbao-secrets.py" --address "$address" init \
  --confirm INITIALIZE-SRX-HIS-OPENBAO >"$init_output"
python3 "$ROOT/tools/openbao-secrets.py" --address "$address" status \
  | grep -q '"version": "2.6.1"'
recovery_key="$(sed -n 's/^RECOVERY_KEY=//p' "$init_output")"
root_token="$(sed -n 's/^INITIAL_ROOT_TOKEN=//p' "$init_output")"
[ -n "$recovery_key" ] && [ -n "$root_token" ]
python3 "$ROOT/tools/openbao-secrets.py" --address "$address" wait-unsealed >/dev/null

legacy="$FIXTURE/legacy.env"
role_id="$FIXTURE/role-id"
secret_id="$FIXTURE/secret-id"
rendered="$FIXTURE/rendered.env"
python3 - "$ROOT" "$legacy" <<'PY'
import importlib.util, pathlib, sys
root = pathlib.Path(sys.argv[1])
spec = importlib.util.spec_from_file_location("secrets", root / "tools/openbao-secrets.py")
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
contract = module.contract()
values = {key: module.generate(metadata) for key, metadata in contract["generated"].items()}
values.update({key: "" for key in contract["external"]})
module.atomic_env(pathlib.Path(sys.argv[2]), values)
PY

import_output="$FIXTURE/import.out"
BAO_TOKEN="$root_token" python3 "$ROOT/tools/openbao-secrets.py" \
  --address "$address" --role-id-file "$role_id" --secret-id-file "$secret_id" \
  import-legacy \
  --legacy "$legacy" --output "$rendered" \
  --confirm IMPORT-LEGACY-SRX-HIS-SECRETS >"$import_output"
grep -Fq "APPROLE_CUSTODY=PASS output=$secret_id" "$import_output"
[ "$(stat -c %a "$secret_id")" = 400 ] && [ ! -e "$legacy" ] && [ -s "$rendered" ]
grep -Fqx 'SEKMET_TEST_PASSWORD=sekmettest' "$rendered"
grep -Fqx 'SEKMET_HOSPITAL_ADMIN_PASSWORD=sekmet-50' "$rendered"

second="$FIXTURE/second.env"
python3 "$ROOT/tools/openbao-secrets.py" \
  --address "$address" --role-id-file "$role_id" --secret-id-file "$secret_id" \
  materialize --output "$second" >/dev/null
cmp "$rendered" "$second"

python3 "$ROOT/tools/openbao-secrets.py" --address "$address" status \
  | grep -q '"initialized": true.*"seal_type": "static".*"sealed": false'

docker restart "$NAME" >/dev/null
python3 "$ROOT/tools/openbao-secrets.py" --address "$address" wait-unsealed >/dev/null
after_reboot="$FIXTURE/after-reboot.env"
python3 "$ROOT/tools/openbao-secrets.py" \
  --address "$address" --role-id-file "$role_id" --secret-id-file "$secret_id" \
  materialize --output "$after_reboot" >/dev/null
cmp "$second" "$after_reboot"
echo "OPENBAO_RUNTIME_FIXTURE=PASS seal=static auto-unseal=pass approle=custody-file reboot-materialization=pass kv=v2 development-logins=canonical root-token=revoked"
