#!/usr/bin/env bash
set -euo pipefail

repo_root="$(python3 -c 'import pathlib,tempfile; print(pathlib.Path(tempfile.mkdtemp(prefix="srx-openmrs-provenance-")).as_posix())' | tr -d '\r')"
trap 'rm -rf -- "$repo_root"' EXIT

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
verifier="$script_dir/verify-openmrs-distro-provenance.sh"
frontend_dir="$repo_root/platform/openmrs-distro-referenceapplication/frontend"
temporary_distro="$repo_root/platform/openmrs-distro-referenceapplication/distro"
reference_zip="$repo_root/platform/openmrs-distro-referenceapplication/distro/target/distro-emr-configuration-3.7.1.zip"
unpacked_reference="$temporary_distro/target/sdk-distro/web/openmrs_config"
reference_content="$repo_root/platform/openmrs-content-referenceapplication"
demo_content="$repo_root/platform/openmrs-content-referenceapplication-demo"
final_root="$repo_root/ozone/ozone/distro/target/ozone-distro-1.0.0-SNAPSHOT"
final_modules="$final_root/binaries/openmrs/modules"
final_frontend="$final_root/configs/openmrs/frontend_assembly"
final_initializer="$final_root/configs/openmrs/initializer_config"
ozone_initializer_source="$repo_root/ozone/ozone/distro/configs/openmrs/initializer_config"
component_lock="$repo_root/deploy/application-component-lock.json"
runtime_dockerfile="$script_dir/../platform/openmrs-core/Dockerfile.runtime"
webapp_pom="$script_dir/../platform/openmrs-core/webapp/pom.xml"
artifact_collector="$script_dir/collect-runtime-artifacts.sh"
openmrs_compose="$script_dir/../ozone/ozone-docker-compose/docker-compose-openmrs.yml"
keycloak_compose="$script_dir/../ozone/ozone-docker-compose/docker-compose-keycloak.yml"

python3 - "$runtime_dockerfile" "$webapp_pom" "$artifact_collector" "$openmrs_compose" "$keycloak_compose" <<'PY'
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

dockerfile = Path(sys.argv[1]).read_text()
webapp_pom = Path(sys.argv[2])
artifact_collector = Path(sys.argv[3]).read_text()
openmrs_compose = Path(sys.argv[4]).read_text()
keycloak_compose = Path(sys.argv[5]).read_text()
logical = dockerfile.replace("\\\n", " ")
ownership = next(
    (line for line in logical.splitlines() if "chown -R 1001:0" in line),
    "",
)
required = {
    "/usr/local/tomcat/conf/Catalina",
    "/usr/local/tomcat/webapps",
    "/usr/local/tomcat/logs",
    "/usr/local/tomcat/work",
    "/usr/local/tomcat/temp",
    "/openmrs/data",
}
if "chown 1001:0 /openmrs" not in logical or not required.issubset(ownership.split()):
    print(
        "ERROR: OpenMRS runtime writable paths are not owned by UID 1001",
        file=sys.stderr,
    )
    raise SystemExit(1)
namespace = {"m": "http://maven.apache.org/POM/4.0.0"}
project = ET.parse(webapp_pom).getroot()
war_plugins = [
    plugin
    for plugin in project.findall("./m:build/m:plugins/m:plugin", namespace)
    if plugin.findtext("m:artifactId", namespaces=namespace) == "maven-war-plugin"
]
empty_directory_settings = [
    plugin.findtext("m:configuration/m:includeEmptyDirectories", namespaces=namespace)
    for plugin in war_plugins
]
if empty_directory_settings != ["true"]:
    print(
        "ERROR: OpenMRS WAR must preserve its genuinely empty bundledModules directory",
        file=sys.stderr,
    )
    raise SystemExit(1)
empty_directory_executions = [
    execution
    for execution in project.findall(
        "./m:build/m:plugins/m:plugin/m:executions/m:execution", namespace
    )
    if execution.findtext("m:id", namespaces=namespace)
    == "create-empty-bundled-modules-directory"
]
if len(empty_directory_executions) != 1:
    print("ERROR: bundledModules generation execution is not unique", file=sys.stderr)
    raise SystemExit(1)
