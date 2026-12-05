#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "$0")/.." && pwd)"
runner="$repo_root/tools/run-frontend-test-gates.sh"
fixture="$(mktemp -d)"
trap 'rm -rf -- "$fixture"' EXIT
mkdir -p "$fixture/bin"

cat > "$fixture/bin/npm" <<'EOF'
#!/usr/bin/env sh
printf '%s\n' "$*" >> "$SRX_TEST_NPM_CALLS"
EOF
chmod +x "$fixture/bin/npm"

calls="$fixture/npm-calls"

grep -Fq ': "${SRX_FRONTEND_SKIP_TESTS:=true}"' \
  "$repo_root/deploy/srx-compose.sh"

default_output="$(SRX_TEST_NPM_CALLS="$calls" PATH="$fixture/bin:$PATH" \
  sh "$runner")"
grep -q 'SRX_FRONTEND_TESTS=SKIPPED_BY_PRODUCTION_BUILD_POLICY' \
  <<<"$default_output"
test ! -e "$calls"

SRX_TEST_NPM_CALLS="$calls" PATH="$fixture/bin:$PATH" \
  SRX_FRONTEND_SKIP_TESTS=false sh "$runner"
test "$(wc -l < "$calls")" -eq 3
grep -Fxq 'run test:frontend' "$calls"
grep -Fq '@openmrs/esm-form-entry-app' "$calls"

rm -f "$calls"
skip_output="$(SRX_TEST_NPM_CALLS="$calls" PATH="$fixture/bin:$PATH" \
  SRX_FRONTEND_SKIP_TESTS=true sh "$runner")"
grep -q 'SRX_FRONTEND_TESTS=SKIPPED_BY_PRODUCTION_BUILD_POLICY' \
  <<<"$skip_output"
test ! -e "$calls"

if SRX_TEST_NPM_CALLS="$calls" PATH="$fixture/bin:$PATH" \
    SRX_FRONTEND_SKIP_TESTS=true SRX_FRONTEND_TEST_FILTER=@openmrs/esm-framework \
    sh "$runner" >"$fixture/conflict.out" 2>&1; then
  echo "skip-tests unexpectedly accepted a diagnostic filter" >&2
  exit 1
fi
grep -q 'cannot be combined' "$fixture/conflict.out"

if SRX_TEST_NPM_CALLS="$calls" PATH="$fixture/bin:$PATH" \
    SRX_FRONTEND_SKIP_TESTS=yes sh "$runner" >"$fixture/invalid.out" 2>&1; then
  echo "skip-tests unexpectedly accepted a non-boolean value" >&2
  exit 1
fi
grep -q "must be 'true' or 'false'" "$fixture/invalid.out"

echo "frontend test-gate policy: PASS"
