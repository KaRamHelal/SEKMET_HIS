#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
reset="$root/tools/reset-egypt-v2-data.sh"
seed="$root/tools/seed-egypt-v2.sh"
runtime="$root/tools/verify-egypt-v2-runtime.sh"
d20="$root/deploy/compose/docker-compose-d20.yml"
build="$root/deploy/compose/docker-compose-build.yml"
demo="$root/ozone/ozone-docker-compose/docker-compose-demo.yml"
orthanc_eip="$root/ozone/ozone-docker-compose/docker-compose-eip-openmrs-orthanc.yml"
liquibase="$root/ozone/ozone/distro/configs/openmrs/initializer_config/liquibase/liquibase.xml"
openmrs_compose="$root/ozone/ozone-docker-compose/docker-compose-openmrs.yml"

for retired in \
  "$root/tools/reseed-egypt-v2.sh" \
  "$root/tools/reseed-egypt-v2" \
  "$root/tools/test-reseed-egypt-v2-sql.sh"; do
  [ ! -e "$retired" ] || { echo "retired combined reseed remains: $retired" >&2; exit 1; }
done

grep -Fq -- '--confirm RESET-EGYPT-V2-DATA' "$reset"
grep -Fq 'valid_identity "$db" && valid_identity "$user"' "$reset"
! grep -Fq '[[ "$db"' "$reset"
grep -Fq -- '--confirm SEED-EGYPT-V2' "$seed"
grep -Fq 'run --rm --no-deps demo-data' "$seed"
grep -Fq 'verify-egypt-v2-runtime.sh' "$seed"
grep -Fq -- '--wait' "$seed"
# The golden-isolated second stack is retired (HIS-0020 D219).
! grep -Fq 'golden-isolated' "$seed"
! grep -Fq 'supports the live golden scope only' "$seed"
grep -Fq 'profiles: [manual-seed]' "$d20"
grep -A6 '^  demo-data:' "$d20" | grep -Fq 'restart: "no"'
grep -Fq 'KEYCLOAK_USER_CREATION_ENABLED=false' "$demo"

if grep -Eq 'seed-egypt-v2|run .*demo-data|up .*demo-data' "$reset"; then
  echo "data reset invokes the seed owner" >&2; exit 1
fi
if grep -Eq 'reset-egypt-v2|reset-live-golden|down -v|TRUNCATE|DELETE[[:space:]]+FROM' "$seed"; then
  echo "seed trigger invokes reset or deletion behavior" >&2; exit 1
fi
if grep -Eq 'debezium_event_queue|sender_retry_queue|drain|quarantine|resume-after' "$reset" "$seed"; then
  echo "manual lifecycle contains an EIP drain/quarantine/resume cycle" >&2; exit 1
fi
if grep -Eq 'OMRS_EXTRA_HIBERNATE|HIBERNATE_SEARCH_INDEXING|COMMIT__INTERVAL' "$build"; then
  echo "non-canonical Hibernate behavior remains in OpenMRS runtime configuration" >&2; exit 1
fi
if grep -Fq 'map_patient_phone_to_fhir_contact_point_20260826' "$liquibase"; then
  echo "unauthorized patient-phone database migration remains in OpenMRS initializer configuration" >&2; exit 1
fi

# Every start is fail_on_error unless build --skip-content (HIS-0020 D215)
# deliberately chooses continue_on_error.
grep -Fq 'OMRS_EXTRA_INITIALIZER_STARTUP_LOAD: "${SRX_INITIALIZER_STARTUP_LOAD:-fail_on_error}"' "$openmrs_compose"
grep -Fq 'INITIALIZER_MODE="${SRX_INITIALIZER_STARTUP_LOAD:-fail_on_error}"' \
  "$root/tools/wait-openmrs-initialization.sh"
# A cold first start imports OCL, concept and drug rows for about two hours
# while logging almost nothing (HIS-0020 D208): the wait must allow it and
# count those native rows as progress, or it fails a healthy import.
grep -Fxq 'TIMEOUT_SECONDS=5400' "$root/tools/wait-openmrs-initialization.sh"
grep -Fxq '  TIMEOUT_SECONDS=14400' "$root/tools/wait-openmrs-initialization.sh"
grep -Fq '[ "${SRX_COLD_START:-0}" != 1 ] || rows="$(database_progress)"' \
  "$root/tools/wait-openmrs-initialization.sh"
grep -Fq 'FROM openconceptlab_item) + (SELECT COUNT(*) FROM concept) + (SELECT COUNT(*) FROM drug)' \
  "$root/tools/wait-openmrs-initialization.sh"

grep -Fq 'DEBEZIUM_OFFSET_FILENAME=/eip-home/.offsets.txt' \
  "$root/ozone/ozone-docker-compose/docker-compose-eip-odoo-openmrs.yml"
grep -Fq 'DEBEZIUM_HISTORY_FILENAME=/eip-home/.history.txt' \
  "$root/ozone/ozone-docker-compose/docker-compose-eip-openmrs-senaite.yml"
for marker in \
  'DEBEZIUM_OFFSET_FILENAME=/eip-home/.offsets.txt' \
  'DEBEZIUM_HISTORY_FILENAME=/eip-home/.history.txt' \
  'eip-home-orthanc:/eip-home'; do
  grep -Fq "$marker" "$orthanc_eip" || {
    echo "Orthanc EIP persistent-state contract is missing: $marker" >&2
    exit 1
  }
done
grep -Fq 'absent\|absent|present\|present' "$seed"
grep -Fq 'complete V2 state requires established EIP offsets' "$seed"
grep -Fq 'empty demo cohort has asymmetric or invalid EIP offsets' "$seed"
grep -Fq "t.name='demo_patient' AND pa.value='true'" "$seed"
grep -Fq '[ "$demo_count" = 0 ]' "$seed"
grep -Fq 'EIP schema history is not established' "$seed"

if grep -Eq 'DELETE[[:space:]]+FROM|TRUNCATE|COMMIT|transaction\.commit|api\.catalog_object| stop | restart ' "$runtime"; then
  echo "V2 runtime verifier contains mutation or service control" >&2; exit 1
fi

bash -n "$reset" "$seed" "$runtime" "$root/tools/wait-openmrs-initialization.sh"
echo "EGYPT_V2_SEED_BOUNDARY_TEST=PASS reset=manual seed=manual automatic-seed=absent verifier=read-only eip-drain=absent"