execution = empty_directory_executions[0]
delete = execution.find("m:configuration/m:target/m:delete", namespace)
mkdir = execution.find("m:configuration/m:target/m:mkdir", namespace)
bundled_modules_path = (
    "${project.build.directory}/${project.build.finalName}/WEB-INF/bundledModules"
)
if (
    execution.findtext("m:phase", namespaces=namespace) != "prepare-package"
    or delete is None
    or delete.get("dir") != bundled_modules_path
    or mkdir is None
    or mkdir.get("dir") != bundled_modules_path
):
    print(
        "ERROR: bundledModules must be cleared and recreated before WAR packaging",
        file=sys.stderr,
    )
    raise SystemExit(1)
if "bundled_modules_entry='WEB-INF/bundledModules/'" not in artifact_collector:
    print("ERROR: runtime collector does not require the directory ZIP entry", file=sys.stderr)
    raise SystemExit(1)
if "WEB-INF/bundledModules/README.txt" in artifact_collector:
    print("ERROR: runtime collector still accepts the startup-warning marker", file=sys.stderr)
    raise SystemExit(1)
if openmrs_compose.count("OMRS_CONFIG_DATABASE: mariadb") != 1:
    print("ERROR: OpenMRS runtime is not bound to the MariaDB driver protocol", file=sys.stderr)
    raise SystemExit(1)
# Hibernate Search's default write-sync makes every item of the first OCL
# import wait for a Lucene disk commit; the D199 bundle then imports for hours
# and exceeds the OpenMRS initialization wait (HIS-0020 D203).
if openmrs_compose.count(
    "OMRS_EXTRA_HIBERNATE_SEARCH_INDEXING_PLAN_SYNCHRONIZATION_STRATEGY: read-sync"
) != 1:
    print("ERROR: OpenMRS search indexing does not use read-sync", file=sys.stderr)
    raise SystemExit(1)
if keycloak_compose.count("KC_CACHE: local") != 1:
    print("ERROR: single-replica Keycloak still enables cluster discovery", file=sys.stderr)
    raise SystemExit(1)
PY

mkdir -p "$frontend_dir/target" "$temporary_distro/target" \
  "$reference_content/configuration/backend_configuration/locationtags" \
  "$reference_content/target" \
  "$demo_content/configuration/backend_configuration/locations" \
  "$demo_content/target" \
  "$(dirname "$component_lock")" \
  "$final_modules" "$final_frontend" \
  "$ozone_initializer_source/ordertypes" \
  "$ozone_initializer_source/ocl" \
  "$final_initializer/ordertypes/02_ozone-distro" \
  "$final_initializer/locationtags/00_referenceapplication" \
  "$final_initializer/locations/01_referenceapplication-demo"
cp "$script_dir/../platform/openmrs-distro-referenceapplication/distro/pom.xml" \
  "$temporary_distro/pom.xml"
# The Ozone distro POM owns which inherited Reference Application files ship.
mkdir -p "$repo_root/ozone/ozone/distro"
cp "$script_dir/../ozone/ozone/distro/pom.xml" "$repo_root/ozone/ozone/distro/pom.xml"
printf '%s\n' '{"frontendModules":[]}' > "$frontend_dir/spa-assemble-config.json"
printf '%s\n' 'name,description' 'Login Location,Permitted during login' > \
  "$reference_content/configuration/backend_configuration/locationtags/locationtags.csv"
printf '%s\n' 'Uuid,Name' 'fixture-location,Fixture Location' > \
  "$demo_content/configuration/backend_configuration/locations/locations-core_demo.csv"
printf '%s\n' 'Uuid,Name' 'fixture-order-type,Fixture Order Type' > \
  "$ozone_initializer_source/ordertypes/clinical-orders.csv"
cp "$ozone_initializer_source/ordertypes/clinical-orders.csv" \
  "$final_initializer/ordertypes/02_ozone-distro/clinical-orders.csv"
python3 - "$frontend_dir" "$reference_zip" "$reference_content" "$demo_content" \
  "$final_initializer" "$unpacked_reference" "$ozone_initializer_source" <<'PY'
from pathlib import Path
import hashlib
import json
import sys
import zipfile

frontend = Path(sys.argv[1])
reference_zip = Path(sys.argv[2])
reference_content = Path(sys.argv[3])
demo_content = Path(sys.argv[4])
final_initializer = Path(sys.argv[5])
unpacked_reference = Path(sys.argv[6])
ozone_initializer_source = Path(sys.argv[7])
with zipfile.ZipFile(
    frontend / "target/distro-emr-frontend-3.7.1.zip", "w"
) as archive:
    archive.write(frontend / "spa-assemble-config.json", "spa-assemble-config.json")
