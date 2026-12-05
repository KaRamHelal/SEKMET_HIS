#!/usr/bin/env bash
# Reject a final Ozone distro that selected a published same-version OMOD or
# content package over the artifact built by this repository's reactor.
set -euo pipefail

repo_root="${1:?repository root required}"
final_modules="$repo_root/ozone/ozone/distro/target/ozone-distro-1.0.0-SNAPSHOT/binaries/openmrs/modules"
reference_zip="$repo_root/platform/openmrs-distro-referenceapplication/distro/target/distro-emr-configuration-3.7.1.zip"
unpacked_reference_modules="$repo_root/ozone/ozone/distro/target/distro-emr-configuration/sdk-distro/web/openmrs_modules"
unpacked_reference_config="$repo_root/platform/openmrs-distro-referenceapplication/distro/target/sdk-distro/web/openmrs_config"
frontend_source="$repo_root/platform/openmrs-distro-referenceapplication/frontend/spa-assemble-config.json"
frontend_zip="$repo_root/platform/openmrs-distro-referenceapplication/frontend/target/distro-emr-frontend-3.7.1.zip"
final_frontend="$repo_root/ozone/ozone/distro/target/ozone-distro-1.0.0-SNAPSHOT/configs/openmrs/frontend_assembly/reference-application-spa-assemble-config.json"
final_initializer="$repo_root/ozone/ozone/distro/target/ozone-distro-1.0.0-SNAPSHOT/configs/openmrs/initializer_config"
ozone_initializer_source="$repo_root/ozone/ozone/distro/configs/openmrs/initializer_config"
ocl_manifest="$final_initializer/ocl/srx-ocl-bundle-manifest.json"
ocl_bundle="$final_initializer/ocl/srx-ocl-bundle.zip"
distro_pom="$repo_root/platform/openmrs-distro-referenceapplication/distro/pom.xml"
ozone_distro_pom="$repo_root/ozone/ozone/distro/pom.xml"
final_distro="$repo_root/ozone/ozone/distro/target/ozone-distro-1.0.0-SNAPSHOT"

for forbidden in \
  "$final_distro/configs/bahmniemr" \
  "$final_distro/data/mysql/eip-bahmni"; do
  if [ -e "$forbidden" ]; then
    echo "ERROR: reference-only Bahmni donor content entered the assembled distro: $forbidden" >&2
    exit 1
  fi
done

if [ ! -d "$final_modules" ]; then
  echo "ERROR: assembled Ozone OpenMRS modules are missing: $final_modules" >&2
  exit 1
fi

python3 - "$repo_root/deploy/application-component-lock.json" "$final_modules" <<'PY'
from pathlib import Path
import hashlib
import json
import os
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

lock_path = Path(sys.argv[1])
modules_dir = Path(sys.argv[2])
try:
    locked = json.loads(lock_path.read_text())["assemblies"]["openmrsOmods"]
except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
    print(f"ERROR: OpenMRS component lock is unreadable: {exc}", file=sys.stderr)
    raise SystemExit(1)
if (
    not isinstance(locked, list)
    or not locked
    or not all(isinstance(item, str) and item for item in locked)
    or len(locked) != len(set(locked))
):
    print("ERROR: assemblies.openmrsOmods must be a unique non-empty string list", file=sys.stderr)
    raise SystemExit(1)

actual = {}
for omod in sorted(modules_dir.glob("*.omod")):
    try:
        with zipfile.ZipFile(omod) as archive:
            entries = [name for name in archive.namelist() if name == "config.xml"]
            if len(entries) != 1:
                raise ValueError(f"contains {len(entries)} root config.xml entries; expected one")
            root = ET.fromstring(archive.read("config.xml"))
    except (OSError, zipfile.BadZipFile, KeyError, ET.ParseError, ValueError) as exc:
        print(f"ERROR: OMOD is unreadable: {omod}: {exc}", file=sys.stderr)
        raise SystemExit(1)
    module_id = (root.findtext("id") or "").strip()
    version = (root.findtext("version") or "").strip()
    if not module_id or not version:
        print(f"ERROR: OMOD has no canonical id or version: {omod.name}", file=sys.stderr)
        raise SystemExit(1)
    if module_id in actual:
        print(
            f"ERROR: duplicate canonical module id {module_id}: "
            f"{actual[module_id][0]} and {omod.name}",
            file=sys.stderr,
        )
        raise SystemExit(1)
    actual[module_id] = (omod.name, hashlib.sha256(omod.read_bytes()).hexdigest())

