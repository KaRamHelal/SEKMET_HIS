#!/usr/bin/env bash
# Git modes, not the current filesystem's chmod state, define executable files in
# clean build contexts. Every pinned import owner is represented in the mode
# manifest, including owners whose upstream tree has no executable file.
set -uo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

manifest="import-executable-modes.tsv"
import_manifest="import-manifest.csv"
if [ ! -f "$manifest" ]; then
  echo "source executable-mode check FAILS: missing $manifest" >&2
  exit 1
fi

rc=0
declared_owners="$(mktemp)"
mode_owners="$(mktemp)"
trap 'rm -f "$declared_owners" "$mode_owners"' EXIT
declare -A tracked_modes=()
while IFS=$'\t' read -r metadata path; do
  tracked_modes["$path"]="${metadata%% *}"
done < <(git ls-files --stage)
python3 - "$import_manifest" <<'PY' | tr -d '\r' >"$declared_owners"
import csv, sys
with open(sys.argv[1], newline="", encoding="utf-8") as stream:
    for row in csv.DictReader(stream):
        if row.get("target_path"):
            print(row["target_path"])
PY

while IFS=$'\t' read -r target relative extra; do
  case "$target" in ''|'# '*) continue ;; esac
  if [ -n "${extra:-}" ] || [ -z "${relative:-}" ]; then
    printf '  FORMAT    invalid executable-mode row for %s\n' "$target" >&2
    rc=1
    continue
  fi
  printf '%s\n' "$target" >>"$mode_owners"
  [ "$relative" = "-" ] && continue
  path="$target/$relative"
  mode="${tracked_modes[$path]:-}"
  if [ "$mode" = "100755" ]; then
    :
  else
    printf '  MODE      %s expected=100755 actual=%s\n' \
      "$path" "${mode:-absent}" >&2
    rc=1
  fi
done <"$manifest"

sort -u "$mode_owners" -o "$mode_owners"
missing_owners="$(comm -23 <(sort -u "$declared_owners") "$mode_owners")"
extra_owners="$(comm -13 <(sort -u "$declared_owners") "$mode_owners")"
if [ -n "$missing_owners" ]; then
  printf '  OWNERS    missing executable-mode metadata:\n%s\n' "$missing_owners" >&2
  rc=1
fi
if [ -n "$extra_owners" ]; then
  printf '  OWNERS    unknown executable-mode metadata:\n%s\n' "$extra_owners" >&2
  rc=1
fi

if [ "$rc" -eq 0 ]; then
  owner_count="$(wc -l <"$mode_owners")"
  executable_count="$(awk -F '\t' '$1 !~ /^#/ && $2 != "-" { count++ } END { print count+0 }' "$manifest")"
  echo "source executable-mode check PASSES owners=$owner_count executables=$executable_count"
else
  echo "source executable-mode check FAILS" >&2
fi
exit "$rc"
