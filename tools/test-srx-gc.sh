#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "$0")/.." && pwd)"
fixture="$(mktemp -d)"
trap 'rm -rf -- "$fixture"' EXIT
state="$fixture/state"
worktrees="$fixture/worktrees"
fakebin="$fixture/bin"
log="$fixture/docker.log"
mkdir -p "$state/candidates" "$state/history" "$state/releases" \
  "$state/runtime-distros" "$state/tmp" \
  "$state/cache/frontend-deps" "$state/cache/frontend-build" \
  "$state/cache/maven-contexts" "$worktrees" "$fakebin"

native_flock=true
if [ "${OS:-}" = Windows_NT ] || ! command -v flock >/dev/null 2>&1; then
  native_flock=false
  cat >"$fakebin/flock" <<'SH'
#!/usr/bin/env bash
exit 0
SH
  chmod +x "$fakebin/flock"
fi

active=git-111111111111-20260820T000000Z-1
rollback=git-222222222222-20260819T000000Z-2
retired=git-333333333333-20200101T000000Z-3
running=git-444444444444-20200101T000000Z-4
golden=git-555555555555-20200101T000000Z-5
orphan=git-666666666666-20200101T000000Z-6
pending=git-777777777777-20200101T000000Z-7

printf 'SRX_RELEASE_TAG=%s\nDISTRO_PATH=%s\n' \
  "$active" "$state/runtime-distros/$active" > "$state/active-release.env"
printf 'SRX_RELEASE_TAG=%s\n' "$rollback" > "$state/history/active-new.env"
printf 'SRX_RELEASE_TAG=%s\n' "$retired" > "$state/history/active-old.env"
for tag in "$retired" "$running" "$pending"; do
  printf 'SRX_RELEASE_TAG=%s\n' "$tag" > "$state/candidates/$tag.env"
done
mkdir -p "$state/golden"
printf '{"releaseId":"%s"}\n' "$golden" > "$state/golden/golden-v1.json"

write_manifest() {
  local tag="$1" status="$2" successor="${3:-}"
  mkdir -p "$state/releases/$tag/distro"
  python3 - "$state/releases/$tag/manifest.json" "$tag" "$status" "$successor" <<'PY'
import json
import pathlib
import sys

path, tag, status, successor = sys.argv[1:]
manifest = {"releaseId": tag, "status": status}
if status == "active":
    manifest["lifecycle"] = {"status": "ready"}
if successor:
    manifest["supersededBy"] = successor
pathlib.Path(path).write_text(json.dumps(manifest) + "\n", encoding="utf-8")
PY
}

write_manifest "$active" active
write_manifest "$rollback" superseded "$active"
write_manifest "$retired" superseded "$active"
write_manifest "$running" superseded "$active"
write_manifest "$golden" superseded "$active"
write_manifest "$pending" candidate

for tag in "$active" "$rollback" "$retired" "$running" "$golden" "$pending"; do
  mkdir -p "$state/runtime-distros/$tag"
done
mkdir -p "$state/runtime-distros/.abandoned.tmp"

touch -d '3 days ago' "$state/candidates/$retired.env" \
  "$state/candidates/$running.env" "$state/candidates/$pending.env" \
  "$state/releases/$retired" "$state/releases/$running" \
  "$state/releases/$golden" "$state/releases/$pending" \
  "$state/history/active-old.env" "$state/runtime-distros/.abandoned.tmp"

for root in "$state/cache/frontend-deps" "$state/cache/frontend-build" \
    "$state/cache/maven-contexts"; do
  for n in 1 2 3 4 5; do
    mkdir "$root/$n"
    touch -d "$n days ago" "$root/$n"
  done
  mkdir "$root/.new.stale" "$root/.new.live"
  touch -d '3 days ago' "$root/.new.stale"
done

mkdir "$state/tmp/srx-superset-workspace.stale" \
  "$state/tmp/srx-superset-workspace.live"
touch -d '3 days ago' "$state/tmp/srx-superset-workspace.stale"

