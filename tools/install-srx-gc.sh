#!/usr/bin/env bash
# Install/update the VPS-only systemd garbage collector. Installation does not
# execute cleanup or enable the timer; callers prove the service green first.
set -euo pipefail

repo_root="${1:-$(cd "$(dirname "$0")/.." && pwd)}"
[ "$(id -u)" -eq 0 ] || { echo "ERROR: run as root on the deployment host" >&2; exit 1; }
[ -f "$repo_root/deploy/srx-compose.sh" ] || { echo "ERROR: invalid repository root: $repo_root" >&2; exit 1; }

systemctl disable --now srx-his-gc.timer >/dev/null 2>&1 || true

# One-time migration from the superseded host cache path. The periodic unit has
# PrivateTmp=true and intentionally does not receive host /var/tmp access.
legacy_context=/var/tmp/srx-his-build-cache-0
if [ -d "$legacy_context" ]; then
  case "$legacy_context" in
    /var/tmp/srx-his-build-cache-0) find "$legacy_context" -xdev -depth -delete ;;
    *) echo "ERROR: refusing unexpected legacy cache path: $legacy_context" >&2; exit 1 ;;
  esac
  echo "SRX_GC_LEGACY_CONTEXT_REMOVED=$legacy_context"
fi

sed -E "s#/opt/srx-his(/|[[:space:]]|\$)#${repo_root}\1#g" "$repo_root/deploy/systemd/srx-his-gc.service" \
  > /etc/systemd/system/srx-his-gc.service
chmod 0644 /etc/systemd/system/srx-his-gc.service
install -m 0644 "$repo_root/deploy/systemd/srx-his-gc.timer" /etc/systemd/system/srx-his-gc.timer
systemctl daemon-reload
echo "SRX_GC_INSTALLED=1"
echo "SRX_GC_TIMER=disabled-pending-service-verification"