missing = sorted(set(locked) - set(actual))
unexpected = sorted(set(actual) - set(locked))
if missing or unexpected:
    details = []
    if missing:
        details.append("missing=" + ",".join(missing))
    if unexpected:
        details.append("unexpected=" + ",".join(unexpected))
    print("ERROR: exact OpenMRS module inventory mismatch: " + " ".join(details), file=sys.stderr)
    raise SystemExit(1)

manifest = modules_dir / "OMOD_SHA256SUMS"
content = "".join(
    f"{actual[module_id][1]}  {actual[module_id][0]}\n" for module_id in sorted(locked)
)
fd, temporary = tempfile.mkstemp(prefix=".OMOD_SHA256SUMS.", dir=modules_dir, text=True)
try:
    with os.fdopen(fd, "w") as stream:
        stream.write(content)
    os.replace(temporary, manifest)
    os.chmod(manifest, 0o644)
finally:
    try:
        os.unlink(temporary)
    except FileNotFoundError:
        pass
print(f"OPENMRS_MODULE_INVENTORY=PASS count={len(actual)}")
PY

for required in "$reference_zip" "$frontend_source" "$frontend_zip" "$final_frontend" "$distro_pom"; do
  if [ ! -f "$required" ]; then
    echo "ERROR: reference-application provenance input is missing: $required" >&2
    exit 1
  fi
done

frontend_entries="$(unzip -Z1 "$frontend_zip" | grep -c '^spa-assemble-config\.json$' || true)"
if [ "$frontend_entries" -ne 1 ] || ! cmp -s "$frontend_source" <(unzip -p "$frontend_zip" spa-assemble-config.json); then
  echo "ERROR: local reference-application frontend ZIP does not contain the in-tree assembly config" >&2
  exit 1
fi
if ! cmp -s "$frontend_source" "$final_frontend"; then
  echo "ERROR: final Ozone distro does not contain the in-tree reference-application frontend config" >&2
  exit 1
fi

content_package_rows="$(python3 - "$distro_pom" <<'PY' | tr -d '\r'
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

pom = Path(sys.argv[1])
namespace = {"m": "http://maven.apache.org/POM/4.0.0"}
try:
    root = ET.parse(pom).getroot()
except (OSError, ET.ParseError) as exc:
    print(f"ERROR: reference-application distro POM is unreadable: {exc}", file=sys.stderr)
    raise SystemExit(1)

expected = (
    ("referenceapplication", "reference-content.version", "00"),
    ("referenceapplication-demo", "reference-demo-content.version", "01"),
)
dependencies = root.findall("./m:dependencies/m:dependency", namespace)
properties = root.find("m:properties", namespace)
failed = False
antrun_plugins = [
    plugin
    for plugin in root.findall("./m:build/m:plugins/m:plugin", namespace)
    if plugin.findtext("m:artifactId", namespaces=namespace) == "maven-antrun-plugin"
]
reset_executions = []
for plugin in antrun_plugins:
    reset_executions.extend(
        execution
        for execution in plugin.findall("./m:executions/m:execution", namespace)
        if execution.findtext("m:id", namespaces=namespace) == "reset-generated-sdk-distro"
    )
reset_delete = (
    reset_executions[0].find("./m:configuration/m:target/m:delete", namespace)
    if len(reset_executions) == 1
    else None
)
if (
    len(reset_executions) != 1
    or reset_executions[0].findtext("m:phase", namespaces=namespace) != "initialize"
    or reset_delete is None
    or reset_delete.get("dir") != "${project.build.directory}/sdk-distro"
):
    print(
        "ERROR: distro must reset only generated target/sdk-distro before native SDK assembly",
        file=sys.stderr,
    )
    failed = True