packages = (
    (
        reference_content,
        "referenceapplication-1.4.0.zip",
        "referenceapplication",
        "locationtags/locationtags.csv",
    ),
    (
        demo_content,
        "referenceapplication-demo-1.9.2.0.1.zip",
        "referenceapplication-demo",
        "locations/locations-core_demo.csv",
    ),
)
with zipfile.ZipFile(reference_zip, "w") as distro:
    for package_root, archive_name, package, relative in packages:
        source = package_root / "configuration/backend_configuration" / relative
        with zipfile.ZipFile(package_root / "target" / archive_name, "w") as producer:
            producer.write(source, f"configuration/backend_configuration/{relative}")
        component, component_relative = relative.split("/", 1)
        distro.write(
            source,
            "sdk-distro/web/openmrs_config/"
            f"{component}/{package}/{component_relative}",
        )

# An inherited demo file the Ozone distro excludes: carried by every producer
# and the Reference Application distro, never by the final distro.
excluded = demo_content / "configuration/backend_configuration/drugs/drugs-core_demo.csv"
excluded.parent.mkdir(parents=True, exist_ok=True)
excluded.write_text("Uuid,Name\nfixture-demo-drug,Fixture Demo Drug\n")
with zipfile.ZipFile(demo_content / "target/referenceapplication-demo-1.9.2.0.1.zip", "a") as producer:
    producer.write(excluded, "configuration/backend_configuration/drugs/drugs-core_demo.csv")
with zipfile.ZipFile(reference_zip, "a") as distro:
    distro.write(excluded, "sdk-distro/web/openmrs_config/drugs/referenceapplication-demo/drugs-core_demo.csv")
unpacked_excluded = unpacked_reference / "drugs/referenceapplication-demo/drugs-core_demo.csv"
unpacked_excluded.parent.mkdir(parents=True, exist_ok=True)
unpacked_excluded.write_bytes(excluded.read_bytes())

ocl_source = reference_content / "configuration/backend_configuration/ocl/fixture-ocl.zip"
ocl_source.parent.mkdir(parents=True, exist_ok=True)
ocl_source.write_bytes(b"fixture OCL source archive\n")
with zipfile.ZipFile(
    reference_content / "target/referenceapplication-1.4.0.zip", "a"
) as producer:
    producer.write(
        ocl_source,
        "configuration/backend_configuration/ocl/fixture-ocl.zip",
    )
with zipfile.ZipFile(reference_zip, "a") as distro:
    distro.write(
        ocl_source,
        "sdk-distro/web/openmrs_config/ocl/referenceapplication/fixture-ocl.zip",
    )
unpacked_ocl = unpacked_reference / "ocl/referenceapplication/fixture-ocl.zip"
unpacked_ocl.parent.mkdir(parents=True, exist_ok=True)
unpacked_ocl.write_bytes(ocl_source.read_bytes())
bundle = final_initializer / "ocl/srx-ocl-bundle.zip"
bundle.parent.mkdir(parents=True, exist_ok=True)
# A real (tiny) export: one concept whose default English name a shipped
# Initializer concept CSV must not reuse under another UUID.
with zipfile.ZipFile(bundle, "w") as export_zip:
    export_zip.writestr("export.json", json.dumps({"concepts": [{
        "url": "/orgs/CIEL/sources/CIEL/concepts/1/",
        "external_id": "1AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
        "names": [{"locale": "en", "name": "Fixture Anesthesia",
                   "name_type": "FULLY_SPECIFIED", "locale_preferred": True}],
    }], "mappings": []}))
