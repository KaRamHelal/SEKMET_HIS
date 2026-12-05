#!/usr/bin/env bash
#
# squash-import.sh — one-time import of every component in import-manifest.csv
# as first-party code, with upstream history stripped.
#
# Two phases:
#   FETCH   (parallel)   shallow-fetch each repo at its pinned SHA into .import-tmp
#   INSTALL (sequential) strip .git, write PROVENANCE.md, move into place, commit
#
# Fetching is network-latency bound, so it parallelises well. Installing touches
# the git index, so it must not. Splitting them is what makes a 119-repo import
# finish in minutes rather than hours.
#
# Idempotent and resumable at both phases. A component that already has a
# PROVENANCE.md is skipped; a repo already fetched is not re-fetched. An
# interrupted run is restarted by re-running the same command.
#
# Usage:
#   tools/squash-import.sh                    import everything not yet imported
#   tools/squash-import.sh --dry-run          show what would happen, touch nothing
#   tools/squash-import.sh --only platform/   filter by path substring
#   tools/squash-import.sh --jobs 8           parallel fetches (default 6)
#   tools/squash-import.sh --fetch-only       populate the cache, install nothing
#   tools/squash-import.sh --no-commit        import files but leave them unstaged
#   tools/squash-import.sh --force <path>     re-import one component, replacing it
#   tools/squash-import.sh --verify           the G0 gate
#   tools/squash-import.sh --clean            delete the fetch cache
#
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MANIFEST="$ROOT/import-manifest.csv"
TMPROOT="$ROOT/.import-tmp"
LOG="$ROOT/tools/import-log.txt"

# Never let git block an unattended run waiting on a credential prompt.
export GIT_TERMINAL_PROMPT=0
export GIT_ASKPASS=/bin/true

FETCH_TIMEOUT="${FETCH_TIMEOUT:-900}"   # per-repo, seconds
JOBS=6
DRY_RUN=0; NO_COMMIT=0; ONLY=""; FORCE_PATH=""; VERIFY=0; FETCH_ONLY=0

# ---------------------------------------------------------------------------
# Hidden mode: fetch exactly one repo. Invoked by xargs in the parallel phase.
# ---------------------------------------------------------------------------
if [ "${1:-}" = "--_fetch-one" ]; then
  target="$2"; url="$3"; sha="$4"
  slug="$(printf '%s' "$target" | tr '/' '_')"
  d="$TMPROOT/$slug"

  [ -f "$d/.fetch-ok" ] && { printf '  cached   %s\n' "$target"; exit 0; }

  rm -rf "$d"; mkdir -p "$d"
  git -C "$d" init -q
  git -C "$d" remote add origin "$url"

  ok=0
  # GitHub serves arbitrary reachable SHAs, so the pin can be fetched shallow.
  if timeout "$FETCH_TIMEOUT" git -C "$d" fetch -q --depth 1 origin "$sha" 2>/dev/null \
     && git -C "$d" checkout -q FETCH_HEAD 2>/dev/null; then
    ok=1
  else
    # Server refused a bare-SHA want, or the commit is unreachable from a tip.
    rm -rf "$d"
    if timeout $((FETCH_TIMEOUT * 3)) git clone -q "$url" "$d" 2>/dev/null \
       && git -C "$d" checkout -q "$sha" 2>/dev/null; then
      ok=1
      printf '%s  full-clone fallback: %s\n' "$(date -u +%FT%TZ)" "$target" >>"$LOG"
    fi
  fi

  if [ "$ok" != 1 ]; then
    printf '  FAIL     %s\n' "$target"
    printf '%s  FAIL fetch %s (%s)\n' "$(date -u +%FT%TZ)" "$target" "$url" >>"$LOG"
    rm -rf "$d"; exit 1
  fi

  # Confirm the pin before this tree is allowed anywhere near the repo.
  got="$(git -C "$d" rev-parse HEAD 2>/dev/null)"
  if [ "$got" != "$sha" ]; then
    printf '  FAIL SHA %s  wanted %s got %s\n' "$target" "$sha" "$got"
    printf '%s  FAIL sha %s wanted=%s got=%s\n' "$(date -u +%FT%TZ)" "$target" "$sha" "$got" >>"$LOG"
    rm -rf "$d"; exit 1
  fi

  [ -f "$d/.gitmodules" ] && touch "$d/.has-submodules"
  touch "$d/.fetch-ok"
  printf '  fetched  %-50s %s\n' "$target" "${sha:0:12}"
  exit 0
fi