for artifact, property_name, order in expected:
    matches = [
        dependency
        for dependency in dependencies
        if dependency.findtext("m:groupId", namespaces=namespace) == "org.openmrs.content"
        and dependency.findtext("m:artifactId", namespaces=namespace) == artifact
    ]
    version = properties.findtext(f"m:{property_name}", namespaces=namespace) if properties is not None else None
    required_version = "${" + property_name + "}"
    if len(matches) != 1 or not version:
        print(
            f"ERROR: distro must declare exactly one source-built content ZIP dependency: {artifact}",
            file=sys.stderr,
        )
        failed = True
        continue
    dependency = matches[0]
    actual = {
        "version": dependency.findtext("m:version", namespaces=namespace),
        "type": dependency.findtext("m:type", namespaces=namespace),
        "scope": dependency.findtext("m:scope", namespaces=namespace),
    }
    required = {"version": required_version, "type": "zip", "scope": "provided"}
    if actual != required:
        print(
            f"ERROR: source-built content dependency drifted: {artifact} {actual} != {required}",
            file=sys.stderr,
        )
        failed = True
        continue
    print(f"{artifact}\t{version}\t{order}")
raise SystemExit(1 if failed else 0)
PY
)" || exit 1

verify_archive_content() {
  local source="$1"
  local archive="$2"
  local entry="$3"
  local label="$4"
  local entries
  entries="$(unzip -Z1 "$archive" "$entry" 2>/dev/null | grep -Fxc "$entry" || true)"
  if [ "$entries" -ne 1 ]; then
    echo "ERROR: $label has $entries copies of $entry; expected exactly one" >&2
    return 1
  fi
  if ! cmp -s "$source" <(unzip -p "$archive" "$entry"); then
    echo "ERROR: $label is not current source: $entry" >&2
    return 1
  fi
}

verify_ocl_manifest_input() {
  local source="$1"
  local expected_path="$2"
  python3 - "$source" "$ocl_manifest" "$expected_path" <<'PY'
from pathlib import Path
import hashlib
import json
import sys

source = Path(sys.argv[1])
manifest_path = Path(sys.argv[2])
expected_path = sys.argv[3]
if not manifest_path.is_file():
    print(f"ERROR: canonical OCL bundle manifest is missing: {manifest_path}", file=sys.stderr)
    raise SystemExit(1)
try:
    manifest = json.loads(manifest_path.read_text())
except (OSError, json.JSONDecodeError) as exc:
    print(f"ERROR: canonical OCL bundle manifest is unreadable: {exc}", file=sys.stderr)
    raise SystemExit(1)
matches = [item for item in manifest.get("inputs", []) if item.get("path") == expected_path]
expected_sha = hashlib.sha256(source.read_bytes()).hexdigest()
if len(matches) != 1 or matches[0].get("sha256") != expected_sha:
    print(
        f"ERROR: canonical OCL bundle manifest does not bind current source: {expected_path}",
        file=sys.stderr,
    )
    raise SystemExit(1)
PY
}

verify_ocl_bundle() {
  python3 - "$ocl_manifest" "$ocl_bundle" <<'PY'
from pathlib import Path
import hashlib
import json
import sys

manifest_path = Path(sys.argv[1])
bundle = Path(sys.argv[2])
if not manifest_path.is_file() or not bundle.is_file():
    print("ERROR: canonical OCL bundle or manifest is missing", file=sys.stderr)
    raise SystemExit(1)
manifest = json.loads(manifest_path.read_text())
inputs = manifest.get("inputs", [])
paths = [item.get("path") for item in inputs]
if not inputs or len(paths) != len(set(paths)):
    print("ERROR: canonical OCL bundle manifest inputs are empty or duplicated", file=sys.stderr)
    raise SystemExit(1)
if manifest.get("counts", {}).get("input_archives") != len(inputs):
    print("ERROR: canonical OCL bundle manifest input count is inconsistent", file=sys.stderr)
    raise SystemExit(1)
actual_sha = hashlib.sha256(bundle.read_bytes()).hexdigest()
if manifest.get("bundle_sha256") != actual_sha:
    print("ERROR: canonical OCL bundle hash does not match manifest", file=sys.stderr)
    raise SystemExit(1)
PY
}