cat > "$fakebin/docker" <<'EOF'
#!/usr/bin/env bash
set -eu
printf '%s\n' "$*" >> "$SRX_TEST_DOCKER_LOG"
case "$*" in
  "image rm srx-his/frontend:git-666666666666-20200101T000000Z-6")
    echo 'Error response from daemon: conflict: unable to remove repository reference "srx-his/frontend:git-666666666666-20200101T000000Z-6" (must force) - container 0123456789ab is using its referenced image fedcba987654' >&2
    exit 1
    ;;
  "image rm srx-his/"*":git-666666666666-20200101T000000Z-6")
    echo "Error response from daemon: No such image: ${*#image rm }" >&2
    exit 1
    ;;
  "volume inspect --format {{.Mountpoint}} buildx_buildkit_srx-his0_state")
    printf '%s\n' "$SRX_TEST_BUILDER_STATE"
    ;;
  "image ls"*)
    printf '%s\n' \
      git-111111111111-20260820T000000Z-1 \
      git-222222222222-20260819T000000Z-2 \
      git-333333333333-20200101T000000Z-3 \
      git-444444444444-20200101T000000Z-4 \
      git-555555555555-20200101T000000Z-5 \
      git-666666666666-20200101T000000Z-6 \
      git-777777777777-20200101T000000Z-7
    ;;
  "ps --format"*) printf 'srx-his/frontend:%s\n' "$SRX_TEST_RUNNING_TAG" ;;
  "ps -aq") printf 'fixture-container\nvanished-container\n' ;;
  "inspect --format"*" vanished-container") exit 1 ;;
  "inspect vanished-container") exit 1 ;;
  "inspect --format"*) printf '%s\n' "$SRX_TEST_MOUNTED_DISTRO" ;;
  "buildx inspect"*) exit 0 ;;
  "exec buildx_buildkit_srx-his0 buildctl du --verbose --format {{json .}}")
    if [ "${SRX_TEST_EMPTY_BUILDER:-0}" = 1 ]; then
      # A freshly created builder on a new server reports no records as null.
      printf 'null\n'
      exit 0
    fi
    python3 - "${SRX_TEST_CACHE_MARK:-}" "${SRX_TEST_SNAPSHOT_COUNT:-}" "${SRX_TEST_OVERPRUNE:-0}" <<'PY'
import json
import pathlib
import sys

mark_path, count_path, overprune = sys.argv[1:]
mark = pathlib.Path(mark_path) if mark_path else None
count_file = pathlib.Path(count_path) if count_path else None
mark_count = len(mark.read_text().splitlines()) if mark and mark.exists() else 0
snapshot_count = int(count_file.read_text()) if count_file and count_file.exists() else 0
snapshot_count += 1
if count_file:
    count_file.write_text(str(snapshot_count))
pruned = {
    "ooooooooooooooooooooooooo",
    "qqqqqqqqqqqqqqqqqqqqqqqqq",
} if snapshot_count >= 4 else set()
records = [
    {"id":"rrrrrrrrrrrrrrrrrrrrrrrrr","mutable":False,"inUse":False,"size":300,"createdAt":"2026-09-07T00:00:00Z","lastUsedAt":"2026-09-07T00:01:00Z" if mark_count else "2026-09-07T00:00:00Z","usageCount":2 if mark_count else 1,"parents":["ppppppppppppppppppppppppp"],"description":"current result","recordType":"regular","shared":False},
    {"id":"ppppppppppppppppppppppppp","mutable":False,"inUse":False,"size":200,"createdAt":"2026-09-07T00:00:00Z","lastUsedAt":"2026-09-07T00:00:00Z","usageCount":1,"parents":None,"description":"current parent","recordType":"regular","shared":False},
    {"id":"ooooooooooooooooooooooooo","mutable":False,"inUse":False,"size":500,"createdAt":"2026-09-06T00:00:00Z","lastUsedAt":"2026-09-06T00:00:00Z","usageCount":1,"parents":["qqqqqqqqqqqqqqqqqqqqqqqqq"],"description":"obsolete child","recordType":"regular","shared":False},
    {"id":"qqqqqqqqqqqqqqqqqqqqqqqqq","mutable":False,"inUse":False,"size":400,"createdAt":"2026-09-06T00:00:00Z","lastUsedAt":"2026-09-06T00:00:00Z","usageCount":1,"parents":None,"description":"obsolete parent","recordType":"regular","shared":False},
    {"id":"mmmmmmmmmmmmmmmmmmmmmmmmm","mutable":True,"inUse":False,"size":600,"createdAt":"2026-09-05T00:00:00Z","lastUsedAt":"2026-09-05T00:00:00Z","usageCount":1,"parents":None,"description":"current cache mount","recordType":"exec.cachemount","shared":False},
    {"id":"sssssssssssssssssssssssss","mutable":False,"inUse":False,"size":700,"createdAt":"2026-09-04T00:00:00Z","lastUsedAt":"2026-09-04T00:00:00Z","usageCount":1,"parents":None,"description":"shared image record","recordType":"regular","shared":True},
]
records = [record for record in records if record["id"] not in pruned]
if overprune == "1" and snapshot_count == 4:
    records = [record for record in records if record["id"] != "rrrrrrrrrrrrrrrrrrrrrrrrr"]