(final_initializer / "ocl/srx-ocl-bundle.fixture").write_bytes(bundle.read_bytes())
# Ozone's own OCL archive is a merger input staged as ozone-distro/<name>; it
# is consumed into the bundle and never packaged below 02_ozone-distro.
ozone_ocl_source = ozone_initializer_source / "ocl/ozone-fixture-ocl.zip"
ozone_ocl_source.write_bytes(b"fixture Ozone-owned OCL source archive\n")
manifest = {
    "inputs": [
        {
            "path": "referenceapplication/fixture-ocl.zip",
            "sha256": hashlib.sha256(ocl_source.read_bytes()).hexdigest(),
        },
        {
            "path": "ozone-distro/ozone-fixture-ocl.zip",
            "sha256": hashlib.sha256(ozone_ocl_source.read_bytes()).hexdigest(),
        },
    ],
    "counts": {"input_archives": 2},
    "bundle_sha256": hashlib.sha256(bundle.read_bytes()).hexdigest(),
}
(bundle.parent / "srx-ocl-bundle-manifest.json").write_text(json.dumps(manifest))
PY
cp "$frontend_dir/spa-assemble-config.json" \
  "$final_frontend/reference-application-spa-assemble-config.json"
cp "$reference_content/configuration/backend_configuration/locationtags/locationtags.csv" \
  "$final_initializer/locationtags/00_referenceapplication/locationtags.csv"
cp "$demo_content/configuration/backend_configuration/locations/locations-core_demo.csv" \
  "$final_initializer/locations/01_referenceapplication-demo/locations-core_demo.csv"
mkdir -p "$unpacked_reference/locationtags/referenceapplication" \
  "$unpacked_reference/locations/referenceapplication-demo"
cp "$reference_content/configuration/backend_configuration/locationtags/locationtags.csv" \
  "$unpacked_reference/locationtags/referenceapplication/locationtags.csv"
cp "$demo_content/configuration/backend_configuration/locations/locations-core_demo.csv" \
  "$unpacked_reference/locations/referenceapplication-demo/locations-core_demo.csv"

python3 - "$repo_root" "$component_lock" "$final_modules" <<'PY'
from pathlib import Path
import json
import shutil
import sys
import zipfile

root = Path(sys.argv[1])
component_lock = Path(sys.argv[2])
final_modules = Path(sys.argv[3])
module_ids = [f"fixture-{number:02d}" for number in range(1, 35)]
component_lock.write_text(json.dumps({"assemblies": {"openmrsOmods": module_ids}}))
for module_id in module_ids:
    name = f"{module_id}.omod"
    owner = root / "modules" / module_id
    (owner / "target").mkdir(parents=True)
    (owner / "pom.xml").write_text("<project/>\n")
    artifact = owner / "target" / name
    with zipfile.ZipFile(artifact, "w") as archive:
        archive.writestr(
            "config.xml",
            f"<module><id>{module_id}</id><version>1.0.0</version></module>",
        )
    shutil.copy2(artifact, final_modules / name)
    # These are assembly copies below target, not additional reactor owners.
    for assembly in (
        root / "ozone/ozone/maven-parent/target/maven-parent/distro/binaries/openmrs/modules",
        root / "ozone/ozone/maven-parent/target/ozone/distro/binaries/openmrs/modules",
    ):
        assembly.mkdir(parents=True, exist_ok=True)
        shutil.copy2(artifact, assembly / name)
PY

positive_output="$(bash "$verifier" "$repo_root")"
grep -Fq 'OPENMRS_MODULE_INVENTORY=PASS count=34' <<<"$positive_output"
grep -Fq '4 content files, 2 Ozone config files and 34 final OMODs match local reactor artifacts' <<<"$positive_output"
[ "$(stat -c '%a' "$final_modules/OMOD_SHA256SUMS")" = 644 ] || {
  echo 'ERROR: generated OMOD checksum manifest is not runtime-readable mode 0644' >&2
  exit 1
}

cp "$ozone_initializer_source/ordertypes/clinical-orders.csv" \
  "$final_initializer/ordertypes/clinical-orders.csv"
if bash "$verifier" "$repo_root" >"$repo_root/shadowed-ozone-config.log" 2>&1; then
  echo 'ERROR: duplicate unprefixed Ozone Initializer content was accepted' >&2
  exit 1
fi
grep -Fq 'duplicate unprefixed Ozone Initializer content' \
  "$repo_root/shadowed-ozone-config.log"
rm "$final_initializer/ordertypes/clinical-orders.csv"

mkdir -p "$final_initializer/ocl/02_ozone-distro"
cp "$ozone_initializer_source/ocl/ozone-fixture-ocl.zip" \
  "$final_initializer/ocl/02_ozone-distro/ozone-fixture-ocl.zip"
