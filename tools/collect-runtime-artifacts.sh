#!/usr/bin/env bash
# Collect the runtime outputs of the one authoritative Maven reactor pass.
set -euo pipefail

repo_root="${1:?repository root required}"
out="${2:?output directory required}"
revision="${3:?source revision required}"

rm -rf "$out"
mkdir -p \
  "$out/openmrs/core" \
  "$out/openmrs/modules" \
  "$out/eip-client" \
  "$out/fhir-odoo" \
  "$out/demo-data" \
  "$out/analytics" \
  "$out/distro/configs/analytics" \
  "$out/distro/srx-runtime/deploy" \
  "$out/distro/srx-runtime/proxy" \
  "$out/distro/srx-runtime/openmrs" \
  "$out/distro/srx-runtime/logging" \
  "$out/distro/srx-runtime/orthanc"

copy_one() {
  local pattern="$1" destination="$2" label="$3"
  local -a matches=()
  while IFS= read -r match; do matches+=("$match"); done < <(compgen -G "$repo_root/$pattern" || true)
  if [ "${#matches[@]}" -ne 1 ]; then
    echo "ERROR: expected one $label artifact for $pattern; found ${#matches[@]}" >&2
    printf '  %s\n' "${matches[@]:-}" >&2
    exit 1
  fi
  cp "${matches[0]}" "$destination"
}

copy_one 'platform/openmrs-core/webapp/target/openmrs.war' \
  "$out/openmrs/core/openmrs.war" 'OpenMRS WAR'
bundled_modules_entry='WEB-INF/bundledModules/'
bundled_modules_count="$(
  unzip -Z1 "$out/openmrs/core/openmrs.war" "$bundled_modules_entry" 2>/dev/null \
    | grep -Fxc "$bundled_modules_entry" || true
)"
[ "$bundled_modules_count" -eq 1 ] || {
  echo "ERROR: OpenMRS WAR does not retain exactly one empty bundledModules directory" >&2
  exit 1
}
bundled_modules_files="$(
  unzip -Z1 "$out/openmrs/core/openmrs.war" 2>/dev/null \
    | grep -E '^WEB-INF/bundledModules/.+' || true
)"
[ -z "$bundled_modules_files" ] || {
  echo "ERROR: OpenMRS WAR bundledModules directory is not empty:" >&2
  printf '  %s\n' "$bundled_modules_files" >&2
  exit 1
}
copy_one 'integration/eip-client/app/target/eip-client.zip' \
  "$out/eip-client/eip-client.zip" 'EIP client distribution'
copy_one 'integration/fhir-odoo/fhir-odoo-app/target/fhir-odoo-app-*.jar' \
  "$out/fhir-odoo/fhir-odoo.jar" 'FHIR Odoo application'
copy_one 'ozone/ozone-demo-data/target/ozone-demo-data.jar' \
  "$out/demo-data/ozone-demo-data.jar" 'Ozone demo-data application'
copy_one 'analytics/ozone-flink-jobs/target/flink-jobs-*-etl-streaming.jar' \
  "$out/analytics/streaming-etl-job.jar" 'Ozone analytics streaming job'
copy_one 'analytics/debezium-timestamp-converter/target/TimestampConverter-*.jar' \
  "$out/analytics/TimestampConverter.jar" 'Debezium timestamp converter'

cp -a "$repo_root/analytics/ozone-analytics-queries/analytics/." \
  "$out/distro/configs/analytics/"

distro_dir="$repo_root/ozone/ozone/distro/target/ozone-distro-1.0.0-SNAPSHOT"
[ -d "$distro_dir" ] || {
  echo "ERROR: assembled Ozone distro missing: $distro_dir" >&2
  exit 1
}
cp -a "$distro_dir/." "$out/distro/"

# Source-owned runtime files that used to be mounted from the moving primary
# VPS checkout are part of the immutable artifact bundle. Activation creates a
# writable runtime copy for env-substitution; the release template remains
# byte-stable for comparison and rollback.
for helper in keycloak-db-reconcile.sh eip-mysql-reconcile.sh; do
  cp "$repo_root/deploy/$helper" "$out/distro/srx-runtime/deploy/$helper"