print(json.dumps(records, separators=(",", ":")))
PY
    ;;
  "buildx prune --builder srx-his --force --filter id="*)
    :
    ;;
  "buildx du --builder default --format json")
    printf '%s\n' \
      '{"ID":"ccccccccccccccccccccccccc","Description":"[builder 4/5] COPY security/openbao/ ./","Reclaimable":true,"Size":"85MB","Type":"regular"}' \
      '{"ID":"u0aeoa8s4tnv4bj2c0cox9glq","Description":"mount / from exec /bin/sh -c CGO_ENABLED=0 go build -trimpath -o /out/bao .","Parents":["ccccccccccccccccccccccccc"],"Reclaimable":true,"Size":"4.577GB","Type":"regular"}' \
      '{"ID":"aaaaaaaaaaaaaaaaaaaaaaaaa","Description":"[builder 2/2] RUN go build -o /out/other .","Reclaimable":true,"Size":"8GB","Type":"regular"}' \
      '{"ID":"bbbbbbbbbbbbbbbbbbbbbbbbb","Description":"mount / from exec /bin/sh -c CGO_ENABLED=0 go build -trimpath -o /out/bao .","Parents":["ccccccccccccccccccccccccc"],"Reclaimable":false,"Size":"4.577GB","Type":"regular"}'
    ;;
  "buildx du"*|"builder du"*) exit 0 ;;
  "system df")
    if [ "${SRX_TEST_DOCKER_DF_HANG:-0}" = 1 ]; then
      sleep 3
    fi
    ;;
esac
EOF
cat > "$fakebin/git" <<'EOF'
#!/usr/bin/env bash
exit 0
EOF
chmod +x "$fakebin/docker" "$fakebin/git"

builder_state="$fixture/builder-state"
mkdir -p "$builder_state"
head -c 65536 /dev/zero > "$builder_state/blob"
periodic_output="$fixture/periodic.out"
PATH="$fakebin:$PATH" \
SRX_TEST_DOCKER_LOG="$log" \
SRX_TEST_RUNNING_TAG="$running" \
SRX_TEST_MOUNTED_DISTRO="$state/runtime-distros/$running" \
SRX_TEST_BUILDER_STATE="$builder_state" \
SRX_REPO_ROOT="$repo_root" \
SRX_STATE_ROOT="$state" \
SRX_BUILD_WORKTREES="$worktrees" \
SRX_GC_WARN_GIB=0 \
  bash ${SRX_GC_TEST_TRACE:+-x} "$repo_root/tools/srx-gc.sh" periodic > "$periodic_output"

# A tag Docker refuses to delete is reported with Docker's own reason instead
# of being silently retried forever; names never built for that tag are not
# failures.
grep -Fq "SRX_GC_IMAGE_DELETE_FAILED image=srx-his/frontend:$orphan" "$periodic_output"
grep -Fq 'container 0123456789ab is using its referenced image' "$periodic_output"
! grep -q 'SRX_GC_IMAGE_DELETE_FAILED.*No such image' "$periodic_output"

# Space is reported as measured, never as Docker's reclaimable estimates.
builder_bytes="$(sed -n 's/^SRX_GC_BUILDER_STATE_BYTES=//p' "$periodic_output")"
[ "${builder_bytes:-0}" -ge 65536 ]
! grep -qi 'reclaimable' "$periodic_output"
! grep -q '^system df' "$log"
! grep -q '^buildx du --builder srx-his' "$log"

# Exact terminal release and orphan image tags are removed. Every authoritative
# or still-usable release identity remains regardless of age.
grep -q "image rm srx-his/frontend:$retired" "$log"
grep -q "image rm srx-his/frontend:$orphan" "$log"
! grep -q "image rm .*:$active" "$log"
! grep -q "image rm .*:$rollback" "$log"
! grep -q "image rm .*:$running" "$log"
! grep -q "image rm .*:$golden" "$log"
! grep -q "image rm .*:$pending" "$log"
[ -d "$state/releases/$active" ]
[ -d "$state/releases/$rollback" ]
[ -d "$state/releases/$running" ]
[ -d "$state/releases/$golden" ]
[ -d "$state/releases/$pending" ]
[ ! -e "$state/releases/$retired" ]
[ "$(find "$state/history" -type f | wc -l)" -eq 2 ]

