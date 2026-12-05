#!/usr/bin/env bash
# Bounded SRX HIS build/release garbage collection. Dedicated BuildKit cache
# retention is emitted by one exact detached release build. Cleanup consumes
# that immutable record set and never resolves Git or runs a build. Containers,
# volumes and database state remain outside every eligible namespace.
set -euo pipefail

mode="${1:-report}"
shift || true
lock_held=false
dry_run=false
wait_for_lock=false
release_id=""
source_revision=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --lock-held) lock_held=true ;;
    --dry-run) dry_run=true ;;
    --wait) wait_for_lock=true ;;
    --release)
      shift
      [ "$#" -gt 0 ] || { echo "ERROR: --release requires a value" >&2; exit 2; }
      release_id="$1"
      ;;
    --source)
      shift
      [ "$#" -gt 0 ] || { echo "ERROR: --source requires a value" >&2; exit 2; }
      source_revision="$1"
      ;;
    *) echo "ERROR: unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done
case "$mode" in report|preflight|periodic|post-build|cache-capture|cache-finalize|cache-compact) ;; *)
  echo "Usage: $0 {report|preflight|periodic|post-build|cache-capture|cache-finalize|cache-compact} [--lock-held] [--wait] [--dry-run] [--release ID --source SHA]" >&2
  exit 2
esac
case "$mode" in
  cache-capture|cache-finalize)
    [ "${SRX_GC_EXACT_BUILD_INTERNAL:-}" = 1 ] || {
      echo "ERROR: $mode is exact-build lifecycle-internal" >&2
      exit 78
    }
    [ -n "$release_id" ] && [ -n "$source_revision" ] || {
      echo "ERROR: $mode requires --release and --source" >&2
      exit 2
    }
    ;;
  *)
    [ -z "$source_revision" ] || {
      echo "ERROR: --source is valid only for exact-build capture/finalize" >&2
      exit 2
    }
    ;;
esac

python3() {
  command python3 "$@" | tr -d '\r'
  return "${PIPESTATUS[0]}"
}

REPO_ROOT="${SRX_REPO_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
STATE_ROOT="${SRX_STATE_ROOT:-/opt/srx-his-state}"
BUILD_WORKTREES="${SRX_BUILD_WORKTREES:-/opt/srx-his-build-worktrees}"
BUILDER="${SRX_BUILDX_BUILDER:-srx-his}"
WARN_GIB="${SRX_GC_WARN_GIB:-70}"
CLEAN_GIB="${SRX_GC_CLEAN_GIB:-60}"
STOP_GIB="${SRX_GC_STOP_GIB:-40}"
KEEP_ROLLBACKS="${SRX_GC_KEEP_ROLLBACKS:-1}"

for guarded in "$STATE_ROOT" "$BUILD_WORKTREES"; do
  case "$guarded" in /*) ;; *) echo "ERROR: cleanup path must be absolute: $guarded" >&2; exit 2 ;; esac
  case "$guarded" in /|/opt|/var|/home) echo "ERROR: refusing broad cleanup path: $guarded" >&2; exit 2 ;; esac
done
mkdir -p \
  "$STATE_ROOT/cache" "$STATE_ROOT/candidates" "$STATE_ROOT/history" \
  "$STATE_ROOT/releases" "$STATE_ROOT/runtime-distros" "$STATE_ROOT/tmp" \
  "$BUILD_WORKTREES"

if [ "$lock_held" = false ]; then
  exec 8>"$STATE_ROOT/build.lock"
  if [ "$wait_for_lock" = true ]; then
    flock 8
  elif ! flock -n 8; then
    echo "SRX_GC_SKIPPED=active-build"
    exit 0
  fi
fi

say_run() {
  if [ "$dry_run" = true ]; then
    printf 'DRY_RUN'
    printf ' %q' "$@"
    printf '\n'
  else
    "$@"
  fi
}

free_bytes() {
  df --output=avail -B1 / | tail -1 | tr -d ' '
}

free_gib() {
  local available
  available="$(free_bytes)"
  printf '%s\n' "$((available / 1024 / 1024 / 1024))"
}

read_tag() {
  local file="$1"
  [ -f "$file" ] || return 0
  sed -n 's/^SRX_RELEASE_TAG=//p' "$file" | tail -1 | tr -d '\r'
}

read_env_value() {
  local file="$1" key="$2"
  [ -f "$file" ] || return 0
  sed -n "s/^${key}=//p" "$file" | tail -1
}

remove_tree() {
  local path="$1" parent="$2"
  case "$path" in "$parent"/*) ;; *) echo "ERROR: unsafe tree target: $path" >&2; return 1 ;; esac
  [ -d "$path" ] || return 0
  if [ "$dry_run" = true ]; then
    echo "DRY_RUN delete-tree $path"
  else
    find "$path" -xdev -depth -delete
  fi
}

cleanup_worktrees() {
  local path
  shopt -s nullglob
  for path in "$BUILD_WORKTREES"/*; do
    [ -d "$path" ] || continue
    if [ "$dry_run" = true ]; then
      echo "DRY_RUN git-worktree-remove $path"
    else
      git -C "$REPO_ROOT" worktree remove --force "$path" >/dev/null 2>&1 || remove_tree "$path" "$BUILD_WORKTREES"
    fi
  done
  [ "$dry_run" = true ] || git -C "$REPO_ROOT" worktree prune --expire now
}

cleanup_contexts() {
  local root path
  # Completed contexts are content-addressed and remain valid whenever their
  # exact input returns. Only abandoned atomic staging directories are trash.
  # The build lock proves that no producer is active while this runs.
  for root in "$STATE_ROOT/cache/frontend-deps" "$STATE_ROOT/cache/frontend-build" \
      "$STATE_ROOT/cache/maven-contexts"; do
    [ -d "$root" ] || continue
    while IFS= read -r path; do
      [ -n "$path" ] && remove_tree "$path" "$root"
    done < <(find "$root" -mindepth 1 -maxdepth 1 -type d -name '.new.*' -mmin +60 -print)
  done
}

declare -A protected=()
declare -A retired=()
active_release_tag=""
protect_tag() {
  if [ -n "${1:-}" ]; then
    protected["$1"]=1
  fi
  return 0
}

load_retired_tags() {
  local tag
  while IFS= read -r tag; do
    [ -n "$tag" ] && retired["$tag"]=1
  done < <(python3 - "$STATE_ROOT/releases" <<'PY'
import json
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
manifests = {}
for path in root.glob("git-*/manifest.json"):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        continue
    release = value.get("releaseId")
    if isinstance(release, str) and release:
        manifests[release] = value