# The Ozone distro POM's copy-resources excludes are the one owner of which
# inherited Reference Application files ship; read them rather than restate
# them. An excluded file must be absent from the final distro.
distro_excluded() {
  python3 - "$ozone_distro_pom" "$1" <<'PY'
from pathlib import PurePosixPath
import sys
import xml.etree.ElementTree as ET

def local(element):
    return element.tag.rsplit("}", 1)[-1]

root = ET.parse(sys.argv[1]).getroot()
patterns = [
    exclude.text.strip()
    for execution in root.iter()
    if local(execution) == "execution"
    and any(local(child) == "id" and (child.text or "").strip() == "Exclude some OpenMRS Ref App files"
            for child in execution)
    for exclude in execution.iter()
    if local(exclude) == "exclude"
]
if not patterns:
    raise SystemExit(2)
raise SystemExit(0 if any(PurePosixPath(sys.argv[2]).match(pattern) for pattern in patterns) else 1)
PY
}

checked_content=0
content_failed=0
while IFS=$'\t' read -r package version order; do
  [ -n "$package" ] || continue
  package_root="$repo_root/platform/openmrs-content-$package"
  source_root="$package_root/configuration/backend_configuration"
  producer_zip="$package_root/target/$package-$version.zip"
  if [ ! -d "$source_root" ]; then
    echo "ERROR: content-package source is missing: $source_root" >&2
    content_failed=1
    continue
  fi
  if [ ! -f "$producer_zip" ]; then
    echo "ERROR: source-built content ZIP is missing: $producer_zip" >&2
    content_failed=1
    continue
  fi

  package_checked=0
  while IFS= read -r -d '' source; do
    relative="${source#"$source_root/"}"
    component="${relative%%/*}"
    component_relative="${relative#*/}"
    producer_entry="configuration/backend_configuration/$relative"
    reference_entry="sdk-distro/web/openmrs_config/$component/$package/$component_relative"
    unpacked_content="$unpacked_reference_config/$component/$package/$component_relative"

    if ! verify_archive_content "$source" "$producer_zip" "$producer_entry" \
      "source-built $package content ZIP"; then
      content_failed=1
    fi
    if ! verify_archive_content "$source" "$reference_zip" "$reference_entry" \
      "reference-application distro ZIP content"; then
      content_failed=1
    fi
    if [ ! -f "$unpacked_content" ]; then
      echo "ERROR: generated Reference Application SDK content is missing: $unpacked_content" >&2
      content_failed=1
    elif ! cmp -s "$source" "$unpacked_content"; then
      echo "ERROR: generated Reference Application SDK content is not current source: $unpacked_content" >&2
      content_failed=1
    fi

    # Ozone intentionally transforms all ordered OCL source archives into one
    # deterministic bundle and removes the inputs. Prove each source archive
    # through that native manifest instead of requiring a duplicate final ZIP.
    # The merge runs in prepare-package before package-phase prefixing, so its
    # paths are relative to ocl/ and retain the unprefixed package directory.
    if [ "$component" = "ocl" ]; then
      if ! verify_ocl_manifest_input "$source" "$package/$component_relative"; then
        content_failed=1
      fi
    elif distro_excluded "$component/$package/$component_relative"; then
      final_content="$final_initializer/$component/${order}_$package/$component_relative"
      if [ -e "$final_content" ]; then
        echo "ERROR: distro-excluded Reference Application content entered the final distro: $final_content" >&2
        content_failed=1
      fi
    else
      final_content="$final_initializer/$component/${order}_$package/$component_relative"
      if [ ! -f "$final_content" ]; then
        echo "ERROR: final Ozone Initializer content is missing: $final_content" >&2
        content_failed=1
      elif ! cmp -s "$source" "$final_content"; then
        echo "ERROR: final Ozone Initializer content is not current source: $final_content" >&2
        content_failed=1
      fi
    fi

    package_checked=$((package_checked + 1))
    checked_content=$((checked_content + 1))
  done < <(find "$source_root" -type f ! -name '.gitkeep' -print0)
  if [ "$package_checked" -eq 0 ]; then
    echo "ERROR: content package has no provenance inputs: $package" >&2
    content_failed=1
  fi