done
cp "$repo_root/ozone/ozone-docker-compose/proxy/nginx.conf" \
  "$out/distro/srx-runtime/proxy/nginx.conf"
cp "$repo_root/ozone/ozone-docker-compose/proxy/default.conf.template" \
  "$out/distro/srx-runtime/proxy/default.conf.template"
cp -a "$repo_root/deploy/branding/." "$out/distro/srx-runtime/proxy/branding/"
cp "$repo_root/ozone/ozone-docker-compose/openmrs/log4j2.xml" \
  "$out/distro/srx-runtime/openmrs/log4j2.xml"
cp "$repo_root/ozone/ozone-docker-compose/openmrs/tomcat/server.xml" \
  "$out/distro/srx-runtime/openmrs/server.xml"
cp "$repo_root/ozone/ozone-docker-compose/logging/loki-config.yaml" \
  "$out/distro/srx-runtime/logging/loki-config.yaml"
cp "$repo_root/ozone/ozone-docker-compose/logging/agent-config.yaml" \
  "$out/distro/srx-runtime/logging/agent-config.yaml"
cp "$repo_root/deploy/config/orthanc/permissions.json" \
  "$out/distro/srx-runtime/orthanc/permissions.json"
cp "$repo_root/deploy/compose/zz-orthanc.conf.template" \
  "$out/distro/srx-runtime/orthanc/zz-orthanc.conf.template"

# The Ozone distro resolves EIP route JARs through Maven's local repository.
# In a parallel warm reactor that repository can still expose the preceding
# same-SNAPSHOT byte stream even after the owning route module has rebuilt.
# The shared eip-client then starts successfully with stale application code,
# because routes are mounted from this distro rather than baked into its image.
# Overlay the completed reactor outputs only after the whole reactor has
# finished, making the route boundary identical to its source-built owner.
copy_route() {
  local pattern="$1" artifact_id="$2" label="$3"
  local destination="$out/distro/binaries/$artifact_id"
  local -a matches=()
  while IFS= read -r match; do matches+=("$match"); done < <(compgen -G "$repo_root/$pattern" || true)
  if [ "${#matches[@]}" -ne 1 ]; then
    echo "ERROR: expected one $label route artifact for $pattern; found ${#matches[@]}" >&2
    printf '  %s\n' "${matches[@]:-}" >&2
    exit 1
  fi
  mkdir -p "$destination"
  find "$destination" -maxdepth 1 -type f -name '*.jar' -delete
  cp "${matches[0]}" "$destination/$(basename "${matches[0]}")"
}

copy_route \
  'integration/eip-odoo-openmrs/odoo-openmrs/target/eip-odoo-openmrs-*.jar' \
  'eip-odoo-openmrs' 'Odoo OpenMRS'
copy_route \
  'integration/eip-openmrs-senaite/senaite-openmrs/target/eip-openmrs-senaite-*.jar' \
  'eip-openmrs-senaite' 'OpenMRS SENAITE'

if [ "${ENABLE_ORTHANC:-true}" = true ]; then
  copy_route \
    'integration/eip-openmrs-orthanc/openmrs-orthanc/target/eip-openmrs-orthanc-*.jar' \
    'eip-openmrs-orthanc' 'OpenMRS Orthanc'
fi

modules="$distro_dir/binaries/openmrs/modules"
module_count="$(find "$modules" -maxdepth 1 -type f -name '*.omod' | wc -l)"
[ "$module_count" -ge 34 ] || {
  echo "ERROR: expected at least 34 assembled OpenMRS OMODs; found $module_count" >&2
  exit 1
}
cp -a "$modules/." "$out/openmrs/modules/"

printf '%s\n' "$revision" > "$out/MAVEN_INPUT_REVISION"
printf '%s\n' "$revision" > "$out/SOURCE_REVISION"
(
  cd "$out"
  find . -type f ! -name SHA256SUMS -print0 \
    | sort -z \
    | xargs -0 sha256sum > SHA256SUMS
)

echo "runtime artifact bundle: $module_count OMODs, revision $revision"