if bash "$verifier" "$repo_root" >"$repo_root/raw-ozone-ocl.log" 2>&1; then
  echo 'ERROR: a raw Ozone OCL archive beside the canonical bundle was accepted' >&2
  exit 1
fi
grep -Fq 'raw Ozone OCL source archive entered the packaged distro' \
  "$repo_root/raw-ozone-ocl.log"
rm -r "$final_initializer/ocl/02_ozone-distro"

printf '%s\n' 'changed Ozone OCL source' > \
  "$ozone_initializer_source/ocl/ozone-fixture-ocl.zip"
if bash "$verifier" "$repo_root" >"$repo_root/stale-ozone-ocl.log" 2>&1; then
  echo 'ERROR: a bundle manifest not binding current Ozone OCL source was accepted' >&2
  exit 1
fi
grep -Fq 'canonical OCL bundle manifest does not bind current source: ozone-distro/ozone-fixture-ocl.zip' \
  "$repo_root/stale-ozone-ocl.log"
printf '%s\n' 'fixture Ozone-owned OCL source archive' > \
  "$ozone_initializer_source/ocl/ozone-fixture-ocl.zip"

mkdir -p "$final_initializer/drugs/01_referenceapplication-demo"
cp "$demo_content/configuration/backend_configuration/drugs/drugs-core_demo.csv" \
  "$final_initializer/drugs/01_referenceapplication-demo/drugs-core_demo.csv"
if bash "$verifier" "$repo_root" >"$repo_root/excluded-demo.log" 2>&1; then
  echo 'ERROR: a distro-excluded Reference Application file in the final distro was accepted' >&2
  exit 1
fi
grep -Fq 'distro-excluded Reference Application content entered the final distro' \
  "$repo_root/excluded-demo.log"
rm -r "$final_initializer/drugs"

mkdir -p "$final_root/configs/bahmniemr"
if bash "$verifier" "$repo_root" >"$repo_root/donor-content.log" 2>&1; then
  echo 'ERROR: reference-only Bahmni distro content was accepted' >&2
  exit 1
fi
grep -Fq 'reference-only Bahmni donor content entered the assembled distro' \
  "$repo_root/donor-content.log"
rmdir "$final_root/configs/bahmniemr"

mv "$final_modules/fixture-34.omod" "$repo_root/fixture-34.omod"
if bash "$verifier" "$repo_root" >"$repo_root/missing-module.log" 2>&1; then
  echo 'ERROR: missing locked OMOD was accepted' >&2
  exit 1
fi
grep -Fq 'missing=fixture-34' "$repo_root/missing-module.log"
mv "$repo_root/fixture-34.omod" "$final_modules/fixture-34.omod"

python3 - "$final_modules/unexpected.omod" <<'PY'
from pathlib import Path
import sys
import zipfile

with zipfile.ZipFile(Path(sys.argv[1]), "w") as archive:
    archive.writestr(
        "config.xml",
        "<module><id>unexpected</id><version>1.0.0</version></module>",
    )
PY
if bash "$verifier" "$repo_root" >"$repo_root/unexpected-module.log" 2>&1; then
  echo 'ERROR: unexpected OMOD was accepted' >&2
  exit 1
fi
grep -Fq 'unexpected=unexpected' "$repo_root/unexpected-module.log"
rm "$final_modules/unexpected.omod"

python3 - "$final_initializer/ocl/srx-ocl-bundle-manifest.json" <<'PY'
from pathlib import Path
import json
import sys

manifest_path = Path(sys.argv[1])
manifest = json.loads(manifest_path.read_text())
manifest["inputs"][0]["path"] = "00_referenceapplication/fixture-ocl.zip"
manifest_path.write_text(json.dumps(manifest))
PY
if bash "$verifier" "$repo_root" >"$repo_root/prefixed-ocl-path.log" 2>&1; then
  echo 'ERROR: post-merge OCL package prefix was accepted as a native manifest path' >&2
  exit 1
fi
grep -Fq 'canonical OCL bundle manifest does not bind current source' \
  "$repo_root/prefixed-ocl-path.log"
python3 - "$final_initializer/ocl/srx-ocl-bundle-manifest.json" <<'PY'
from pathlib import Path
import json
import sys

manifest_path = Path(sys.argv[1])
manifest = json.loads(manifest_path.read_text())
manifest["inputs"][0]["path"] = "referenceapplication/fixture-ocl.zip"
manifest_path.write_text(json.dumps(manifest))
PY

