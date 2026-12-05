#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "$0")/.." && pwd)"
fixture="$(python3 -c 'import pathlib,tempfile; print(pathlib.Path(tempfile.mkdtemp(prefix="srx-frontend-runner-")).as_posix())' | tr -d '\r')"
trap 'rm -rf -- "$fixture"' EXIT

# cmd.exe splits `=` / `!` tokens, so this contract records argv through a
# POSIX executable on every platform, including Git Bash on Windows.
fake_turbo="$fixture/turbo"
fake_yarn="$fixture/yarn"
args_file="$fixture/args"
cat > "$fake_turbo" <<'SH'
#!/bin/sh
printf '%s\n' TURBO "$@" >> "$SRX_TEST_ARGS_FILE"
SH
cat > "$fake_yarn" <<'SH'
#!/bin/sh
printf '%s\n' YARN "$@" >> "$SRX_TEST_ARGS_FILE"
SH
chmod +x "$fake_turbo" "$fake_yarn"

normalize_args_file() {
  # cmd.exe writes CRLF; the contract greps are LF-exact.
  tr -d '\r' < "$args_file" > "$args_file.lf"
  mv "$args_file.lf" "$args_file"
}

run_test_runner() {
  : > "$args_file"
  set +e
  SRX_TURBO_BIN="$fake_turbo" \
  SRX_YARN_BIN="$fake_yarn" \
  SRX_TEST_ARGS_FILE="$args_file" \
  SRX_FRONTEND_TEST_CPU_BUDGET=6 \
  SRX_FRONTEND_TEST_FILTER="${1:-}" \
    node "$repo_root/tools/run-frontend-tests.mjs"
  local status=$?
  set -e
  normalize_args_file
  return "$status"
}

run_test_runner
grep -Fx -- 'YARN' "$args_file"
grep -Fx -- 'install' "$args_file"
grep -Fx -- '--immutable' "$args_file"
grep -Fx -- '--mode=skip-build' "$args_file"
grep -Fx -- 'test' "$args_file"
grep -Fx -- '--concurrency=3' "$args_file"
grep -Fx -- '--maxWorkers=2' "$args_file"
grep -Fx -- '--filter=!@openmrs/esm-core' "$args_file"
grep -Fx -- '--filter=!@openmrs/esm-form-entry-app' "$args_file"

# A non-test Turbo task reuses this runner so that dependency preparation has
# exactly one owner. Running it without that preparation is how the typescript
# gate first failed with `command not found: tsc` in every framework package.
run_typecheck_runner() {
  : > "$args_file"
  set +e
  SRX_TURBO_BIN="$fake_turbo" \
  SRX_YARN_BIN="$fake_yarn" \
  SRX_TEST_ARGS_FILE="$args_file" \
  SRX_FRONTEND_TEST_CPU_BUDGET=6 \
  SRX_FRONTEND_TURBO_TASK=typescript \
    node "$repo_root/tools/run-frontend-tests.mjs"
  local status=$?
  set -e
  normalize_args_file
  return "$status"
}

run_typecheck_runner
grep -Fx -- 'install' "$args_file"
grep -Fx -- '--mode=skip-build' "$args_file"
grep -Fx -- 'typescript' "$args_file"
if grep -Fxq -- 'test' "$args_file"; then
  echo 'typecheck run unexpectedly invoked the test task' >&2
  exit 1
fi
if grep -Fq -- '--maxWorkers' "$args_file"; then
  echo 'typecheck run forwarded test worker flags to a non-test task' >&2
  exit 1
fi

run_test_runner '@openmrs/esm-config'
grep -Fx -- '--concurrency=1' "$args_file"
grep -Fx -- '--maxWorkers=2' "$args_file"
grep -Fx -- '--filter=@openmrs/esm-config' "$args_file"
grep -Fx -- '--only' "$args_file"
if grep -Fxq -- 'build' "$args_file"; then
  echo 'isolated run unexpectedly invoked a build' >&2
  exit 1
fi
if grep -Fq -- '--filter=!' "$args_file"; then
  echo 'isolated run unexpectedly retained aggregate exclusions' >&2
  exit 1
fi

run_test_runner '@openmrs/esm-config,@openmrs/esm-api'
grep -Fx -- '--concurrency=2' "$args_file"
grep -Fx -- '--filter=@openmrs/esm-config' "$args_file"
grep -Fx -- '--filter=@openmrs/esm-api' "$args_file"
grep -Fx -- '--only' "$args_file"

if run_test_runner '@openmrs/esm-core'; then
  echo 'aggregate package filter unexpectedly succeeded' >&2
  exit 1
fi
if run_test_runner 'bad filter'; then
  echo 'invalid package filter unexpectedly succeeded' >&2
  exit 1
fi
if run_test_runner '@openmrs/esm-config,,@openmrs/esm-api'; then
  echo 'empty package in filter list unexpectedly succeeded' >&2
  exit 1
fi
if run_test_runner '@openmrs/esm-config,@openmrs/esm-config'; then
  echo 'duplicate package filter unexpectedly succeeded' >&2
  exit 1
fi
if SRX_YARN_BIN="$fake_yarn" SRX_TURBO_BIN="$fake_turbo" SRX_TEST_ARGS_FILE="$args_file" \
    SRX_FRONTEND_TEST_CPU_BUDGET=6 SRX_FRONTEND_TEST_WORKERS=7 \
    node "$repo_root/tools/run-frontend-tests.mjs"; then
  echo 'over-budget test workers unexpectedly succeeded' >&2
  exit 1
fi
if SRX_YARN_BIN="$fake_yarn" SRX_TURBO_BIN="$fake_turbo" SRX_TEST_ARGS_FILE="$args_file" \
    SRX_FRONTEND_TEST_CPU_BUDGET=6 SRX_FRONTEND_TEST_WORKERS=0 \
    node "$repo_root/tools/run-frontend-tests.mjs"; then
  echo 'zero test workers unexpectedly succeeded' >&2
  exit 1
fi

: > "$args_file"
SRX_YARN_BIN="$fake_yarn" \
SRX_TEST_ARGS_FILE="$args_file" \
SRX_FRONTEND_TEST_CPU_BUDGET=6 \
  node "$repo_root/tools/run-frontend-tests.mjs"
normalize_args_file
grep -Fx -- 'exec' "$args_file"
grep -Fx -- 'turbo' "$args_file"
grep -Fx -- 'run' "$args_file"
grep -Fx -- 'test' "$args_file"

printf '%s\n' 'frontend test-runner argument contract passed'