def reaches_ready_successor(release, seen):
    if release in seen:
        return False
    value = manifests.get(release) or {}
    successor = value.get("supersededBy")
    if not isinstance(successor, str) or not successor:
        return False
    next_value = manifests.get(successor) or {}
    if (next_value.get("lifecycle") or {}).get("status") == "ready":
        return True
    if next_value.get("status") != "superseded":
        return False
    return reaches_ready_successor(successor, seen | {release})

for release, value in sorted(manifests.items()):
    if value.get("status") == "superseded" and reaches_ready_successor(release, set()):
        print(release)
PY
)
}

load_protected_tags() {
  local file count=0
  load_retired_tags
  active_release_tag="$(read_tag "$STATE_ROOT/active-release.env")"
  protect_tag "$active_release_tag"
  while IFS= read -r file; do
    [ -n "$file" ] || continue
    if [ "$count" -lt "$KEEP_ROLLBACKS" ]; then
      protect_tag "$(read_tag "$file")"
    fi
    count=$((count + 1))
  done < <(find "$STATE_ROOT/history" -maxdepth 1 -type f -name 'active-*.env' -printf '%T@ %p\n' 2>/dev/null | sort -nr | cut -d' ' -f2-)
  # Every complete candidate remains deployable and is protected regardless of
  # age. Only a manifest-proven superseded release with a ready successor may
  # fall through to exact cleanup.
  while IFS= read -r file; do
    local candidate_tag
    candidate_tag="$(read_tag "$file")"
    if [ -f "$STATE_ROOT/releases/$candidate_tag/manifest.json" ] \
        && [ -z "${retired[$candidate_tag]:-}" ]; then
      protect_tag "$candidate_tag"
    fi
  done < <(find "$STATE_ROOT/candidates" -maxdepth 1 -type f -name '*.env' -print 2>/dev/null)

  # Accepted/publishing golden receipts protect their exact local release even
  # after it is no longer active or inside the ordinary rollback window.
  while IFS= read -r file; do
    [ -n "$file" ] || continue
    protect_tag "$(python3 - "$file" <<'PY'
import json, pathlib, sys
try:
    print(json.loads(pathlib.Path(sys.argv[1]).read_text()).get("releaseId", ""))
except (OSError, ValueError):
    pass
PY
)"
  done < <(find "$STATE_ROOT/golden" -maxdepth 1 -type f -name 'golden-v*.json' -print 2>/dev/null)

  # A running immutable namespace is never eligible, even if release metadata
  # was lost or is temporarily absent during first promotion.
  while IFS= read -r image; do
    case "$image" in
      srx-his/*:git-*) protect_tag "${image##*:}" ;;
    esac
  done < <(docker ps --format '{{.Image}}' 2>/dev/null || true)
}

remove_release_images() {
  local tag="$1" name error
  while IFS= read -r name || [ -n "$name" ]; do
    name="${name%$'\r'}"
    case "$name" in ''|'#'*) continue ;; esac
    if [ "$dry_run" = true ]; then
      say_run docker image rm "srx-his/$name:$tag"
    elif ! error="$(docker image rm "srx-his/$name:$tag" 2>&1 >/dev/null)"; then
      # Not every image name exists for every release tag. Any other refusal
      # is reported with Docker's reason; a silent failure would repeat on
      # every run while the space is never reclaimed.
      case "$error" in
        *"No such image"*) ;;
        *) echo "SRX_GC_IMAGE_DELETE_FAILED image=srx-his/$name:$tag error=${error//$'\n'/ }" ;;
      esac
    fi
  done < "$REPO_ROOT/deploy/local-source-images.txt"
}

remove_release_artifacts() {
  local tag="$1" reason="$2"
  echo "SRX_GC_RELEASE_DELETE tag=$tag reason=$reason"
  say_run rm -f -- "$STATE_ROOT/candidates/$tag.env" \
    "$STATE_ROOT/candidates/$tag.env.tmp" "$STATE_ROOT/candidates/$tag.plan.json"
  remove_tree "$STATE_ROOT/releases/$tag" "$STATE_ROOT/releases"
  remove_release_images "$tag"
}

cleanup_release_state() {
  local file tag path
  load_protected_tags

  # Before the first complete promotion there is no authoritative namespace.
  # Fail closed: clean worktrees and build caches, but never guess which image
  # tags are disposable.
  if [ -z "$active_release_tag" ]; then
    echo "SRX_GC_RELEASE_CLEANUP_SKIPPED=no-active-release"
    return 0
  fi

  # A candidate receipt without its completed manifest is not deployable. The
  # exclusive build lock proves it is not still being formed.
  while IFS= read -r file; do
    tag="$(read_tag "$file")"
    [ -n "$tag" ] || continue
    [ -n "${protected[$tag]:-}" ] && continue
    if [ ! -f "$STATE_ROOT/releases/$tag/manifest.json" ]; then
      remove_release_artifacts "$tag" missing-manifest
    fi
  done < <(find "$STATE_ROOT/candidates" -maxdepth 1 -type f -name '*.env' -print 2>/dev/null)

  shopt -s nullglob
  for path in "$STATE_ROOT"/releases/git-*; do
    [ -d "$path" ] || continue
    tag="${path##*/}"
    [ -n "${protected[$tag]:-}" ] && continue
    if [ -n "${retired[$tag]:-}" ]; then
      remove_release_artifacts "$tag" superseded-ready-successor
    elif [ ! -f "$path/manifest.json" ]; then
      remove_release_artifacts "$tag" missing-manifest
    fi
  done

  # Remove only exact SRX immutable tags whose state is terminal or cannot ever
  # be deployed because no release manifest exists. BuildKit cache references
  # remain independent; Docker itself preserves every referenced shared layer.
  if mapfile -t image_tags < <(docker image ls --format '{{.Tag}}' --filter 'reference=srx-his/*:git-*' 2>/dev/null | sort -u); then
    for tag in "${image_tags[@]}"; do
      tag="${tag%$'\r'}"
      [ -n "${protected[$tag]:-}" ] && continue
      if [ -n "${retired[$tag]:-}" ]; then
        remove_release_images "$tag"
      elif [ ! -f "$STATE_ROOT/releases/$tag/manifest.json" ]; then
        echo "SRX_GC_IMAGE_DELETE tag=$tag reason=missing-release-manifest"
        remove_release_images "$tag"
      fi
    done
  fi
}