# Completed contexts are usable cache and survive forever. Only incomplete
# staging directories are eligible.
for root in "$state/cache/frontend-deps" "$state/cache/frontend-build" \
    "$state/cache/maven-contexts"; do
  [ "$(find "$root" -mindepth 1 -maxdepth 1 -type d ! -name '.new.*' | wc -l)" -eq 5 ]
  [ ! -e "$root/.new.stale" ]
  [ -d "$root/.new.live" ]
done

# Runtime copies are mutable derivatives. Keep only the selected or actually
# mounted copies; immutable release distros remain above for rollback/Golden.
[ -d "$state/runtime-distros/$active" ]
[ -d "$state/runtime-distros/$running" ]
[ ! -e "$state/runtime-distros/$rollback" ]
[ ! -e "$state/runtime-distros/$retired" ]
[ ! -e "$state/runtime-distros/$golden" ]
[ ! -e "$state/runtime-distros/$pending" ]
[ ! -e "$state/runtime-distros/.abandoned.tmp" ]
[ ! -e "$state/tmp/srx-superset-workspace.stale" ]
[ -d "$state/tmp/srx-superset-workspace.live" ]

# Dedicated cache is never pruned. The shared/default builder admits only the
# exact, reclaimable OpenBao compile record made unreachable by canonical
# builder selection.
grep -q '^buildx prune --builder default --force --filter id=u0aeoa8s4tnv4bj2c0cox9glq$' "$log"
! grep -q 'aaaaaaaaaaaaaaaaaaaaaaaaa' "$log"
! grep -q 'bbbbbbbbbbbbbbbbbbbbbbbbb' "$log"
! grep -q '^buildx prune --builder srx-his ' "$log"
! grep -Eq '(^| )(container|volume|system) prune' "$log"
! grep -q '^builder prune' "$log"

# Exact-build compaction consumes snapshots made around the real detached
# release build. Its recursive parent closure, shared records and cache mounts
# survive; an untouched obsolete branch is pruned child before parent.
# A new server starts with an empty builder. Its pre-build snapshot is a valid
# empty record set, not an error.
fresh_state="$fixture/fresh-builder-state"
fresh_release=git-bbbbbbbbbbbb-20260923T000000Z-1
fresh_source=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
mkdir -p "$fresh_state/releases" "$fresh_state/cache" "$fresh_state/candidates"
printf '{"releaseId":"%s","sourceRevision":"%s","buildUnits":{"frontend":{"action":"build","executor":"compose","target":"frontend"}}}\n' \
  "$fresh_release" "$fresh_source" > "$fresh_state/candidates/$fresh_release.plan.json"
PATH="$fakebin:$PATH" \
SRX_TEST_DOCKER_LOG="$log" \
SRX_TEST_EMPTY_BUILDER=1 \
SRX_REPO_ROOT="$repo_root" \
SRX_STATE_ROOT="$fresh_state" \
SRX_BUILD_WORKTREES="$worktrees" \
SRX_GC_EXACT_BUILD_INTERNAL=1 \
  bash "$repo_root/tools/srx-gc.sh" cache-capture --lock-held \
    --release "$fresh_release" --source "$fresh_source"
[ "$(cat "$fresh_state/releases/$fresh_release/cache-graph-before.json")" = "[]" ]

cache_repo="$fixture/cache-repo"
cache_state="$fixture/cache-state"
cache_worktrees="$fixture/cache-worktrees"
cache_mark="$fixture/cache-marked"
cache_snapshots="$fixture/cache-snapshots"
cache_release=git-aaaaaaaaaaaa-20260907T000000Z-1
cache_source=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
mkdir -p "$cache_repo/deploy" "$cache_state/cache" \
  "$cache_state/candidates" "$cache_state/releases/$cache_release" "$cache_worktrees"
cp "$repo_root/deploy/local-source-images.txt" "$cache_repo/deploy/local-source-images.txt"
printf '{"releaseId":"%s","sourceRevision":"%s","buildUnits":{"frontend":{"action":"reuse","executor":"compose","target":"frontend"}}}\n' \
  "$cache_release" "$cache_source" > "$cache_state/candidates/$cache_release.plan.json"

