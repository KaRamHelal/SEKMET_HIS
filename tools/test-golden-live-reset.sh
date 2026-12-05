#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
fixture="$(mktemp -d)"
trap 'rm -rf -- "$fixture"' EXIT
export SRX_SECRETS_STATE_ROOT="$fixture/secrets"

if bash "$root/deploy/srx-compose.sh" down -v >"$fixture/down" 2>&1; then
  echo "ordinary live volume removal unexpectedly succeeded" >&2
  exit 1
fi
grep -q 'destructive volume removal is prohibited in live scope' "$fixture/down"

reset="$root/tools/reset-live-golden-state.sh"
grep -q 'Manual-only' "$reset"
grep -q 'DELETE-LIVE-SRX-HIS-APPLICATION-STATE' "$reset"
! grep -q 'DELETE-LIVE-SRX-HIS-DATA-AND-CACHES' "$reset"
grep -q -- '--check' "$reset"
grep -q -- '--accept-no-data-rollback' "$reset"
grep -q '/opt/srx-his-golden-evidence/' "$reset"
grep -q 'PROJECT=ozone-docker-compose' "$reset"
grep -q 'docker container rm -f --' "$reset"
grep -q 'docker volume rm --' "$reset"
grep -q 'docker network rm --' "$reset"
grep -q 'mode=application-and-secret-state build_state=preserved secret_state=removed' "$reset"
grep -q 'OpenBao setup state remains after the reset' "$reset"
grep -q 'down --volumes --remove-orphans' "$reset"
# A cold rebuild needs nothing the previous release left behind (HIS-0020
# D200): its artifacts are recorded as found, never required, and the
# before/after inventory comparison remains the fail-closed preservation proof.
grep -q 'image_actual=' "$reset"
! grep -q 'protected release image drift' "$reset"
! grep -q 'verify_preserved_build_state' "$reset"
grep -Fq 'cmp "$EVIDENCE_DIR/pre-reset-build-state.txt" "$EVIDENCE_DIR/post-reset-build-state.txt"' "$reset"
grep -Fq 'EXPECTED_RELEASE" = none' "$reset"
grep -q 'buildkit_inventory_sha256' "$reset"

if grep -Eq 'resume-after|quarantine|debezium_event_queue|sender_retry_queue' "$reset"; then
  echo "retired reset recovery/EIP cycle remains" >&2
  exit 1
fi
if grep -Eq 'docker (system|volume|builder) prune|rm -rf' "$reset"; then
  echo "broad destructive primitive found in live reset" >&2
  exit 1
fi
if grep -Eq 'docker buildx rm|docker image rm|git .*worktree remove' "$reset"; then
  echo "build acceleration state is removed by live reset" >&2
  exit 1
fi

if SRX_GOLDEN_EVIDENCE_DIR="$fixture/evidence" \
    bash "$reset" --confirm WRONG --accept-no-data-rollback \
      --expected-source deadbeef --expected-release bad >"$fixture/reset" 2>&1; then
  echo "wrong confirmation unexpectedly succeeded" >&2
  exit 1
fi
grep -Eq 'live reset must run from|exact live reset confirmation' "$fixture/reset"

bash -n "$reset"
echo "GOLDEN_LIVE_RESET_TEST=PASS manual-only=true verifier=read-only recovery-cycle=absent"
