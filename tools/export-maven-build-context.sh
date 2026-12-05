#!/usr/bin/env bash
# Materialize exactly the tracked Maven input boundary into a digest-keyed context.
set -euo pipefail

repo_root="${1:?repository root required}"
destination="${2:?destination directory required}"
revision="${3:?Maven input revision required}"
case "$repo_root:$destination" in
  /*:/*) ;;
  *) echo "ERROR: repository and destination must be absolute" >&2; exit 2 ;;
esac

# shellcheck source=maven-input-paths.sh
source "$repo_root/tools/maven-input-paths.sh"
srx_maven_input_paths

marker="$destination/.srx-maven-input-revision"
if [ -f "$marker" ] && [ "$(cat "$marker")" = "$revision" ]; then
  echo "MAVEN_CONTEXT=REUSED revision=$revision path=$destination"
  exit 0
fi
if [ -e "$destination" ]; then
  echo "ERROR: refusing mismatched Maven context: $destination" >&2
  exit 1
fi

mkdir -p -- "${destination%/*}"
temporary="$(mktemp -d "${destination}.tmp.XXXXXX")"
trap 'find "$temporary" -xdev -depth -delete 2>/dev/null || true' EXIT

mapfile -d '' files < <(
  git -C "$repo_root" ls-files -z -- "${SRX_MAVEN_INPUT_PATHS[@]}"
)
[ "${#files[@]}" -gt 0 ] || { echo "ERROR: Maven context input set is empty" >&2; exit 1; }
printf '%s\0' "${files[@]}" \
  | tar -C "$repo_root" --null -T - -cf - \
  | tar -C "$temporary" -xf -
printf '%s\n' "$revision" > "$temporary/.srx-maven-input-revision"
mv -- "$temporary" "$destination"
trap - EXIT
echo "MAVEN_CONTEXT=CREATED revision=$revision files=${#files[@]} path=$destination"
