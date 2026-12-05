#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=build-job-control.sh
source "$repo_root/tools/build-job-control.sh"

(sleep 0.2; exit 23) &
failure_pid=$!
(sleep 20) &
sibling_pid=$!
started="$SECONDS"
if srx_wait_build_jobs "$failure_pid" "$sibling_pid"; then
  echo "ERROR: failing job was accepted" >&2
  exit 1
else
  rc=$?
fi
test "$rc" -eq 23
test "$((SECONDS - started))" -lt 5
! kill -0 "$sibling_pid" 2>/dev/null

(exit 0) &
first_pid=$!
(exit 0) &
second_pid=$!
srx_wait_build_jobs "$first_pid" "$second_pid"

(exit 29) &
immediate_failure_pid=$!
(exit 0) &
immediate_success_pid=$!
if srx_wait_build_jobs "$immediate_failure_pid" "$immediate_success_pid"; then
  echo "ERROR: already-completed failing job was accepted" >&2
  exit 1
else
  rc=$?
fi
test "$rc" -eq 29

keep_going_log="$(mktemp)"
trap 'rm -f "$keep_going_log"' EXIT
(sleep 0.2; exit 31) &
keep_failure_pid=$!
(sleep 0.5; printf 'sibling-completed\n' >>"$keep_going_log") &
keep_sibling_pid=$!
if srx_wait_build_jobs --keep-going \
    "failing-target=$keep_failure_pid" "independent-target=$keep_sibling_pid"; then
  echo "ERROR: keep-going accepted a failed build job" >&2
  exit 1
else
  rc=$?
fi
test "$rc" -eq 31
grep -qx 'sibling-completed' "$keep_going_log"
! kill -0 "$keep_sibling_pid" 2>/dev/null

echo "build job control fixtures passed"
