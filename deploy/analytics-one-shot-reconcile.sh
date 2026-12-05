#!/usr/bin/env bash
# Preserve each native Analytics one-shot while allowing a host-verified receipt hit.
set -euo pipefail

service="${1:?Analytics one-shot service is required}"
shift
case "$service" in
  analytics-migration|kafka-setup|analytics-connect-setup|superset-init) ;;
  *) echo "ANALYTICS_RECONCILE=FAIL service=$service reason=unknown-service" >&2; exit 2 ;;
esac
[ "$#" -gt 0 ] || { echo "ANALYTICS_RECONCILE=FAIL service=$service reason=missing-command" >&2; exit 2; }

case "${SRX_ANALYTICS_RECONCILE_SKIP:-0}" in
  1)
    echo "ANALYTICS_RECONCILE=SKIP service=$service reason=input-receipt-unchanged"
    exit 0
    ;;
  0) ;;
  *) echo "ANALYTICS_RECONCILE=FAIL service=$service reason=invalid-skip-state" >&2; exit 2 ;;
esac

echo "ANALYTICS_RECONCILE=RUN service=$service"
"$@"
echo "ANALYTICS_RECONCILE=PASS service=$service"
