#!/usr/bin/env sh
# Take a complete frontend test inventory in one pass.
#
# This is the diagnostic counterpart to tools/run-frontend-test-gates.sh. The
# gate script is a release gate: `set -eu` and three sequential commands, so
# the first failing gate correctly stops the image build. That behaviour makes
# it unusable for finding out what is broken, because the two separately gated
# suites after the main one are never reached while any main-suite failure
# exists.
#
# Here every gate runs regardless of what the previous one did, each keeps its
# own durable log, and the run exits zero so BuildKit still exports those logs.
# The verdict is summary.txt, never this script's exit status.
set -u

out="${1:?output directory required}"
mkdir -p "$out"
: > "$out/status.txt"

esc="$(printf '\033')"
strip_ansi() { sed "s/${esc}\[[0-9;]*[a-zA-Z]//g"; }

run_gate() {
  name="$1"
  shift
  log="$out/$name.log"
  echo "--- gate: $name"
  # tee, not redirect: the per-gate file is the tidy artifact, but it only
  # survives if the image is built. An interrupted run exports nothing, so the
  # detail has to reach the build log as it happens or it is lost. A previous
  # run was cancelled mid-inventory and took 25 minutes of main-suite detail
  # with it for exactly this reason.
  # A pipeline reports tee's status, not the gate's, which would score every
  # gate as passing. Capture the real status through a file instead.
  rc="$out/.rc"
  { "$@" 2>&1; echo $? > "$rc"; } | tee "$log"
  status="$(cat "$rc")"
  echo "--- gate: $name exit=$status"
  printf '%s\t%s\n' "$name" "$status" >> "$out/status.txt"

  # Emit each gate's failures as soon as it finishes rather than only in the
  # final summary, so a run that never reaches the end still reports what it
  # learned.
  echo "--- gate: $name failures"
  strip_ansi < "$log" | grep -E '^\s*(FAIL|✕|×)|FAIL ' | sed 's/^[[:space:]]*//' \
    | sort -u || echo "(none matched)"
  echo "--- gate: $name end"
}

# An isolated diagnostic filter selects a single package inside the main Turbo
# graph. The two separately gated suites are not part of that graph, so they
# are not applicable to a filtered run rather than skipped from a full one.
filter="${SRX_FRONTEND_TEST_FILTER:-}"

# Type checking goes through the same runner as the suites. That runner owns
# dependency preparation for the whole frontend graph, and a Turbo task run
# without it fails with `command not found: tsc` in every framework package,
# which is exactly how this gate failed on its first run. Until 2026-09-21 the
# repository had no executable type check at all: `typescript` was declared
# only in four sub-monorepo package configurations and never in the root
# pipeline, so `^typescript` could not resolve and the task aborted before
# reaching any package.
run_gate typescript npm run typecheck:frontend

run_gate main-suite npm run test:frontend

if [ -z "$filter" ]; then
  run_gate medical-supply-orders \
    npm --workspace=@mekomsolutions/esm-patient-medical-supply-orders-app \
    run test -- --runInBand

  CHROME_BIN=/usr/bin/chromium-browser
  export CHROME_BIN
  run_gate form-entry-angular \
    npm --workspace=@openmrs/esm-form-entry-app run test -- \
    --browsers=ChromeHeadlessNoSandbox
else
  printf '%s\t%s\n' medical-supply-orders not-applicable >> "$out/status.txt"
  printf '%s\t%s\n' form-entry-angular not-applicable >> "$out/status.txt"
fi

{
  echo "SRX_FRONTEND_TEST_INVENTORY"
  echo "filter=${filter:-<none: complete graph>}"
  echo
  echo "== gate status =="
  cat "$out/status.txt"
  echo
  echo "== packages whose tests ran =="
  cat "$out"/*.log 2>/dev/null | strip_ansi \
    | grep -oE '(@[a-z0-9.@/-]+|openmrs):test' | sed 's/:test$//' | sort -u
  echo
  echo "== failing tests =="
  cat "$out"/*.log 2>/dev/null | strip_ansi \
    | grep -E '^\s*(FAIL|✕|×)|FAIL ' | sed 's/^[[:space:]]*//' | sort -u
} > "$out/summary.txt" 2>/dev/null

echo
cat "$out/summary.txt"

# Always zero: a non-zero exit discards the exported logs this run exists to
# produce. Read summary.txt for the verdict.
exit 0