while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run)    DRY_RUN=1 ;;
    --no-commit)  NO_COMMIT=1 ;;
    --fetch-only) FETCH_ONLY=1 ;;
    --only)       ONLY="${2:-}"; shift ;;
    --jobs)       JOBS="${2:-6}"; shift ;;
    --force)      FORCE_PATH="${2:-}"; shift ;;
    --verify)     VERIFY=1 ;;
    --clean)      rm -rf "$TMPROOT"; echo "fetch cache removed"; exit 0 ;;
    -h|--help)    sed -n '2,30p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

red() { printf '\033[31m%s\033[0m\n' "$*"; }
grn() { printf '\033[32m%s\033[0m\n' "$*"; }
ylw() { printf '\033[33m%s\033[0m\n' "$*"; }
log() { printf '%s  %s\n' "$(date -u +%FT%TZ)" "$*" >>"$LOG"; }

[ -f "$MANIFEST" ] || { red "no manifest at $MANIFEST"; exit 1; }

# --- Parse the CSV with python, not `awk -F,` -------------------------------
# Licence and label fields can contain commas; splitting on ',' silently shifts
# columns and yields plausible-looking wrong rows. Tabs cannot occur in any of
# these fields, so emit those and let bash read them.
read_manifest() {
  python3 - "$MANIFEST" <<'PY'
import csv, sys
with open(sys.argv[1], newline='') as f:
    for r in csv.DictReader(f):
        if not r.get("target_path"):
            continue
        print("\t".join([
            r["target_path"], r["org"], r["repo"], r["clone_url"],
            r["pinned_commit_sha"], r["pinned_ref_label"],
            r.get("declared_version", ""), r.get("pin_rule", ""),
            r.get("license", "NOASSERTION"),
        ]))
PY
}

selected() {   # apply --only
  if [ -n "$ONLY" ]; then read_manifest | grep -F "$ONLY" || true
  else read_manifest; fi
}

