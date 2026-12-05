#!/usr/bin/env bash
# Optional, stateful C6 verifier for an already active exact HIS-0018 release.
# This is deliberately outside the build/deployment lifecycle. Both phases run
# and report before the aggregate command returns a failure.
set -u

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STATE_ROOT="${SRX_STATE_ROOT:-/opt/srx-his-state}"
BUILD_WORKTREES="${SRX_BUILD_WORKTREES:-/opt/srx-his-build-worktrees}"
EXPECTED_SOURCE=""
EXPECTED_RELEASE=""

usage() {
  echo "usage: $0 --expected-source <sha> --expected-release <release-id>" >&2
}

while (($#)); do
  case "$1" in
    --expected-source) EXPECTED_SOURCE="${2:-}"; shift 2 ;;
    --expected-release) EXPECTED_RELEASE="${2:-}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) usage; exit 2 ;;
  esac
done

[ -f "$ROOT/deploy/srx-compose.sh" ] || {
  echo "ERROR: Odoo authority equivalence verification requires a valid repository checkout" >&2
  exit 78
}
[ -n "$EXPECTED_SOURCE" ] && [ -n "$EXPECTED_RELEASE" ] || {
  echo "ERROR: expected source and release are required" >&2
  exit 78
}
[ "$(git -C "$ROOT" branch --show-current)" = main ] || {
  echo "ERROR: VPS checkout must be main" >&2
  exit 78
}
[ -z "$(git -C "$ROOT" status --porcelain=v1 --untracked-files=all)" ] || {
  echo "ERROR: VPS checkout is dirty" >&2
  exit 86
}
primary_source="$(git -C "$ROOT" rev-parse HEAD)"

ACTIVE="$STATE_ROOT/active-release.env"
[ -f "$ACTIVE" ] || {
  echo "ERROR: active release receipt is absent" >&2
  exit 69
}
active_value() { sed -n "s/^$1=//p" "$ACTIVE" | tail -n1; }
[ "$(active_value SRX_SOURCE_REVISION)" = "$EXPECTED_SOURCE" ] || {
  echo "ERROR: active source does not match expected source" >&2
  exit 79
}
[ "$(active_value SRX_RELEASE_TAG)" = "$EXPECTED_RELEASE" ] || {
  echo "ERROR: active release does not match expected release" >&2
  exit 79
}

# A successful release build retains its exact detached source in the one
# managed build snapshot. The primary checkout is allowed to fast-forward
# after readiness, so it is an operational root but not necessarily the
# release's source root when this optional verifier runs later.
SOURCE_ROOT="$ROOT"
if [ "$primary_source" != "$EXPECTED_SOURCE" ]; then
  SOURCE_ROOT="$BUILD_WORKTREES/.snapshot"
  git -C "$SOURCE_ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1 || {
    echo "ERROR: exact release source snapshot is absent: $SOURCE_ROOT" >&2
    exit 79
  }
  [ "$(git -C "$SOURCE_ROOT" rev-parse HEAD)" = "$EXPECTED_SOURCE" ] || {
    echo "ERROR: retained source snapshot does not match expected source" >&2
    exit 79
  }
  [ -z "$(git -C "$SOURCE_ROOT" status --porcelain=v1 --untracked-files=all)" ] || {
    echo "ERROR: retained source snapshot is dirty: $SOURCE_ROOT" >&2
    exit 86
  }
fi

required=deploy/srx-compose.sh
[ -f "$SOURCE_ROOT/$required" ] || {
  echo "ERROR: exact release source is missing $required" >&2
  exit 79
}
for required in \
  tools/verify-odoo-authority-equivalence.py \
  tools/verify-odoo-authority-boundaries.sh; do
  [ -f "$ROOT/$required" ] || {
    echo "ERROR: current verifier source is missing $required" >&2
    exit 79
  }
done

echo "ODOO_AUTHORITY_SOURCE=PASS release=$EXPECTED_RELEASE source=$EXPECTED_SOURCE primary=$primary_source compose_root=$SOURCE_ROOT verifier_root=$ROOT"

