#!/bin/sh
# Copy the root-owned host seal key into container-private tmpfs before the
# upstream entrypoint drops privileges to the openbao user.
set -eu

source_key=/run/srx-his-openbao-seal-source/static-seal.key
runtime_key=/run/srx-his-openbao-seal/static-seal.key

[ -f "$source_key" ] || {
  echo "ERROR: OpenBao static seal key is absent" >&2
  exit 78
}
[ "$(stat -c %s "$source_key")" = 32 ] || {
  echo "ERROR: OpenBao static seal key must contain exactly 32 bytes" >&2
  exit 78
}

umask 077
cp "$source_key" "$runtime_key"
chmod 0400 "$runtime_key"
chown openbao:openbao "$runtime_key"
chown openbao:openbao "$(dirname "$runtime_key")"

exec /usr/local/bin/openbao-entrypoint.sh "$@"