declare -A mounted_paths=()
mount_inventory_loaded=false
current_cache_work=""

load_mounted_paths() {
  local container_id container_output output source
  local -a container_ids
  [ "$mount_inventory_loaded" = false ] || return 0
  if ! container_output="$(docker ps -aq 2>/dev/null)"; then
    return 1
  fi
  container_ids=()
  while IFS= read -r source; do
    [ -n "$source" ] && container_ids+=("$source")
  done <<<"$container_output"
  for container_id in "${container_ids[@]}"; do
    if ! output="$(docker inspect --format '{{range .Mounts}}{{println .Source}}{{end}}' \
        "$container_id" 2>/dev/null)"; then
      # A container may disappear between `docker ps` and `docker inspect`.
      # Ignore that normal race, but fail closed if an extant container cannot
      # be inspected because its mount state would then be unknown.
      docker inspect "$container_id" >/dev/null 2>&1 || continue
      return 1
    fi
    while IFS= read -r source; do
      [ -n "$source" ] || continue
      mounted_paths["$(readlink -m -- "$source")"]=1
    done <<<"$output"
  done
  mount_inventory_loaded=true
}

path_is_mounted() {
  local target source
  target="$(readlink -m -- "$1")"
  for source in "${!mounted_paths[@]}"; do
    case "$source" in "$target"|"$target"/*) return 0 ;; esac
  done
  return 1
}

path_has_process_reference() {
  python3 - "$1" <<'PY'
import os
import pathlib
import sys

target = pathlib.Path(sys.argv[1]).resolve()
for proc in pathlib.Path("/proc").glob("[0-9]*"):
    links = [proc / "cwd", proc / "root"]
    try:
        links.extend((proc / "fd").iterdir())
    except OSError:
        pass
    for link in links:
        try:
            value = pathlib.Path(os.path.realpath(link))
            if value == target or target in value.parents:
                raise SystemExit(0)
        except (OSError, RuntimeError):
            continue
raise SystemExit(1)
PY
}

cleanup_runtime_distros() {
  local root="$STATE_ROOT/runtime-distros" active_runtime path
  [ -n "$active_release_tag" ] || {
    echo "SRX_GC_RUNTIME_CLEANUP_SKIPPED=no-active-release"
    return 0
  }
  active_runtime="$(read_env_value "$STATE_ROOT/active-release.env" DISTRO_PATH)"
  [ -n "$active_runtime" ] || active_runtime="$root/$active_release_tag"
  active_runtime="$(readlink -m -- "$active_runtime")"
  if ! load_mounted_paths; then
    echo "SRX_GC_RUNTIME_CLEANUP_SKIPPED=mount-inventory-unavailable"
    return 0
  fi
  while IFS= read -r -d '' path; do
    [ "$(readlink -m -- "$path")" = "$active_runtime" ] && continue
    path_is_mounted "$path" && continue
    echo "SRX_GC_RUNTIME_DISTRO_DELETE path=$path reason=inactive-unmounted-copy"
    remove_tree "$path" "$root"
  done < <(find "$root" -mindepth 1 -maxdepth 1 -type d -print0)
}

cleanup_state_tmp() {
  local root="$STATE_ROOT/tmp" path
  load_mounted_paths || {
    echo "SRX_GC_STATE_TMP_CLEANUP_SKIPPED=mount-inventory-unavailable"
    return 0
  }
  while IFS= read -r -d '' path; do
    path_is_mounted "$path" && continue
    path_has_process_reference "$path" && continue
    echo "SRX_GC_STATE_TMP_DELETE path=$path reason=abandoned-unreferenced-workspace"
    remove_tree "$path" "$root"
  done < <(find "$root" -mindepth 1 -maxdepth 1 -type d \
    -name 'srx-superset-workspace.*' -mmin +60 -print0)
}

legacy_openbao_default_cache_records() {
  docker buildx du --builder default --format json 2>/dev/null | python3 -c '
import json
import re
import sys

records = []
for line in sys.stdin:
    try:
        records.append(json.loads(line))
    except ValueError:
        continue
by_id = {record.get("ID"): record for record in records if record.get("ID")}

def has_openbao_source_parent(record):
    pending = list(record.get("Parents") or [])
    seen = set()
    while pending:
        parent_id = pending.pop()
        if parent_id in seen:
            continue
        seen.add(parent_id)
        parent = by_id.get(parent_id) or {}
        if "COPY security/openbao/ ./" in (parent.get("Description") or ""):
            return True
        pending.extend(parent.get("Parents") or [])
    return False

for record in records:
    description = record.get("Description") or ""
    record_id = record.get("ID") or ""
    if not record.get("Reclaimable") or not re.fullmatch(r"[a-z0-9]{25}", record_id):
        continue
    if has_openbao_source_parent(record) and re.search(r"\bCGO_ENABLED=0 go build\b", description) and re.search(r"(?:^|\s)-o /out/bao(?:\s|$)", description):
        size = record.get("Size", "unknown")
        print(f"{record_id}\t{size}")
' 2>/dev/null
}

buildkit_records_snapshot() {
  local output="$1" builder_container="buildx_buildkit_${BUILDER}0" temporary
  temporary="$output.tmp"
  docker exec "$builder_container" buildctl du --verbose --format '{{json .}}' > "$temporary"
  python3 - "$temporary" <<'PY'
import json
import pathlib
import re
import sys

path = pathlib.Path(sys.argv[1])
records = json.loads(path.read_text(encoding="utf-8"))
# A freshly created builder (a new server, or after its state was removed)
# reports no records as null; that is a valid empty snapshot.
if records is None:
    records = []
    path.write_text("[]", encoding="utf-8")
if not isinstance(records, list):
    raise SystemExit("BuildKit returned an invalid cache record list")
seen = set()
for record in records:
    record_id = record.get("id")
    if not isinstance(record_id, str) or not re.fullmatch(r"[a-z0-9]{25}", record_id):
        raise SystemExit(f"invalid BuildKit cache record ID: {record_id!r}")
    if record_id in seen:
        raise SystemExit(f"duplicate BuildKit cache record ID: {record_id}")
    seen.add(record_id)
PY
  mv "$temporary" "$output"
}

cache_graph_file() {
  local selected_release="$1"
  printf '%s/releases/%s/cache-graph.json\n' "$STATE_ROOT" "$selected_release"
}

validate_release_id_shape() {
  [[ "$1" =~ ^git-[0-9a-f]{12}-[A-Za-z0-9._-]+$ ]] || {
    echo "ERROR: invalid exact release ID: $1" >&2
    return 2
  }
}

validate_exact_build_identity() {
  validate_release_id_shape "$release_id" || return $?
  local plan="$STATE_ROOT/candidates/$release_id.plan.json"
  python3 - "$plan" "$release_id" "$source_revision" <<'PY'
import json
import pathlib
import re
import sys

path = pathlib.Path(sys.argv[1])
release, source = sys.argv[2:]
if not re.fullmatch(r"git-[0-9a-f]{12}-[A-Za-z0-9._-]+", release):
    raise SystemExit(f"invalid exact release ID: {release}")
if not re.fullmatch(r"[0-9a-f]{40}", source):
    raise SystemExit(f"invalid exact source revision: {source}")
value = json.loads(path.read_text(encoding="utf-8"))
if value.get("releaseId") != release or value.get("sourceRevision") != source:
    raise SystemExit("exact cache identity does not match its release plan")
if not value.get("buildUnits"):
    raise SystemExit("exact release plan contains no build units")
PY
}

capture_exact_buildkit_cache() {
  local before
  validate_exact_build_identity
  before="$STATE_ROOT/releases/$release_id/cache-graph-before.json"
  mkdir -p "$(dirname "$before")"
  buildkit_records_snapshot "$before"
  echo "SRX_GC_EXACT_CACHE_CAPTURE=PASS release=$release_id source=$source_revision"
}

record_exact_buildkit_cache() {
  local before after graph pointer pointer_tmp
  validate_exact_build_identity
  before="$STATE_ROOT/releases/$release_id/cache-graph-before.json"
  after="$STATE_ROOT/releases/$release_id/cache-graph-after.json"
  graph="$(cache_graph_file "$release_id")"
  [ -f "$before" ] || {
    echo "ERROR: exact-build cache capture is absent for $release_id" >&2
    return 1
  }
  buildkit_records_snapshot "$after"
  python3 - "$before" "$after" "$graph" \
      "$STATE_ROOT/candidates/$release_id.plan.json" \
      "$release_id" "$source_revision" "$BUILDER" <<'PY'
import datetime as dt
import json
import os
import pathlib
import sys
import tempfile

before_path, after_path, graph_path, plan_path = map(pathlib.Path, sys.argv[1:5])
release, source, builder = sys.argv[5:]
before = {record["id"]: record for record in json.loads(before_path.read_text())}
after = {record["id"]: record for record in json.loads(after_path.read_text())}
plan = json.loads(plan_path.read_text(encoding="utf-8"))
if plan.get("releaseId") != release or plan.get("sourceRevision") != source:
    raise SystemExit("cache graph identity does not match exact release plan")
touched = {
    record_id
    for record_id, record in after.items()
    if record_id not in before
    or record.get("usageCount", 0) > before[record_id].get("usageCount", 0)
    or record.get("lastUsedAt") != before[record_id].get("lastUsedAt")
}
if not touched:
    raise SystemExit("exact release build touched no BuildKit records")
keep = set(touched)
keep.update(
    record_id
    for record_id, record in after.items()
    if record.get("inUse") or record.get("shared")
    or record.get("recordType") == "exec.cachemount"
)
pending = list(keep)
while pending:
    record_id = pending.pop()
    record = after.get(record_id)
    if record is None:
        raise SystemExit(f"kept BuildKit record is absent: {record_id}")
    for parent in record.get("parents") or []:
        if parent not in after:
            raise SystemExit(f"BuildKit record {record_id} has absent parent {parent}")
        if parent not in keep:
            keep.add(parent)
            pending.append(parent)
value = {
    "schemaVersion": 1,
    "releaseId": release,
    "sourceRevision": source,
    "builder": builder,
    "createdAt": dt.datetime.now(dt.timezone.utc).isoformat(),
    "totalRecords": len(after),
    "touchedRecords": len(touched),
    "keptRecords": len(keep),
    "recordIds": sorted(keep),
}
graph_path.parent.mkdir(parents=True, exist_ok=True)
fd, temporary = tempfile.mkstemp(prefix=f".{graph_path.name}.", dir=graph_path.parent)
try:
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, graph_path)
finally:
    if os.path.exists(temporary):
        os.unlink(temporary)
PY
  rm -f -- "$before" "$after"
  pointer="$STATE_ROOT/cache/current-buildkit-release"
  pointer_tmp="$pointer.tmp"
  printf '%s\n' "$release_id" > "$pointer_tmp"
  mv "$pointer_tmp" "$pointer"
  echo "SRX_GC_EXACT_CACHE_GRAPH=PASS release=$release_id source=$source_revision"
}

resolve_recorded_cache_graph() {
  local selected_release="$release_id" graph
  if [ -z "$selected_release" ]; then
    [ -f "$STATE_ROOT/cache/current-buildkit-release" ] || return 3
    selected_release="$(head -n1 "$STATE_ROOT/cache/current-buildkit-release")"
  fi
  validate_release_id_shape "$selected_release" || return $?
  graph="$(cache_graph_file "$selected_release")"
  [ -f "$graph" ] || return 3
  python3 - "$graph" "$selected_release" "$BUILDER" <<'PY'
import json
import pathlib
import re
import sys

path = pathlib.Path(sys.argv[1])
release, builder = sys.argv[2:]
value = json.loads(path.read_text(encoding="utf-8"))
if value.get("releaseId") != release or value.get("builder") != builder:
    raise SystemExit("recorded cache graph identity mismatch")
if not re.fullmatch(r"[0-9a-f]{40}", value.get("sourceRevision", "")):
    raise SystemExit("recorded cache graph source revision is invalid")
records = value.get("recordIds")
if not isinstance(records, list) or not records:
    raise SystemExit("recorded cache graph contains no retained records")
if len(records) != len(set(records)) or any(
    not isinstance(record, str) or not re.fullmatch(r"[a-z0-9]{25}", record)
    for record in records
):
    raise SystemExit("recorded cache graph contains invalid record IDs")
print(path)
PY
}

plan_recorded_cache_sweep() {
  local graph="$1" current="$2" plan="$3" summary="$4"
  python3 - "$graph" "$current" "$plan" "$summary" <<'PY'
import collections
import json
import pathlib
import sys

graph_path, current_path, plan_path, summary_path = map(pathlib.Path, sys.argv[1:])
graph = json.loads(graph_path.read_text(encoding="utf-8"))
current = {record["id"]: record for record in json.loads(current_path.read_text())}
recorded = set(graph["recordIds"])
missing = recorded - current.keys()
if missing:
    raise SystemExit(
        "exact-build cache records are already absent; refusing further deletion: "
        + ",".join(sorted(missing)[:10])
    )
keep = set(recorded)
keep.update(
    record_id
    for record_id, record in current.items()
    if record.get("inUse") or record.get("shared")
    or record.get("recordType") == "exec.cachemount"
)
pending = list(keep)
while pending:
    record_id = pending.pop()
    for parent in current[record_id].get("parents") or []:
        if parent not in current:
            raise SystemExit(f"BuildKit record {record_id} has absent parent {parent}")
        if parent not in keep:
            keep.add(parent)
            pending.append(parent)
eligible_types = {"regular", "source.local", "frontend"}
delete = {
    record_id
    for record_id, record in current.items()
    if record_id not in keep
    and record.get("recordType") in eligible_types
    and not record.get("inUse")
    and not record.get("shared")
}
children = collections.defaultdict(set)
for child_id, record in current.items():
    for parent in record.get("parents") or []:
        children[parent].add(child_id)
remaining = set(delete)
ordered = []
while remaining:
    leaves = sorted(record_id for record_id in remaining if not (children[record_id] & remaining))
    if not leaves:
        raise SystemExit("BuildKit cache parent graph contains a cycle")
    ordered.extend(leaves)
    remaining.difference_update(leaves)
with plan_path.open("w", encoding="utf-8") as stream:
    for record_id in ordered:
        record = current[record_id]
        stream.write(f"{record_id}\t{int(record.get('size') or 0)}\t{record.get('recordType')}\n")
summary = {
    "releaseId": graph["releaseId"],
    "sourceRevision": graph["sourceRevision"],
    "totalRecords": len(current),
    "keptRecords": len(keep),
    "deleteRecords": len(delete),
    "deleteBytes": sum(int(current[record_id].get("size") or 0) for record_id in delete),
    "deleteByType": dict(sorted(collections.Counter(current[record_id].get("recordType") for record_id in delete).items())),
}
summary_path.write_text(json.dumps(summary, sort_keys=True) + "\n", encoding="utf-8")
PY
}

verify_recorded_cache_sweep() {
  local graph="$1" plan="$2" current="$3" summary="$4"
  python3 - "$graph" "$plan" "$current" "$summary" <<'PY'
import json
import pathlib
import sys

graph_path, plan_path, current_path, summary_path = map(pathlib.Path, sys.argv[1:])
recorded = set(json.loads(graph_path.read_text(encoding="utf-8"))["recordIds"])
planned = {line.split("\t", 1)[0] for line in plan_path.read_text().splitlines() if line}
current = {record["id"] for record in json.loads(current_path.read_text())}
remaining = planned & current
missing = recorded - current
result = {
    "plannedRecords": len(planned),
    "removedRecords": len(planned - current),
    "remainingRecords": len(remaining),
    "missingKeptRecords": len(missing),
}
summary_path.write_text(json.dumps(result, sort_keys=True) + "\n", encoding="utf-8")
if remaining:
    raise SystemExit("exact BuildKit sweep left planned records present: " + ",".join(sorted(remaining)[:10]))
if missing:
    raise SystemExit("exact-build cache records disappeared during sweep: " + ",".join(sorted(missing)[:10]))
PY
}

compact_recorded_buildkit_cache() {
  local graph work current plan summary post verification
  local record_id record_size record_type planned=0 planned_bytes=0
  local graph_status=0
  local builder_container="buildx_buildkit_${BUILDER}0"
  docker buildx inspect "$BUILDER" >/dev/null 2>&1 || {
    echo "ERROR: dedicated builder not found: $BUILDER" >&2
    return 1
  }
  docker inspect "$builder_container" >/dev/null 2>&1 || {
    echo "ERROR: dedicated builder container not found: $builder_container" >&2
    return 1
  }
  set +e
  graph="$(resolve_recorded_cache_graph)"
  graph_status=$?
  set -e
  case "$graph_status" in
    0) ;;
    3)
      echo "SRX_GC_CACHE_COMPACT_SKIPPED=no-recorded-exact-build"
      return 0
      ;;
    *) return "$graph_status" ;;
  esac
  work="$(mktemp -d "$STATE_ROOT/cache/.exact-buildkit-graph.XXXXXX")"
  current_cache_work="$work"
  current="$work/current.json"
  plan="$work/delete.tsv"
  summary="$work/summary.json"
  post="$work/post.json"
  verification="$work/verification.json"
  cleanup_current_cache_work() {
    [ -n "$current_cache_work" ] && [ -d "$current_cache_work" ] \
      && find "$current_cache_work" -xdev -depth -delete
  }
  trap cleanup_current_cache_work EXIT INT TERM
  buildkit_records_snapshot "$current"
  plan_recorded_cache_sweep "$graph" "$current" "$plan" "$summary"
  read -r planned planned_bytes < <(python3 - "$summary" <<'PY'
import json, sys
value = json.load(open(sys.argv[1], encoding="utf-8"))
print(value["deleteRecords"], value["deleteBytes"])
PY
  )
  echo "SRX_GC_EXACT_CACHE_PLAN=$(tr -d '\n' < "$summary")"
  while IFS=$'\t' read -r record_id record_size record_type; do
    [ -n "$record_id" ] || continue
    echo "SRX_GC_CACHE_DELETE builder=$BUILDER id=$record_id size=$record_size type=$record_type reason=outside-recorded-exact-build"
    say_run docker buildx prune --builder "$BUILDER" --force --filter "id=$record_id"
  done < "$plan"
  if [ "$dry_run" = true ]; then
    echo "SRX_GC_EXACT_CACHE_COMPACT=DRY_RUN records=$planned bytes=$planned_bytes"
  else
    buildkit_records_snapshot "$post"
    if ! verify_recorded_cache_sweep "$graph" "$plan" "$post" "$verification"; then
      echo "SRX_GC_EXACT_CACHE_VERIFY=FAIL $(tr -d '\n' < "$verification")" >&2
      return 1
    fi
    echo "SRX_GC_EXACT_CACHE_VERIFY=PASS $(tr -d '\n' < "$verification")"
    echo "SRX_GC_EXACT_CACHE_COMPACT=PASS records=$planned bytes=$planned_bytes"
  fi
  trap - EXIT INT TERM
  cleanup_current_cache_work
  current_cache_work=""
}

prune_build_cache() {
  local record_id record_size
  # Builder configuration belongs to the exact build startup, not cleanup.
  # Here we only inspect the already-selected dedicated builder and retain its
  # recorded graph. The shared default builder remains eligible solely for the
  # exact OpenBao compile record made unreachable by secrets-control.sh.
  if docker buildx inspect "$BUILDER" >/dev/null 2>&1; then
    echo "SRX_GC_BUILDER=$BUILDER"
    echo "SRX_GC_BUILDER_CACHE=recorded-exact-build"
  else
    echo "ERROR: dedicated builder not found: $BUILDER" >&2
    return 1
  fi
  if ! docker buildx inspect default >/dev/null 2>&1; then
    echo "SRX_GC_SHARED_DEFAULT_BUILDER_SKIPPED=not-found"
    return 0
  fi
  while IFS=$'\t' read -r record_id record_size; do
    [ -n "$record_id" ] || continue
    echo "SRX_GC_CACHE_DELETE builder=default id=$record_id size=$record_size reason=retired-openbao-builder-route"
    say_run docker buildx prune --builder default --force --filter "id=$record_id"
  done < <(legacy_openbao_default_cache_records)
}

report_path_bytes() {
  local label="$1" path="$2" bytes=0 output
  if [ -e "$path" ]; then
    if ! output="$(timeout "${SRX_GC_DU_TIMEOUT_SECONDS:-30}" \
        du -sx -B1 -- "$path" 2>/dev/null)"; then
      echo "$label=unavailable-scan-timeout"
      return 0
    fi
    bytes="${output%%[[:space:]]*}"
  fi
  echo "$label=${bytes:-0}"
}

report() {
  local free root_total root_used root_available
  free="$(free_gib)"
  read -r root_total root_used root_available \
    < <(df --output=size,used,avail -B1 / | tail -1)
  echo "SRX_GC_ROOT_TOTAL_BYTES=$root_total"
  echo "SRX_GC_ROOT_USED_BYTES=$root_used"
  echo "SRX_GC_ROOT_AVAILABLE_BYTES=$root_available"
  echo "SRX_GC_FREE_GIB=$free"
  echo "SRX_GC_WARN_GIB=$WARN_GIB"
  echo "SRX_GC_CLEAN_GIB=$CLEAN_GIB"
  echo "SRX_GC_STOP_GIB=$STOP_GIB"
  # Docker's reclaimable/size estimates do not match the space a prune
  # actually frees, so only measured bytes are reported.
  local builder_state
  builder_state="$(timeout "${SRX_GC_DU_TIMEOUT_SECONDS:-30}" \
    docker volume inspect --format '{{.Mountpoint}}' \
    "buildx_buildkit_${BUILDER}0_state" 2>/dev/null || true)"
  if [ -n "$builder_state" ]; then
    report_path_bytes SRX_GC_BUILDER_STATE_BYTES "$builder_state"
  else
    echo "SRX_GC_BUILDER_STATE_BYTES=0"
  fi
  report_path_bytes SRX_GC_RELEASE_BYTES "$STATE_ROOT/releases"
  report_path_bytes SRX_GC_RUNTIME_DISTRO_BYTES "$STATE_ROOT/runtime-distros"
  report_path_bytes SRX_GC_CONTEXT_BYTES "$STATE_ROOT/cache"
  report_path_bytes SRX_GC_STATE_TMP_BYTES "$STATE_ROOT/tmp"
  echo "SRX_GC_SHARED_DEFAULT_BUILDER=exact-openbao-records-only"
}

run_bounded_cleanup() {
  cleanup_worktrees
  cleanup_contexts
  cleanup_release_state
  cleanup_runtime_distros
  cleanup_state_tmp
  prune_build_cache
}

case "$mode" in
  report)
    report
    ;;
  periodic|post-build)
    before_bytes="$(free_bytes)"
    run_bounded_cleanup
    if [ "$mode" = periodic ] && [ "$dry_run" = false ] \
        && [ "$(free_gib)" -lt "$WARN_GIB" ]; then
      compact_recorded_buildkit_cache
    fi
    after_bytes="$(free_bytes)"
    echo "SRX_GC_NET_FREED_BYTES=$((after_bytes - before_bytes))"
    report
    ;;
  preflight)
    before="$(free_gib)"
    [ "$before" -ge "$WARN_GIB" ] || echo "WARNING: only ${before}GiB free before build" >&2
    if [ "$before" -lt "$CLEAN_GIB" ]; then
      run_bounded_cleanup
    else
      cleanup_worktrees
      cleanup_contexts
      cleanup_release_state
      cleanup_runtime_distros
      cleanup_state_tmp
    fi
    after="$(free_gib)"
    if [ "$after" -lt "$STOP_GIB" ]; then
      echo "ERROR: refusing build with only ${after}GiB free; requires ${STOP_GIB}GiB" >&2
      exit 88
    fi
    echo "SRX_BUILD_FREE_GIB=$after"
    ;;
  cache-compact)
    before_bytes="$(free_bytes)"
    compact_recorded_buildkit_cache
    after_bytes="$(free_bytes)"
    echo "SRX_GC_NET_FREED_BYTES=$((after_bytes - before_bytes))"
    report
    ;;
  cache-capture)
    capture_exact_buildkit_cache
    ;;
  cache-finalize)
    record_exact_buildkit_cache
    compact_recorded_buildkit_cache
    ;;
esac