export ENABLE_ORTHANC=false

evidence_dir="$STATE_ROOT/history/odoo-authority"
mkdir -p "$evidence_dir"
native_receipt="$evidence_dir/${EXPECTED_RELEASE}-native.log"
boundary_receipt="$evidence_dir/${EXPECTED_RELEASE}-boundaries.log"
: >"$native_receipt"
: >"$boundary_receipt"

echo "ODOO_AUTHORITY_PHASE=START id=native-matrix release=$EXPECTED_RELEASE"
SRX_PRIMARY_ROOT="$ROOT" bash "$SOURCE_ROOT/deploy/srx-compose.sh" exec -T \
  -e "SRX_EXPECTED_RELEASE=$EXPECTED_RELEASE" \
  odoo sh -lc '
    exec python3 /opt/odoo/odoo-bin shell \
      -c /etc/odoo/odoo.conf \
      -d "${DATABASE:-odoo}" \
      --db_host "$HOST" --db_port 5432 \
      --db_user "$USER" --db_password "$PASSWORD" --no-http
  ' < "$ROOT/tools/verify-odoo-authority-equivalence.py" | tee "$native_receipt"
odoo_rc=${PIPESTATUS[0]}
if [ "$odoo_rc" -eq 0 ]; then
  echo "ODOO_AUTHORITY_PHASE=PASS id=native-matrix outcomes=32"
else
  echo "ODOO_AUTHORITY_PHASE=FAIL id=native-matrix rc=$odoo_rc" >&2
fi

read -r boundary_invoice_id boundary_invoice_number boundary_patient_uuid < <(
  python3 - "$native_receipt" <<'PY'
import json
import sys

matrix = None
with open(sys.argv[1], encoding="utf-8") as stream:
    for line in stream:
        if line.startswith("C6_MATRIX_JSON="):
            matrix = json.loads(line.split("=", 1)[1])
if matrix is None:
    print("  ")
    raise SystemExit
results = {row["id"]: row for row in matrix["results"]}
b01 = results.get("B01", {}).get("detail", {})
b12 = results.get("B12", {}).get("detail", {})
b01_price = b01.get("price") or {}
print(
    b12.get("invoice_id", ""),
    b12.get("invoice_name", ""),
    b01_price.get("patient", ""),
)
PY
)

echo "ODOO_AUTHORITY_PHASE=START id=cross-application-boundaries release=$EXPECTED_RELEASE"
SRX_PRIMARY_ROOT="$ROOT" bash "$SOURCE_ROOT/deploy/srx-compose.sh" exec -T \
  -e "SRX_C6_INVOICE_ID=$boundary_invoice_id" \
  -e "SRX_C6_INVOICE_NUMBER=$boundary_invoice_number" \
  -e "SRX_C6_PATIENT_UUID=$boundary_patient_uuid" \
  eip-odoo-openmrs sh -s < "$ROOT/tools/verify-odoo-authority-boundaries.sh" \
  | tee "$boundary_receipt"
boundary_rc=${PIPESTATUS[0]}
if [ "$boundary_rc" -eq 0 ]; then
  echo "ODOO_AUTHORITY_PHASE=PASS id=cross-application-boundaries checks=3"
else
  echo "ODOO_AUTHORITY_PHASE=FAIL id=cross-application-boundaries rc=$boundary_rc" >&2
fi

if [ "$odoo_rc" -eq 0 ] && [ "$boundary_rc" -eq 0 ]; then
  echo "ODOO_AUTHORITY_EQUIVALENCE=PASS outcomes=32 boundaries=3 release=$EXPECTED_RELEASE evidence=$evidence_dir"
  exit 0
fi

echo "ODOO_AUTHORITY_EQUIVALENCE=FAIL native_rc=$odoo_rc boundary_rc=$boundary_rc release=$EXPECTED_RELEASE" >&2
exit 1