: > "$log"
SRX_TEST_CACHE_MARK="$cache_mark" \
SRX_TEST_SNAPSHOT_COUNT="$cache_snapshots" \
PATH="$fakebin:$PATH" \
SRX_TEST_DOCKER_LOG="$log" \
SRX_REPO_ROOT="$cache_repo" \
SRX_STATE_ROOT="$cache_state" \
SRX_BUILD_WORKTREES="$cache_worktrees" \
SRX_GC_EXACT_BUILD_INTERNAL=1 \
  bash "$repo_root/tools/srx-gc.sh" cache-capture --lock-held \
    --release "$cache_release" --source "$cache_source"
printf 'real-build-used-cache\n' > "$cache_mark"
SRX_TEST_CACHE_MARK="$cache_mark" \
SRX_TEST_SNAPSHOT_COUNT="$cache_snapshots" \
PATH="$fakebin:$PATH" \
SRX_TEST_DOCKER_LOG="$log" \
SRX_REPO_ROOT="$cache_repo" \
SRX_STATE_ROOT="$cache_state" \
SRX_BUILD_WORKTREES="$cache_worktrees" \
SRX_GC_EXACT_BUILD_INTERNAL=1 \
  bash "$repo_root/tools/srx-gc.sh" cache-finalize --lock-held \
    --release "$cache_release" --source "$cache_source"

grep -q '^buildx prune --builder srx-his --force --filter id=ooooooooooooooooooooooooo$' "$log"
grep -q '^buildx prune --builder srx-his --force --filter id=qqqqqqqqqqqqqqqqqqqqqqqqq$' "$log"
child_line="$(grep -n 'id=ooooooooooooooooooooooooo' "$log" | cut -d: -f1)"
parent_line="$(grep -n 'id=qqqqqqqqqqqqqqqqqqqqqqqqq' "$log" | cut -d: -f1)"
[ "$child_line" -lt "$parent_line" ]
! grep -q 'id=rrrrrrrrrrrrrrrrrrrrrrrrr' "$log"
! grep -q 'id=ppppppppppppppppppppppppp' "$log"
! grep -q 'id=mmmmmmmmmmmmmmmmmmmmmmmmm' "$log"
! grep -q 'id=sssssssssssssssssssssssss' "$log"
[ "$(cat "$cache_state/cache/current-buildkit-release")" = "$cache_release" ]
python3 - "$cache_state/releases/$cache_release/cache-graph.json" <<'PY'
import json, sys
value = json.load(open(sys.argv[1], encoding="utf-8"))
assert value["releaseId"].startswith("git-aaaaaaaaaaaa-")
assert value["sourceRevision"] == "a" * 40
assert value["touchedRecords"] == 1
assert set(value["recordIds"]) == {
    "rrrrrrrrrrrrrrrrrrrrrrrrr", "ppppppppppppppppppppppppp",
    "mmmmmmmmmmmmmmmmmmmmmmmmm", "sssssssssssssssssssssssss",
}
PY
! grep -q 'cache-mark' "$log"

# If an exact-build record disappears during pruning, verification fails
# closed. Cleanup never runs another build or attempts to regenerate it.
rm -rf "$cache_state"
mkdir -p "$cache_state/cache" "$cache_state/candidates" \
  "$cache_state/releases/$cache_release"
printf '{"releaseId":"%s","sourceRevision":"%s","buildUnits":{"frontend":{"action":"reuse","executor":"compose","target":"frontend"}}}\n' \
  "$cache_release" "$cache_source" > "$cache_state/candidates/$cache_release.plan.json"
rm -f "$cache_mark" "$cache_snapshots"
: > "$log"
SRX_TEST_CACHE_MARK="$cache_mark" \
SRX_TEST_SNAPSHOT_COUNT="$cache_snapshots" \
PATH="$fakebin:$PATH" \
SRX_TEST_DOCKER_LOG="$log" \
SRX_REPO_ROOT="$cache_repo" \
SRX_STATE_ROOT="$cache_state" \
SRX_BUILD_WORKTREES="$cache_worktrees" \
SRX_GC_EXACT_BUILD_INTERNAL=1 \
  bash "$repo_root/tools/srx-gc.sh" cache-capture --lock-held \
    --release "$cache_release" --source "$cache_source"