done <<<"$content_package_rows"

if ! verify_ocl_bundle; then
  content_failed=1
fi

# OpenMRS rejects a concept whose default name in a locale (its preferred
# name, else its fully specified one) equals another concept's default name
# there; MariaDB's collation compares case- and accent-insensitively. OCL loads
# before every concept CSV on an empty database, so a shipped CSV row reusing
# an OCL default name under another UUID stops the first startup.
verify_ocl_csv_name_collisions() {
  python3 - "$ocl_bundle" "$final_initializer/concepts" <<'PY'
from pathlib import Path
import csv
import json
import re
import sys
import unicodedata
import zipfile


def key(name):
    folded = unicodedata.normalize("NFKD", name.strip())
    return "".join(ch for ch in folded if not unicodedata.combining(ch)).casefold()


with zipfile.ZipFile(sys.argv[1]) as bundle:
    export = json.loads(bundle.read("export.json"))
defaults = {}
for concept in export.get("concepts", []):
    if concept.get("retired"):
        continue
    by_locale = {}
    for name in concept.get("names") or []:
        by_locale.setdefault(name.get("locale"), []).append(name)
    for locale, names in by_locale.items():
        chosen = [n for n in names if n.get("locale_preferred")] or [
            n for n in names if n.get("name_type") == "FULLY_SPECIFIED"
        ]
        if chosen:
            defaults[(locale, key(chosen[0]["name"]))] = concept
collisions = []
csv_collisions = 0
csv_owners = {}
for path in sorted(Path(sys.argv[2]).rglob("*.csv")) if Path(sys.argv[2]).is_dir() else []:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if (row.get("Void/Retire") or "").strip().lower() in ("true", "1"):
                continue
            uuid = (row.get("Uuid") or "").strip()
            for column, value in row.items():
                match = re.fullmatch(r"Fully specified name:(\w+)", column or "")
                if not match or not (value or "").strip():
                    continue
                name = (match.group(1), key(value))
                owner = defaults.get(name)
                if owner and owner.get("external_id") != uuid:
                    collisions.append(f"{path.name} {uuid} {match.group(1)} '{value}' -> {owner.get('url')}")
                earlier = csv_owners.setdefault(name, (uuid, path.name))
                if earlier[0] != uuid:
                    print(
                        f"ERROR: concept CSV default name collides with concept CSV row: {path.name} "
                        f"{uuid} {match.group(1)} '{value}' -> {earlier[1]} {earlier[0]}",
                        file=sys.stderr,
                    )
                    csv_collisions += 1
for collision in collisions:
    print(f"ERROR: concept CSV default name collides with OCL bundle concept: {collision}", file=sys.stderr)
raise SystemExit(1 if collisions or csv_collisions else 0)
PY
}
if ! verify_ocl_csv_name_collisions; then
  content_failed=1
fi

if [ "$content_failed" -ne 0 ]; then
  exit 1
fi

ozone_config_checked=0
ozone_config_failed=0
while IFS= read -r -d '' source; do
  relative="${source#"$ozone_initializer_source/"}"
  component="${relative%%/*}"
  component_relative="${relative#*/}"
  packaged="$final_initializer/$component/02_ozone-distro/$component_relative"
  unprefixed="$final_initializer/$relative"

  # Ozone's own OCL archives are merger inputs staged as ozone-distro/<name>,
  # like the content packages' archives; only the canonical bundle ships.
  if [ "$component" = "ocl" ]; then
    if ! verify_ocl_manifest_input "$source" "ozone-distro/$component_relative"; then
      ozone_config_failed=1
    fi
    if [ -e "$packaged" ]; then
      echo "ERROR: raw Ozone OCL source archive entered the packaged distro: $packaged" >&2
      ozone_config_failed=1
    fi
  elif [ ! -f "$packaged" ]; then
    echo "ERROR: packaged Ozone Initializer content is missing: $packaged" >&2
    ozone_config_failed=1
  elif ! cmp -s "$source" "$packaged"; then
    echo "ERROR: packaged Ozone Initializer content is not current source: $packaged" >&2
    ozone_config_failed=1
  fi
  if [ -e "$unprefixed" ]; then
    echo "ERROR: duplicate unprefixed Ozone Initializer content: $unprefixed" >&2
    ozone_config_failed=1
  fi
  ozone_config_checked=$((ozone_config_checked + 1))
