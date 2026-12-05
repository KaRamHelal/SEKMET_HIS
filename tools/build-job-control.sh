#!/usr/bin/env bash
# Wait for parallel build clients. Normal release formation cancels siblings on
# the first failure. The explicit deployment-test caller waits for every named
# independent job and returns the first failure only after the full result set.

srx_wait_build_jobs() {
  local keep_going=false first_failure=0 entry label
  if [ "${1:-}" = --keep-going ]; then
    keep_going=true
    shift
  fi
  local -a pending=("$@")
  local -a next=()
  local finished_entry finished_pid pid rc

  while [ "${#pending[@]}" -gt 0 ]; do
    finished_entry=
    for entry in "${pending[@]}"; do
      if [ "$keep_going" = true ]; then
        label="${entry%%=*}"
        pid="${entry#*=}"
      else
        label="build-job-$entry"
        pid="$entry"
      fi
      if ! kill -0 "$pid" 2>/dev/null; then
        finished_entry="$entry"
        finished_pid="$pid"
        if wait "$pid"; then
          rc=0
        else
          rc=$?
        fi
        break
      fi
    done

    if [ -z "$finished_entry" ]; then
      sleep 0.1
      continue
    fi

    if [ "$rc" -ne 0 ]; then
      if [ "$keep_going" = true ]; then
        echo "SRX_BUILD_JOB=FAIL target=$label exit=$rc" >&2
        if [ "$first_failure" -eq 0 ]; then
          first_failure="$rc"
          SRX_BUILD_FIRST_FAILED_TARGET="$label"
        fi
        if declare -F record_deployment_test_gate >/dev/null; then
          record_deployment_test_gate "build-$label" build FAIL "$rc" ""
        fi
      else
        echo "ERROR: build job $finished_pid failed with exit $rc; canceling siblings" >&2
        for entry in "${pending[@]}"; do
          pid="$entry"
          [ "$pid" = "$finished_pid" ] || kill -TERM "$pid" 2>/dev/null || true
        done
        for entry in "${pending[@]}"; do
          pid="$entry"
          [ "$pid" = "$finished_pid" ] || wait "$pid" 2>/dev/null || true
        done
        return "$rc"
      fi
    elif [ "$keep_going" = true ]; then
      echo "SRX_BUILD_JOB=PASS target=$label exit=0"
      if declare -F record_deployment_test_gate >/dev/null; then
        record_deployment_test_gate "build-$label" build PASS 0 ""
      fi
    fi

    next=()
    for entry in "${pending[@]}"; do
      [ "$entry" = "$finished_entry" ] || next+=("$entry")
    done
    pending=("${next[@]}")
  done

  [ "$first_failure" -eq 0 ] || return "$first_failure"
}
