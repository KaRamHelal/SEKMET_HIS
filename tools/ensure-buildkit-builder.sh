#!/usr/bin/env bash
# Create the project-owned builder without touching the shared Docker cache.
set -euo pipefail

repo_root="${1:-$(cd "$(dirname "$0")/.." && pwd)}"
builder="${SRX_BUILDX_BUILDER:-srx-his}"
config="$repo_root/deploy/build/buildkitd.toml"
image="moby/buildkit:buildx-stable-1@sha256:28a898719c18a33f4e8000685287fa36fd0dd9560c6440227d3a732d79bb41d8"
state_root="${SRX_STATE_ROOT:-/opt/srx-his-state}"
config_digest="$(sha256sum "$config" | cut -d' ' -f1)"
config_stamp="$state_root/buildkit-config.sha256"
builder_container="buildx_buildkit_${builder}0"
mkdir -p "$state_root"

semantic_digest() {
  python3 -c '
import hashlib, json, sys, tomllib
data = tomllib.loads(sys.stdin.read())
canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
print(hashlib.sha256(canonical.encode()).hexdigest())
'
}
config_policy_digest="$(semantic_digest < "$config")"

if docker buildx inspect "$builder" >/dev/null 2>&1; then
  driver="$(docker buildx inspect "$builder" | sed -n 's/^Driver:[[:space:]]*//p' | head -1)"
  [ "$driver" = docker-container ] || {
    echo "ERROR: builder $builder exists with unexpected driver $driver" >&2
    exit 1
  }
  loaded_policy_digest="$(docker exec "$builder_container" cat /etc/buildkit/buildkitd.toml 2>/dev/null | semantic_digest 2>/dev/null || true)"
  if [ "$loaded_policy_digest" != "$config_policy_digest" ]; then
    # Recreate only at the scheduler boundary, under build.lock. --keep-state
    # retains the expensive cache volume while applying the new GC policy.
    docker buildx rm --keep-state "$builder" >/dev/null
  fi
fi

if ! docker buildx inspect "$builder" >/dev/null 2>&1; then
  docker buildx create \
    --name "$builder" \
    --driver docker-container \
    --driver-opt "image=$image,default-load=true" \
    --buildkitd-config "$config" >/dev/null
fi

docker buildx inspect --bootstrap "$builder" >/dev/null
loaded_policy_digest="$(docker exec "$builder_container" cat /etc/buildkit/buildkitd.toml 2>/dev/null | semantic_digest 2>/dev/null || true)"
if [ "$loaded_policy_digest" != "$config_policy_digest" ]; then
  echo "ERROR: builder $builder loaded policy $loaded_policy_digest, expected $config_policy_digest" >&2
  exit 1
fi
printf '%s\n' "$config_digest" > "$config_stamp.tmp"
mv "$config_stamp.tmp" "$config_stamp"
echo "SRX_BUILDKIT_CONFIG_DIGEST=$config_digest" >&2
printf '%s\n' "$builder"
