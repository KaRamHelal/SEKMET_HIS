#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
fixture="$(mktemp -d)"
trap 'rm -rf -- "$fixture"' EXIT
source_state="$fixture/source"
target_state="$fixture/target"
release=release-test
mkdir -p "$source_state/releases/$release/distro/config" "$fixture/bin"
printf 'immutable runtime\n' >"$source_state/releases/$release/distro/config/value.txt"

python3 - "$source_state" "$release" <<'PY'
import json, pathlib, sys
state = pathlib.Path(sys.argv[1])
release = sys.argv[2]
path = state / "releases" / release / "manifest.json"
value = {
    "schemaVersion": 1,
    "releaseId": release,
    "sourceRevision": "source-revision",
    "status": "candidate",
    "contract": "deploy/stack-contract.json",
    "topology": "golden",
    "distroPath": str(state / "releases" / release / "distro"),
    "buildUnits": {
        "example": {
            "image": f"srx-his/example:{release}",
            "imageId": "sha256:test",
            "originRevision": "source-revision",
            "action": "build",
        }
    },
}
path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
PY

if [ "${OS:-}" = Windows_NT ]; then
cat >"$fixture/bin/docker.cmd" <<'CMD'
@set value=%FAKE_IMAGE_ID%
@if "%value%"=="" set value=sha256:test
@echo %value%^|source-revision
CMD
else
cat >"$fixture/bin/docker" <<'SH'
#!/usr/bin/env sh
printf '%s|source-revision\n' "${FAKE_IMAGE_ID:-sha256:test}"
SH
chmod +x "$fixture/bin/docker"
fi
source_manifest_hash="$(sha256sum "$source_state/releases/$release/manifest.json" | cut -d' ' -f1)"

PATH="$fixture/bin:$PATH" python3 "$root/tools/release-state.py" adopt \
  --from-state "$source_state" --state "$target_state" "$release"

python3 - "$source_state" "$target_state" "$release" "$source_manifest_hash" <<'PY'
import hashlib, json, pathlib, sys
source, target, release, expected_hash = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4]
source_manifest = source / "releases" / release / "manifest.json"
target_release = target / "releases" / release
manifest = json.loads((target_release / "manifest.json").read_text())
receipt = json.loads((target_release / "adoption.json").read_text())
assert manifest["status"] == "candidate"
assert manifest["distroPath"] == str(target_release / "distro")
assert manifest["adoption"]["sourceManifestSha256"] == expected_hash
assert receipt["sourceManifestSha256"] == expected_hash
assert receipt["imageIds"] == {"example": "sha256:test"}
assert (target_release / "distro/config/value.txt").read_text() == "immutable runtime\n"
assert hashlib.sha256(source_manifest.read_bytes()).hexdigest() == expected_hash
PY

if PATH="$fixture/bin:$PATH" python3 "$root/tools/release-state.py" adopt \
    --from-state "$source_state" --state "$target_state" "$release" >"$fixture/repeat" 2>&1; then
  echo "repeat adoption unexpectedly overwrote an existing target" >&2
  exit 1
fi
grep -Fq 'adoption never overwrites' "$fixture/repeat"

if FAKE_IMAGE_ID=sha256:wrong PATH="$fixture/bin:$PATH" python3 "$root/tools/release-state.py" adopt \
    --from-state "$source_state" --state "$fixture/drift-target" "$release" >"$fixture/drift" 2>&1; then
  echo "image-drift adoption unexpectedly succeeded" >&2
  exit 1
fi
grep -Fq 'source image drift' "$fixture/drift"
[ ! -e "$fixture/drift-target/releases/$release" ]

echo "RELEASE_ADOPTION_TEST=PASS manifest=digest-verified distro=byte-verified images=id-verified overwrite=refused"
