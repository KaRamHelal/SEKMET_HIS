#!/usr/bin/env bash
# Flink's REST endpoint remains responsive while jobs are continuously
# restarting, so REST availability alone is not production readiness.
set -euo pipefail

expected="${ANALYTICS_EXPECTED_JOB_COUNT:-15}"
jobs="$(curl -fsS http://localhost:8081/jobs/overview)"
total="$(grep -o '"jid"[[:space:]]*:' <<<"$jobs" | wc -l | tr -d '[:space:]')"
running="$(grep -o '"state"[[:space:]]*:[[:space:]]*"RUNNING"' <<<"$jobs" | wc -l | tr -d '[:space:]')"

[ "$total" -eq "$expected" ]
[ "$running" -eq "$expected" ]