printf 'real-build-used-cache\n' > "$cache_mark"
set +e
overprune_output="$(SRX_TEST_CACHE_MARK="$cache_mark" \
SRX_TEST_SNAPSHOT_COUNT="$cache_snapshots" \
SRX_TEST_OVERPRUNE=1 \
PATH="$fakebin:$PATH" \
SRX_TEST_DOCKER_LOG="$log" \
SRX_REPO_ROOT="$cache_repo" \
SRX_STATE_ROOT="$cache_state" \
SRX_BUILD_WORKTREES="$cache_worktrees" \
SRX_GC_EXACT_BUILD_INTERNAL=1 \
  bash "$repo_root/tools/srx-gc.sh" cache-finalize --lock-held \
    --release "$cache_release" --source "$cache_source" 2>&1)"
overprune_status=$?
set -e
[ "$overprune_status" -ne 0 ]
grep -Fq 'SRX_GC_EXACT_CACHE_VERIFY=FAIL' <<<"$overprune_output"
grep -Fq '"missingKeptRecords": 1' <<<"$overprune_output"
! grep -Fq 'unbound variable' <<<"$overprune_output"

set +e
invalid_release_output="$(PATH="$fakebin:$PATH" \
  SRX_TEST_DOCKER_LOG="$log" \
  SRX_REPO_ROOT="$cache_repo" \
  SRX_STATE_ROOT="$cache_state" \
  SRX_BUILD_WORKTREES="$cache_worktrees" \
  bash "$repo_root/tools/srx-gc.sh" cache-compact --release ../../outside 2>&1)"
invalid_release_status=$?
set -e
[ "$invalid_release_status" -ne 0 ]
grep -Fq 'invalid exact release ID' <<<"$invalid_release_output"

# First promotion is valid: exact non-release trash cleanup continues, while
# release/image deletion fails closed because no namespace is authoritative.
empty_state="$fixture/empty-state"
empty_worktrees="$fixture/empty-worktrees"
mkdir -p "$empty_state/candidates" "$empty_state/history" \
  "$empty_state/releases/$retired" "$empty_worktrees"
printf 'SRX_RELEASE_TAG=%s\n' "$retired" > "$empty_state/candidates/$retired.env"
: > "$log"
empty_output="$({
  PATH="$fakebin:$PATH" \
  SRX_TEST_DOCKER_LOG="$log" \
  SRX_TEST_RUNNING_TAG="$running" \
  SRX_TEST_MOUNTED_DISTRO="$state/runtime-distros/$running" \
  SRX_REPO_ROOT="$repo_root" \
  SRX_STATE_ROOT="$empty_state" \
  SRX_BUILD_WORKTREES="$empty_worktrees" \
  SRX_GC_WARN_GIB=0 \
    bash "$repo_root/tools/srx-gc.sh" periodic
} 2>&1)"
grep -q 'SRX_GC_RELEASE_CLEANUP_SKIPPED=no-active-release' <<<"$empty_output"
[ -d "$empty_state/releases/$retired" ]
[ -f "$empty_state/candidates/$retired.env" ]
! grep -q '^image rm ' "$log"

# Low-space preflight runs only semantic cleanup and then blocks for root
# expansion; it never gains authority to evict usable cache.
PATH="$fakebin:$PATH" \
SRX_TEST_DOCKER_LOG="$log" \
SRX_TEST_RUNNING_TAG="$running" \
SRX_TEST_MOUNTED_DISTRO="$state/runtime-distros/$running" \
SRX_REPO_ROOT="$repo_root" \
SRX_STATE_ROOT="$empty_state" \
SRX_BUILD_WORKTREES="$empty_worktrees" \
SRX_GC_WARN_GIB=9999 \
SRX_GC_CLEAN_GIB=9999 \
SRX_GC_STOP_GIB=0 \
  bash "$repo_root/tools/srx-gc.sh" preflight >/dev/null

PATH="$fakebin:$PATH" \
SRX_TEST_DOCKER_LOG="$log" \
SRX_TEST_RUNNING_TAG="$running" \
SRX_TEST_MOUNTED_DISTRO="$state/runtime-distros/$running" \
SRX_REPO_ROOT="$repo_root" \
SRX_STATE_ROOT="$empty_state" \
SRX_BUILD_WORKTREES="$empty_worktrees" \
  bash "$repo_root/tools/srx-gc.sh" periodic --dry-run >/dev/null

