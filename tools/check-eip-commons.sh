#!/usr/bin/env bash
# Phase A2 gate: every EIP route must build against the same eip-commons as the
# eip-client host it is loaded into.
#
# Routes are shipped as JARs mounted into the same eip-client image and loaded by
# PropertiesLauncher onto one classpath. A route compiled against a different
# eip-commons fails at class-load inside a running container, not at build time -
# so this is checked here, statically, instead.
#
# The reactor root declares <eip.client.version>, but each route declares its own
# property of the same name and a child property always wins over inheritance.
# Comparison, not inheritance, is what actually enforces this.
set -euo pipefail
cd "$(dirname "$0")/.."

prop() { sed -n "s|.*<$2>\(.*\)</$2>.*|\1|p" "$1" | head -1; }

host_version="$(prop integration/eip-client/pom.xml version)"
[ -n "$host_version" ] || { echo "could not read integration/eip-client/pom.xml version" >&2; exit 2; }

root_version="$(prop pom.xml eip.client.version)"
echo "eip-client (host) : $host_version"
echo "reactor root      : $root_version"
echo

rc=0
if [ "$root_version" != "$host_version" ]; then
  echo "MISMATCH  pom.xml declares eip.client.version=$root_version, host is $host_version" >&2
  rc=1
fi

found=0
for p in integration/*/pom.xml; do
  v="$(prop "$p" eip.client.version)"
  [ -n "$v" ] || continue
  found=$((found + 1))
  if [ "$v" = "$host_version" ]; then
    printf '  ok        %-40s %s\n' "$(dirname "$p")" "$v"
  else
    printf '  MISMATCH  %-40s %s (host %s)\n' "$(dirname "$p")" "$v" "$host_version" >&2
    rc=1
  fi
done

echo
echo "$found route(s) declare eip.client.version"
[ "$rc" -eq 0 ] && echo "eip-commons check PASSES" || echo "eip-commons check FAILS" >&2
exit $rc
