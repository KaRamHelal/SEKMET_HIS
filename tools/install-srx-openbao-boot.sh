#!/usr/bin/env bash
# Install the VPS-only OpenBao boot owner after custody has been established.
set -euo pipefail

repo_root="${1:-$(cd "$(dirname "$0")/.." && pwd)}"
state_root="${SRX_SECRETS_STATE_ROOT:-/opt/srx-his-secrets-state}"
[ "$(id -u)" -eq 0 ] || { echo "ERROR: run as root on the deployment host" >&2; exit 1; }
[ -f "$repo_root/deploy/srx-compose.sh" ] || { echo "ERROR: invalid repository root: $repo_root" >&2; exit 1; }

for custody_file in openbao-static-seal.key openbao-approle-secret-id; do
  path="$state_root/$custody_file"
  [ -f "$path" ] && [ ! -L "$path" ] || {
    echo "ERROR: OpenBao custody file is absent or not regular: $path" >&2
    exit 78
  }
  [ "$(stat -c '%U:%a' "$path")" = root:400 ] || {
    echo "ERROR: OpenBao custody file must be root-owned mode 0400: $path" >&2
    exit 78
  }
done
[ "$(stat -c %s "$state_root/openbao-static-seal.key")" = 32 ] || {
  echo "ERROR: OpenBao static seal key must contain exactly 32 bytes" >&2
  exit 78
}

sed -E "s#/opt/srx-his(/|[[:space:]]|\$)#${repo_root}\1#g" "$repo_root/deploy/systemd/srx-his-openbao.service" \
  > /etc/systemd/system/srx-his-openbao.service
chmod 0644 /etc/systemd/system/srx-his-openbao.service
systemctl daemon-reload
systemctl enable --now srx-his-openbao.service
systemctl is-active --quiet srx-his-openbao.service
echo "SRX_OPENBAO_BOOT_SERVICE=PASS enabled=true active=true"