# Non-waiting cleanup skips an active build; --wait proceeds after release.
# The production owner is Linux-only. Exercise live POSIX lock contention when
# flock exists; Git for Windows retains the exact source assertion and uses a
# no-op fixture only for the remaining platform-neutral GC policy cases.
if [ "$native_flock" = true ]; then
  (
    exec 7>"$empty_state/build.lock"
    flock 7
    sleep 1
  ) &
  holder=$!
  sleep 0.1
  lock_output="$(PATH="$fakebin:$PATH" \
    SRX_TEST_DOCKER_LOG="$log" \
    SRX_TEST_RUNNING_TAG="$running" \
    SRX_TEST_MOUNTED_DISTRO="$state/runtime-distros/$running" \
    SRX_REPO_ROOT="$repo_root" \
    SRX_STATE_ROOT="$empty_state" \
    SRX_BUILD_WORKTREES="$empty_worktrees" \
      bash "$repo_root/tools/srx-gc.sh" periodic)"
  grep -q 'SRX_GC_SKIPPED=active-build' <<<"$lock_output"
  PATH="$fakebin:$PATH" \
    SRX_TEST_DOCKER_LOG="$log" \
    SRX_TEST_RUNNING_TAG="$running" \
    SRX_TEST_MOUNTED_DISTRO="$state/runtime-distros/$running" \
    SRX_REPO_ROOT="$repo_root" \
    SRX_STATE_ROOT="$empty_state" \
    SRX_BUILD_WORKTREES="$empty_worktrees" \
    bash "$repo_root/tools/srx-gc.sh" report --wait >/dev/null
  wait "$holder"
else
  grep -Fq 'flock -n 8' "$repo_root/tools/srx-gc.sh"
  grep -Fq 'flock 8' "$repo_root/tools/srx-gc.sh"
fi

# Docker can block while reading stale metadata. The report's only Docker call
# is bounded, so the informational report cannot hold the lifecycle.
if [ "${OS:-}" = Windows_NT ]; then
  grep -Fq 'timeout "${SRX_GC_DU_TIMEOUT_SECONDS:-30}" \' "$repo_root/tools/srx-gc.sh"
else
  hang_bin="$fixture/hang-bin"
  mkdir -p "$hang_bin"
  cat > "$hang_bin/docker" <<SH
#!/usr/bin/env bash
case "\$*" in "volume inspect"*) sleep 3 ;; esac
exec "$fakebin/docker" "\$@"
SH
  chmod +x "$hang_bin/docker"
  SECONDS=0
  report_output="$(PATH="$hang_bin:$fakebin:$PATH" \
    SRX_TEST_DOCKER_LOG="$log" \
    SRX_TEST_RUNNING_TAG="$running" \
    SRX_TEST_MOUNTED_DISTRO="$state/runtime-distros/$running" \
    SRX_REPO_ROOT="$repo_root" \
    SRX_STATE_ROOT="$empty_state" \
    SRX_BUILD_WORKTREES="$empty_worktrees" \
    SRX_GC_DU_TIMEOUT_SECONDS=1 \
      bash "$repo_root/tools/srx-gc.sh" report --wait)"
  [ "$SECONDS" -lt 3 ]
  grep -Fq 'SRX_GC_BUILDER_STATE_BYTES=0' <<<"$report_output"
fi

if grep -En 'docker (builder|container|volume|system) prune|docker volume rm' "$repo_root/tools/srx-gc.sh"; then
  echo "ERROR: collector contains a forbidden shared/container/volume/global prune" >&2
  exit 1
fi

python3 - "$repo_root/tools/srx-gc.sh" <<'PY'
import pathlib, sys
source = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
body = source.split("compact_recorded_buildkit_cache() {", 1)[1].split("\nprune_build_cache() {", 1)[0]
for forbidden in ("git ", "buildx bake", "srx-compose.sh", "SOURCE_SYNC_LOCK"):
    if forbidden in body:
        raise SystemExit(f"recorded cache compaction invokes forbidden owner: {forbidden}")
PY

python3 - "$repo_root/deploy/build/buildkitd.toml" <<'PY'
import sys
import tomllib

worker = tomllib.load(open(sys.argv[1], "rb"))["worker"]["oci"]
if worker.get("gc") is not False:
    raise SystemExit("BuildKit background GC must not race exact current-graph GC")
if worker.get("gcpolicy"):
    raise SystemExit("generic age, type and disk-pressure GC cannot express current-graph reachability")
PY

echo "SRX_GC_TEST=PASS"