printf '%s\n' 'stale content' > \
  "$final_initializer/locations/01_referenceapplication-demo/locations-core_demo.csv"
if bash "$verifier" "$repo_root" >"$repo_root/stale-content.log" 2>&1; then
  echo 'ERROR: stale final Initializer content was accepted' >&2
  exit 1
fi
grep -Fq 'final Ozone Initializer content is not current source' \
  "$repo_root/stale-content.log"
cp "$demo_content/configuration/backend_configuration/locations/locations-core_demo.csv" \
  "$final_initializer/locations/01_referenceapplication-demo/locations-core_demo.csv"

printf '%s\n' 'stale generated SDK content' > \
  "$unpacked_reference/locations/referenceapplication-demo/locations-core_demo.csv"
if bash "$verifier" "$repo_root" >"$repo_root/stale-sdk-content.log" 2>&1; then
  echo 'ERROR: stale generated SDK content was accepted' >&2
  exit 1
fi
grep -Fq 'generated Reference Application SDK content is not current source' \
  "$repo_root/stale-sdk-content.log"
cp "$demo_content/configuration/backend_configuration/locations/locations-core_demo.csv" \
  "$unpacked_reference/locations/referenceapplication-demo/locations-core_demo.csv"

printf '%s\n' 'stale canonical bundle' > \
  "$final_initializer/ocl/srx-ocl-bundle.zip"
if bash "$verifier" "$repo_root" >"$repo_root/stale-ocl-bundle.log" 2>&1; then
  echo 'ERROR: stale canonical OCL bundle was accepted' >&2
  exit 1
fi
grep -Fq 'canonical OCL bundle hash does not match manifest' \
  "$repo_root/stale-ocl-bundle.log"
cp "$final_initializer/ocl/srx-ocl-bundle.fixture" "$final_initializer/ocl/srx-ocl-bundle.zip"

mkdir -p "$final_initializer/concepts/01_referenceapplication-demo"
printf '%s\n' 'Uuid,Void/Retire,Fully specified name:en' \
  'fixture-demo-concept,,Fixture anesthesia' > \
  "$final_initializer/concepts/01_referenceapplication-demo/fixture-concepts.csv"
if bash "$verifier" "$repo_root" >"$repo_root/name-collision.log" 2>&1; then
  echo 'ERROR: a concept CSV reusing an OCL default name under another UUID was accepted' >&2
  exit 1
fi
grep -Fq 'concept CSV default name collides with OCL bundle concept' "$repo_root/name-collision.log"
printf '%s\n' 'Uuid,Void/Retire,Fully specified name:en' \
  '1AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA,,Fixture anesthesia' > \
  "$final_initializer/concepts/01_referenceapplication-demo/fixture-concepts.csv"
bash "$verifier" "$repo_root" >/dev/null
mkdir -p "$final_initializer/concepts/02_ozone-distro"
printf '%s\n' 'Uuid,Void/Retire,Fully specified name:en' \
  'fixture-generic,,HERBAL TEA' 'fixture-form,,Herbal Tea' > \
  "$final_initializer/concepts/02_ozone-distro/fixture-staged.csv"
if bash "$verifier" "$repo_root" >"$repo_root/csv-name-collision.log" 2>&1; then
  echo 'ERROR: two concept CSV rows sharing a default name under different UUIDs were accepted' >&2
  exit 1
fi
grep -Fq 'concept CSV default name collides with concept CSV row' "$repo_root/csv-name-collision.log"
rm -r "$final_initializer/concepts"

duplicate="$repo_root/modules/duplicate-owner"
mkdir -p "$duplicate/target"
printf '<project/>\n' > "$duplicate/pom.xml"
cp "$repo_root/modules/fixture-01/target/fixture-01.omod" \
  "$duplicate/target/fixture-01.omod"
if bash "$verifier" "$repo_root" >"$repo_root/negative.log" 2>&1; then
  echo 'ERROR: duplicate direct target owner was accepted' >&2
  exit 1
fi
grep -Fq 'fixture-01.omod has 2 local reactor owners' "$repo_root/negative.log"