# ---------------------------------------------------------------- verify mode
if [ "$VERIFY" = 1 ]; then
  echo "Verifying imported tree against manifest"
  total=0; ok=0; missing=0; noprov=0; mismatch=0
  while IFS=$'\t' read -r target org repo url sha label ver rule lic; do
    total=$((total+1)); dir="$ROOT/$target"
    if   [ ! -d "$dir" ];                  then red "  MISSING       $target"; missing=$((missing+1))
    elif [ ! -f "$dir/PROVENANCE.md" ];    then red "  NO PROVENANCE $target"; noprov=$((noprov+1))
    elif ! grep -q "$sha" "$dir/PROVENANCE.md"; then red "  SHA MISMATCH  $target"; mismatch=$((mismatch+1))
    else ok=$((ok+1)); fi
  done < <(read_manifest)

  claimed="$(read_manifest | cut -f1)"
  stray=0
  while IFS= read -r d; do
    rel="${d#"$ROOT"/}"
    case "$rel" in
      # Documentation, tooling and git internals
      tools/*|.git/*|.import-tmp/*|docs/*)                   continue ;;
      # Build output
      */node_modules|*/target|.yarn/*)                       continue ;;
      # First-party, generated by phase A
      erp/addons|erp/oca|erp/srx-addons|deploy/compose)      continue ;;
      deploy/config)                                       continue ;;
      deploy/build|deploy/systemd)                           continue ;;
      analytics/superset-sso)                               continue ;;
      # Golden-config material and isolated Maven image input generated on VPS.
      deploy/distro|deploy/tls|deploy/branding)              continue ;;
      visual_assets/*|.m2-distro-repo/*)                    continue ;;
    esac
    grep -qxF "$rel" <<<"$claimed" || { ylw "  UNCLAIMED     $rel"; stray=$((stray+1)); }
  done < <(find "$ROOT" -mindepth 2 -maxdepth 2 -type d \
             -not -path "*/node_modules/*" -not -path "*/target/*" -not -path "$ROOT/.git/*" 2>/dev/null)

  # Completeness, not just consistency. The original G0 compared the tree to the
  # manifest, they agreed, and commonreports and fhirproxy were absent from both.
  # ozone/distro's dependency list is the independent source of truth for what
  # the distro actually needs.
  undeclared=0
  distro_pom="$ROOT/ozone/ozone/distro/pom.xml"
  if [ -f "$distro_pom" ]; then
    while IFS= read -r art; do
      case "$art" in
        # Resolved from properties, or built by ozone itself
        \$\{*|distro-emr-*|ozone-*-configs) continue ;;
      esac
      # omod artifacts are <module>-omod; the repo is openmrs-module-<module>
      base="${art%-omod}"
      if ! find "$ROOT" -mindepth 2 -maxdepth 2 -type d \
              \( -name "*$base" -o -name "*${base//./-}" \) \
              -not -path "*/node_modules/*" 2>/dev/null | grep -q .; then
        red "  NOT IMPORTED  $art (declared by ozone/distro)"; undeclared=$((undeclared+1))
      fi
    done < <(sed -n '/<dependencies>/,/<\/dependencies>/p' "$distro_pom" \
             | sed -n 's|.*<artifactId>\(.*\)</artifactId>.*|\1|p')
  else
    ylw "  ozone/ozone/distro/pom.xml not found - skipping the completeness check"
  fi

  modecheck=0
  if ! bash "$ROOT/tools/check-source-executable-modes.sh"; then
    modecheck=1
  fi

  echo
  echo "  manifest rows : $total"
  echo "  verified      : $ok"
  [ "$missing"  -gt 0 ] && echo "  missing       : $missing"
  [ "$noprov"   -gt 0 ] && echo "  no PROVENANCE : $noprov"
  [ "$mismatch" -gt 0 ] && echo "  sha mismatch  : $mismatch"
  [ "$stray"    -gt 0 ] && echo "  unclaimed dirs: $stray"
  [ "$undeclared" -gt 0 ] && echo "  distro deps not imported: $undeclared"
  echo
  if [ "$ok" = "$total" ] && [ "$stray" = 0 ] && [ "${undeclared:-0}" = 0 ] \
     && [ "$modecheck" = 0 ]; then
    grn "G0 import check PASSES"; exit 0
  fi
  red "G0 import check FAILS"; exit 1
fi

# ------------------------------------------------------------------- dry run
if [ "$DRY_RUN" = 1 ]; then
  ylw "DRY RUN — nothing will be written"; echo
  n=0
  while IFS=$'\t' read -r target org repo url sha label ver rule lic; do
    if [ -f "$ROOT/$target/PROVENANCE.md" ] && [ "$target" != "$FORCE_PATH" ]; then
      printf '  %-52s already imported\n' "$target"
    else
      printf '  %-52s would import %s @ %s (%s)\n' "$target" "$org/$repo" "${sha:0:12}" "$label"; n=$((n+1))
    fi
  done < <(selected)
  echo; echo "  $n component(s) would be imported"; exit 0
fi

# ------------------------------------------------------------- git repo setup
if [ "$NO_COMMIT" = 0 ]; then
  if ! git -C "$ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    ylw "No git repository at $ROOT — initialising one (one commit per component)."
    git -C "$ROOT" init -q
    git -C "$ROOT" symbolic-ref HEAD refs/heads/main
  fi
  grep -qs '^\.import-tmp/$' "$ROOT/.gitignore" 2>/dev/null || printf '.import-tmp/\n' >>"$ROOT/.gitignore"
  if [ -z "$(git -C "$ROOT" log -1 --oneline 2>/dev/null)" ]; then
    git -C "$ROOT" add -A .gitignore import-manifest.csv tools >/dev/null 2>&1
    git -C "$ROOT" -c user.name="squash-import" -c user.email="squash-import@localhost" \
        commit -q -m "Repo skeleton: manifest and tooling" >/dev/null 2>&1 || true
  fi
fi

mkdir -p "$TMPROOT"
log "=== run start (jobs=$JOBS only='$ONLY' commit=$((1-NO_COMMIT))) ==="

# ============================================================ PHASE 1: FETCH
worklist="$(mktemp)"; trap 'rm -f "$worklist"' EXIT
todo=0
while IFS=$'\t' read -r target org repo url sha label ver rule lic; do
  [ -f "$ROOT/$target/PROVENANCE.md" ] && [ "$target" != "$FORCE_PATH" ] && continue
  printf '%s %s %s\n' "$target" "$url" "$sha" >>"$worklist"
  todo=$((todo+1))
done < <(selected)

if [ "$todo" = 0 ]; then
  grn "Nothing to do — every selected component is already imported."
  exit 0
fi

echo "Phase 1/2 — fetching $todo component(s), $JOBS at a time"
echo "  (this sandbox is ~10s per network round-trip; expect it to take a while)"
echo
xargs -a "$worklist" -P "$JOBS" -n 3 bash "${BASH_SOURCE[0]}" --_fetch-one
fetch_rc=$?
echo

if [ "$FETCH_ONLY" = 1 ]; then
  grn "Fetch cache populated at $TMPROOT"
  echo "  Re-run without --fetch-only to install and commit."
  exit $fetch_rc
fi

# ========================================================== PHASE 2: INSTALL
echo "Phase 2/2 — installing and committing (sequential)"
echo
imported=0; skipped=0; failed=0; failed_list=()

while IFS=$'\t' read -r target org repo url sha label ver rule lic; do
  dir="$ROOT/$target"
  slug="$(printf '%s' "$target" | tr '/' '_')"
  src="$TMPROOT/$slug"

  if [ -f "$dir/PROVENANCE.md" ] && [ "$target" != "$FORCE_PATH" ]; then
    skipped=$((skipped+1)); continue
  fi
  if [ ! -f "$src/.fetch-ok" ]; then
    red "  no fetch  $target"; failed=$((failed+1)); failed_list+=("$target"); continue
  fi

  submodules=0; [ -f "$src/.has-submodules" ] && submodules=1
  rm -f "$src/.fetch-ok" "$src/.has-submodules"
  rm -rf "$src/.git"

  mkdir -p "$(dirname "$dir")"
  rm -rf "$dir"; mkdir -p "$dir"
  # dotglob matters: a plain "$src"/* silently drops .github, .gitignore, .dockerignore
  ( shopt -s dotglob nullglob; mv "$src"/* "$dir"/ ) 2>/dev/null
  rmdir "$src" 2>/dev/null || rm -rf "$src"

  cat >"$dir/PROVENANCE.md" <<EOF
# Provenance — \`$target\`

Imported once from upstream and committed as first-party code. **There is no
ongoing relationship with the source repository**: no remote, no submodule, no
sync. Local edits are expected and will never be reconciled upstream.

| | |
|---|---|
| Upstream | \`$org/$repo\` |
| Source URL | $url |
| Commit | \`$sha\` |
| Pinned as | $label |
| Declared version | ${ver:-—} |
| Pin rule | ${rule:-—} |
| Upstream licence | $lic |
| Imported | $(date -u +%F) |

Pin rules are defined in \`tools/pin-spec.txt\`; the authoritative record for
every component is \`import-manifest.csv\` at the repository root.
EOF

  if [ "$lic" = "NOASSERTION" ]; then
    cat >>"$dir/PROVENANCE.md" <<'EOF'

> **Licence not auto-detected.** GitHub reported no SPDX identifier for this
> repository. That usually means the licence sits in file headers or a README
> rather than a detectable `LICENSE` file — not that the code is unlicensed.
> Confirm before distributing this system to third parties.
EOF
  fi

  if [ "$submodules" = 1 ]; then
    cat >>"$dir/PROVENANCE.md" <<'EOF'

> **Upstream declared git submodules.** They were **not** fetched — a squash
> import is deliberately flat. If this component fails to build with missing
> sources, its `.gitmodules` is the first place to look.
EOF
    ylw "  note: $target declared submodules (not fetched)"
    log "submodules declared but not fetched: $target"
  fi

  if [ "$NO_COMMIT" = 0 ]; then
    # Import the upstream executable bit even when the host repository has
    # core.filemode=false. The global pinned mode manifest independently checks
    # all owners after import.
    git -C "$ROOT" -c core.filemode=true add -A -- "$target" >/dev/null 2>&1
    git -C "$ROOT" -c user.name="squash-import" -c user.email="squash-import@localhost" \
      commit -q -m "Import $org/$repo @ ${sha:0:12}

target: $target
pinned: $label ($rule)
version: ${ver:-n/a}
licence: $lic
source: $url" -- "$target" >/dev/null 2>&1 || true
  fi

  nf=$(find "$dir" -type f 2>/dev/null | wc -l)
  printf '  %-52s %s  (%s files)\n' "$target" "${sha:0:12}" "$nf"
  log "OK $target $sha"
  imported=$((imported+1))
done < <(selected)

echo
echo "──────────────────────────────────────────────────────────────"
grn "  imported : $imported"
[ "$skipped" -gt 0 ] && echo "  skipped  : $skipped (already present)"
if [ "$failed" -gt 0 ]; then
  red "  failed   : $failed"
  for f in "${failed_list[@]}"; do echo "             $f"; done
  echo
  echo "  Failures here are almost always network. Re-run the same command:"
  echo "  fetched repos are cached and imported ones are skipped, so it resumes."
fi
echo "  log      : $LOG"
log "=== run end: imported=$imported skipped=$skipped failed=$failed ==="

[ "$failed" -gt 0 ] && exit 1
echo
echo "  Next: tools/squash-import.sh --verify   (the G0 gate)"
exit 0