done < <(find "$ozone_initializer_source" -type f ! -name '.gitkeep' -print0)

if [ "$ozone_config_checked" -eq 0 ]; then
  echo "ERROR: Ozone Initializer source has no provenance inputs: $ozone_initializer_source" >&2
  ozone_config_failed=1
fi
if [ "$ozone_config_failed" -ne 0 ]; then
  exit 1
fi

checked=0
failed=0
declare -A omod_owner_count=()
declare -A omod_owner_first=()
declare -A omod_owner_paths=()
while IFS= read -r -d '' match; do
  # Index reactor owners once. The previous per-final-OMOD full repository
  # scan turned one exact-inventory check into dozens of identical traversals.
  target_dir="${match%/*}"
  [ "$target_dir" != "$final_modules" ] || continue
  [ "$target_dir" != "$repo_root/platform/openmrs-distro-referenceapplication/distro/target" ] || continue
  [ "$target_dir" != "$repo_root/ozone/ozone/distro/target" ] || continue
  [ "${target_dir##*/}" = "target" ] || continue
  [ -f "${target_dir%/*}/pom.xml" ] || continue
  name="${match##*/}"
  current_owner_count="${omod_owner_count[$name]:-0}"
  omod_owner_count["$name"]=$((current_owner_count + 1))
  [ -n "${omod_owner_first["$name"]:-}" ] || omod_owner_first["$name"]="$match"
  omod_owner_paths["$name"]+="  $match"$'\n'
done < <(find "$repo_root" -type f -name '*.omod' -print0)

while IFS= read -r -d '' final_omod; do
  name="${final_omod##*/}"
  owner_count="${omod_owner_count["$name"]:-0}"
  owner="${omod_owner_first["$name"]:-}"
  if [ "$owner_count" -ne 1 ]; then
    echo "ERROR: final OMOD $name has $owner_count local reactor owners; expected exactly one" >&2
    printf '%s' "${omod_owner_paths["$name"]:-}" >&2
    failed=1
    continue
  fi

  reference_entry="sdk-distro/web/openmrs_modules/$name"
  if unzip -Z1 "$reference_zip" "$reference_entry" >/dev/null 2>&1; then
    if ! cmp -s "$owner" <(unzip -p "$reference_zip" "$reference_entry"); then
      echo "ERROR: reference-application ZIP is not the local reactor artifact: $name" >&2
      echo "  local: $owner" >&2
      echo "  archive: $reference_zip!/$reference_entry" >&2
      failed=1
      continue
    fi
    if [ ! -f "$unpacked_reference_modules/$name" ] || \
       ! cmp -s "$owner" "$unpacked_reference_modules/$name"; then
      echo "ERROR: unpacked reference-application OMOD is not the local reactor artifact: $name" >&2
      echo "  local: $owner" >&2
      echo "  unpacked: $unpacked_reference_modules/$name" >&2
      failed=1
      continue
    fi
  fi

  if ! cmp -s "$owner" "$final_omod"; then
    echo "ERROR: final OMOD is not the local reactor artifact: $name" >&2
    echo "  local: $owner" >&2
    echo "  final: $final_omod" >&2
    failed=1
    continue
  fi

  checked=$((checked + 1))
done < <(find "$final_modules" -maxdepth 1 -type f -name '*.omod' -print0)

if [ "$failed" -ne 0 ]; then
  exit 1
fi

echo "OpenMRS distro provenance verification: frontend config, $checked_content content files, $ozone_config_checked Ozone config files and $checked final OMODs match local reactor artifacts"