startup_home="$repo_root/startup-home"
startup_modules="$startup_home/distribution/openmrs_modules"
mkdir -p "$startup_modules" \
  "$startup_home/data/modules/stale-directory" \
  "$startup_home/data/owa" \
  "$startup_home/data/configuration" \
  "$startup_home/data/frontend" \
  "$repo_root/startup-work"
cat > "$startup_home/data/openmrs-runtime.properties" <<'EOF'
connection.driver_class=com.mysql.jdbc.Driver
connection.url=jdbc:mysql://stale-db:3306/stale
custom.retained.property=yes
EOF
cp "$repo_root/modules/fixture-01/target/fixture-01.omod" "$startup_modules/"
cp "$repo_root/modules/fixture-02/target/fixture-02.omod" "$startup_modules/"
(
  cd "$startup_modules"
  sha256sum fixture-01.omod fixture-02.omod > OMOD_SHA256SUMS
)
printf 'stale\n' > "$startup_home/data/modules/stale.omod"
printf 'hidden stale\n' > "$startup_home/data/modules/.stale"
printf 'nested stale\n' > "$startup_home/data/modules/stale-directory/stale.txt"
(
  cd "$repo_root/startup-work"
  OMRS_HOME="$startup_home" OMRS_DB=mariadb \
    OMRS_DB_HOSTNAME=fixture-db OMRS_DB_PORT=3307 OMRS_DB_NAME=fixture \
    OMRS_DB_ARGS='?useUnicode=true' \
    bash "$script_dir/../platform/openmrs-core/startup-init.sh"
) >"$repo_root/startup-init.log"
grep -Fq 'OPENMRS_RUNTIME_MODULES=PASS count=2' "$repo_root/startup-init.log"
grep -Fxq 'connection.driver_class=org.mariadb.jdbc.Driver' \
  "$startup_home/data/openmrs-runtime.properties"
grep -Fxq 'connection.url=jdbc:mariadb://fixture-db:3307/fixture?useUnicode=true' \
  "$startup_home/data/openmrs-runtime.properties"
grep -Fxq 'custom.retained.property=yes' \
  "$startup_home/data/openmrs-runtime.properties"
! grep -Fq 'com.mysql.jdbc.Driver' "$startup_home/data/openmrs-runtime.properties"
! grep -Fq 'jdbc:mysql://stale-db' "$startup_home/data/openmrs-runtime.properties"
[ -d "$startup_home/data/modules" ]
[ ! -e "$startup_home/data/modules/.stale" ]
[ ! -e "$startup_home/data/modules/stale.omod" ]
[ ! -e "$startup_home/data/modules/stale-directory" ]
cmp -s "$startup_modules/fixture-01.omod" "$startup_home/data/modules/fixture-01.omod"
cmp -s "$startup_modules/fixture-02.omod" "$startup_home/data/modules/fixture-02.omod"

printf 'tampered\n' >> "$startup_modules/fixture-01.omod"
printf 'preserve on failed verification\n' > "$startup_home/data/modules/preserved.omod"
if (
  cd "$repo_root/startup-work"
  OMRS_HOME="$startup_home" OMRS_DB=mariadb \
    bash "$script_dir/../platform/openmrs-core/startup-init.sh"
) >"$repo_root/startup-tamper.log" 2>&1; then
  echo 'ERROR: tampered distribution OMOD was accepted at startup' >&2
  exit 1
fi
grep -Fq 'FAILED' "$repo_root/startup-tamper.log"
[ -f "$startup_home/data/modules/preserved.omod" ] || {
  echo 'ERROR: failed distribution verification deleted the retained runtime modules' >&2
  exit 1
}

mv "$startup_modules" "$startup_home/distribution/openmrs_modules-missing"
if (
  cd "$repo_root/startup-work"
  OMRS_HOME="$startup_home" OMRS_DB=mariadb \
    bash "$script_dir/../platform/openmrs-core/startup-init.sh"
) >"$repo_root/startup-missing.log" 2>&1; then
  echo 'ERROR: missing distribution module directory was accepted at startup' >&2
  exit 1
fi
grep -Fq 'distribution module directory is missing' "$repo_root/startup-missing.log"
[ -f "$startup_home/data/modules/preserved.omod" ] || {
  echo 'ERROR: missing distribution inventory deleted the retained runtime modules' >&2
  exit 1
}

echo 'OpenMRS distro provenance fixtures: exact inventory and content chain enforced; assembly copies ignored; stale content and duplicate owners rejected'
