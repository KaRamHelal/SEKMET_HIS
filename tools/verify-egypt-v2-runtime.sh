#!/usr/bin/env bash
# Read-only Egyptian V2 and cross-owner runtime verification. VPS only.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE=(bash "$ROOT/deploy/srx-compose.sh")
WAIT=false

case "${1:-}" in
  "") ;;
  --wait) WAIT=true ;;
  *) echo "usage: $0 [--wait]" >&2; exit 2 ;;
esac
[ "$#" -le 1 ] || { echo "usage: $0 [--wait]" >&2; exit 2; }
[ -f "$ROOT/deploy/srx-compose.sh" ] || {
  echo "Egyptian V2 runtime verification requires a valid repository checkout" >&2
  exit 78
}

env_value() { sed -n "s/^$1=//p" "$2" | tail -n1; }
TARGET="$(env_value NUMBER_OF_DEMO_PATIENTS "$ROOT/deploy/golden.env")"
ANALYTICS_DB="$(env_value ANALYTICS_DB_NAME "$ROOT/deploy/golden.env")"
EXPECTED_JOBS="$(env_value ANALYTICS_EXPECTED_JOB_COUNT "$ROOT/deploy/golden.env")"
ORTHANC_ENABLED="$(env_value ENABLE_ORTHANC "$ROOT/deploy/golden.env")"
HOSPITAL_TIMEZONE="$(env_value TIMEZONE "$ROOT/deploy/golden.env")"
[ "$TARGET" = 25 ] || { echo "Egyptian V2 requires exactly 25 patients, found ${TARGET:-absent}" >&2; exit 65; }

mysql_query() {
  local query="$1"
  "${COMPOSE[@]}" exec -T -e SRX_OPENMRS_DB=openmrs mysql sh -eu -c '
    exec mariadb --default-character-set=utf8mb4 -N -B -uroot -p"$MYSQL_ROOT_PASSWORD" "$SRX_OPENMRS_DB" -e "$1"
  ' sh "$query"
}

postgres_query() {
  local database="$1" query="$2"
  "${COMPOSE[@]}" exec -T -e SRX_DATABASE="$database" postgresql sh -eu -c '
    export PGPASSWORD="$POSTGRES_PASSWORD"
    exec psql -X -qAt -F "$(printf "\t")" -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$SRX_DATABASE" -c "$1"
  ' sh "$query"
}

seed_snapshot() {
  mysql_query "
    SELECT CONCAT(
      (SELECT COUNT(DISTINCT p.patient_id)
         FROM patient p
         JOIN person_attribute pa ON pa.person_id=p.patient_id AND pa.voided=0
         JOIN person_attribute_type pat ON pat.person_attribute_type_id=pa.person_attribute_type_id
        WHERE p.voided=0 AND pat.name='demo_patient' AND pa.value='true'),'|',
      (SELECT COUNT(*) FROM visit),'|',
      (SELECT COUNT(*) FROM encounter),'|',
      (SELECT COUNT(*) FROM obs),'|',
      (SELECT property_value FROM global_property WHERE property='referencedemodata.createDemoPatientsOnNextStartup'),'|',
      (SELECT property_value FROM global_property WHERE property='referencedemodata.started')
    )"
}

wait_for_seed() {
  local snapshot count stable=0 last="" started=$SECONDS progressed=$SECONDS
  while ((SECONDS - started < 2700)); do
    snapshot="$(seed_snapshot)"
    count="${snapshot%%|*}"
    if [ "$snapshot" != "$last" ]; then
      progressed=$SECONDS
      printf 'EGYPT_V2_PROGRESS elapsed_seconds=%s snapshot=%s\n' "$((SECONDS - started))" "$snapshot"
    fi
    if [ "$count" = "$TARGET" ] && [[ "$snapshot" == *'|0|true' ]]; then
      if [ "$snapshot" = "$last" ]; then stable=$((stable + 1)); else stable=0; fi
    else
      stable=0
    fi
    [ "$stable" -ge 6 ] && return
    ((SECONDS - progressed < 300)) || break
    last="$snapshot"
    sleep 5
  done
  echo "Egyptian V2 did not stabilize: snapshot=${snapshot:-absent} elapsed_seconds=$((SECONDS - started)) idle_seconds=$((SECONDS - progressed))" >&2
  exit 70
}

declare -A CHECK_STATUS=()
failures=()
blocked=()

run_check() {
  local name="$1" function="$2" dependency rc
  shift 2
  for dependency in "$@"; do
    if [ "${CHECK_STATUS[$dependency]:-NOT_RUN}" != PASS ]; then
      CHECK_STATUS["$name"]=BLOCKED
      blocked+=("$name:$dependency")
      echo "EGYPT_V2_CHECK=BLOCKED check=$name dependency=$dependency dependency_status=${CHECK_STATUS[$dependency]:-NOT_RUN}" >&2
      return
    fi
  done

  set +e
  (set -e; "$function")
  rc=$?
  set -e
  if [ "$rc" -eq 0 ]; then
    CHECK_STATUS["$name"]=PASS
    echo "EGYPT_V2_CHECK=PASS check=$name"
  else
    CHECK_STATUS["$name"]=FAIL
    failures+=("$name:$rc")
    echo "EGYPT_V2_CHECK=FAIL check=$name exit=$rc" >&2
  fi
}

check_seed() {
if [ "$WAIT" = true ]; then
  wait_for_seed
else
  snapshot="$(seed_snapshot)"
  [ "${snapshot%%|*}" = "$TARGET" ] && [[ "$snapshot" == *'|0|true' ]] || {
    echo "Egyptian V2 is not complete: snapshot=$snapshot" >&2
    exit 70
  }
fi
}

check_hospital_timezone() {
local reference_instant='2026-07-15 12:00:00+00' expected_local='2026-07-15T15:00:00'
local expected_senaite='2026-01-15T14:00:00+0200|2026-07-15T15:00:00+0300|2026-04-23T23:59:00+0200|2026-04-24T01:00:00+0300|2026-10-29T23:59:00+0300|2026-10-29T23:00:00+0200'
[ "$HOSPITAL_TIMEZONE" = Africa/Cairo ] || {
  echo "Hospital timezone configuration failed: expected=Africa/Cairo actual=${HOSPITAL_TIMEZONE:-absent}" >&2
  exit 70
}

senaite_local="$(
  "${COMPOSE[@]}" exec -T senaite bin/instance run /dev/stdin 2>/dev/null <<'PY' | tail -n 1
import datetime
import os
import pytz

assert os.environ.get("TZ") == "Africa/Cairo"
instants = (
    (2026, 1, 15, 12, 0, 0),
    (2026, 7, 15, 12, 0, 0),
    (2026, 4, 23, 21, 59, 0),
    (2026, 4, 23, 22, 0, 0),
    (2026, 10, 29, 20, 59, 0),
    (2026, 10, 29, 21, 0, 0),
)
zone = pytz.timezone(os.environ["TZ"])
print("|".join(
    datetime.datetime(*value, tzinfo=pytz.UTC).astimezone(zone).strftime(
        "%Y-%m-%dT%H:%M:%S%z"
    )
    for value in instants
))
PY
)"
senaite_os="$("${COMPOSE[@]}" exec -T senaite sh -eu -c '
result=""
for epoch in 1768478400 1784116800 1776981540 1776981600 1793307540 1793307600; do
  value="$(TZ="$TZ" date -d "@$epoch" "+%Y-%m-%dT%H:%M:%S%z")"
  result="${result}${result:+|}${value}"
done
printf "%s\n" "$result"
')"
odoo_local="$(postgres_query odoo "
  SET TIME ZONE '$HOSPITAL_TIMEZONE';
  SELECT to_char(TIMESTAMPTZ '$reference_instant', 'YYYY-MM-DD\"T\"HH24:MI:SS')")"
analytics_local="$(postgres_query "$ANALYTICS_DB" "
  SET TIME ZONE '$HOSPITAL_TIMEZONE';
  SELECT to_char(TIMESTAMPTZ '$reference_instant', 'YYYY-MM-DD\"T\"HH24:MI:SS')")"

[ "$senaite_local" = "$expected_senaite" ] &&
  [ "$senaite_os" = "$expected_senaite" ] &&
  [ "$odoo_local" = "$expected_local" ] &&
  [ "$analytics_local" = "$expected_local" ] || {
    echo "Hospital timezone instant readback failed: expected_senaite=$expected_senaite app=$senaite_local os=$senaite_os expected_shared=$expected_local odoo=$odoo_local analytics=$analytics_local" >&2
    exit 70
  }
echo "HOSPITAL_TIMEZONE_READBACK=PASS timezone=$HOSPITAL_TIMEZONE winter_summer_edges=6 reference_utc=2026-07-15T12:00:00Z local=$expected_local"
}

check_completeness() {
completeness="$(mysql_query "
  SELECT CONCAT(
    (SELECT COUNT(DISTINCT p.patient_id) FROM patient p JOIN person_attribute pa ON pa.person_id=p.patient_id AND pa.voided=0 JOIN person_attribute_type pat ON pat.person_attribute_type_id=pa.person_attribute_type_id WHERE p.voided=0 AND pat.name='demo_patient' AND pa.value='true'),'|',
    (SELECT COUNT(DISTINCT p.patient_id) FROM patient p JOIN person_attribute pa ON pa.person_id=p.patient_id AND pa.voided=0 JOIN person_attribute_type pat ON pat.person_attribute_type_id=pa.person_attribute_type_id JOIN person_name n ON n.person_id=p.patient_id AND n.voided=0 JOIN person_address a ON a.person_id=p.patient_id AND a.voided=0 JOIN person_attribute phone ON phone.person_id=p.patient_id AND phone.voided=0 JOIN person_attribute_type phone_type ON phone_type.person_attribute_type_id=phone.person_attribute_type_id WHERE p.voided=0 AND pat.name='demo_patient' AND pa.value='true' AND n.given_name<>'' AND n.middle_name<>'' AND n.family_name<>'' AND a.country='مصر' AND a.state_province<>'' AND a.city_village<>'' AND a.address1<>'' AND phone_type.uuid='14d4f066-15f5-102d-96e4-000c29c2a5d7' AND phone.value REGEXP '^01[0-9]{9}$'),'|',
    (SELECT COUNT(DISTINCT p.patient_id) FROM patient p JOIN person_attribute pa ON pa.person_id=p.patient_id AND pa.voided=0 JOIN person_attribute_type pat ON pat.person_attribute_type_id=pa.person_attribute_type_id WHERE p.voided=0 AND pat.name='demo_patient' AND pa.value='true'),'|',
    (SELECT COUNT(DISTINCT p.patient_id) FROM patient p JOIN person_attribute pa ON pa.person_id=p.patient_id AND pa.voided=0 JOIN person_attribute_type pat ON pat.person_attribute_type_id=pa.person_attribute_type_id WHERE p.voided=0 AND pat.name='demo_patient' AND pa.value='true' AND NOT EXISTS (SELECT 1 FROM visit v WHERE v.patient_id=p.patient_id))
  )")"
[ "$completeness" = "$TARGET|$TARGET|$TARGET|0" ] || {
  echo "Egyptian V2 completeness failed: patients|fully-named-addressed-contacted|demo-marked|without-visit=$completeness" >&2
  exit 70
}
}

check_native_journeys() {
journeys="$(mysql_query "
  SELECT CONCAT(
    (SELECT COUNT(DISTINCT r.person_b) FROM relationship r JOIN relationship_type t ON t.relationship_type_id=r.relationship AND t.a_is_to_b='Parent' AND t.b_is_to_a='Child' WHERE r.voided=0 AND r.person_b IN (SELECT p.patient_id FROM patient p JOIN person_attribute pa ON pa.person_id=p.patient_id AND pa.voided=0 JOIN person_attribute_type pat ON pat.person_attribute_type_id=pa.person_attribute_type_id WHERE p.voided=0 AND pat.name='demo_patient' AND pa.value='true')),'|',
    (SELECT COUNT(DISTINCT v.patient_id) FROM visit v JOIN visit_type vt ON vt.visit_type_id=v.visit_type_id WHERE vt.uuid='7b0f5697-27e3-40c4-8bae-f4049abfb4ed' AND v.date_stopped IS NULL AND v.patient_id IN (SELECT p.patient_id FROM patient p JOIN person_attribute pa ON pa.person_id=p.patient_id AND pa.voided=0 JOIN person_attribute_type pat ON pat.person_attribute_type_id=pa.person_attribute_type_id WHERE p.voided=0 AND pat.name='demo_patient' AND pa.value='true')),'|',
    (SELECT COUNT(DISTINCT a.patient_id) FROM bed_patient_assignment_map a WHERE a.date_stopped IS NULL AND a.patient_id IN (SELECT p.patient_id FROM patient p JOIN person_attribute pa ON pa.person_id=p.patient_id AND pa.voided=0 JOIN person_attribute_type pat ON pat.person_attribute_type_id=pa.person_attribute_type_id WHERE p.voided=0 AND pat.name='demo_patient' AND pa.value='true')),'|',
    (SELECT COUNT(DISTINCT o.patient_id) FROM orders o JOIN order_type ot ON ot.order_type_id=o.order_type_id WHERE ot.uuid='52a447d3-a64a-11e3-9aeb-50e549534c5e' AND o.voided=0 AND o.patient_id IN (SELECT p.patient_id FROM patient p JOIN person_attribute pa ON pa.person_id=p.patient_id AND pa.voided=0 JOIN person_attribute_type pat ON pat.person_attribute_type_id=pa.person_attribute_type_id WHERE p.voided=0 AND pat.name='demo_patient' AND pa.value='true'))
  )")"
IFS='|' read -r related admitted assigned ordered <<<"$journeys"
[ "$related" = 5 ] && [ "$admitted" = 6 ] && [ "$assigned" = 6 ] && [ "$ordered" -ge 2 ] || {
  echo "Native journeys failed: related|active-facility-visits|assigned-ward-beds|test-ordered-patients=$journeys" >&2
  exit 70
}
}

check_egyptian_residence() {
residence="$(mysql_query "
  SELECT CONCAT(
    (SELECT COUNT(*) FROM address_hierarchy_entry WHERE parent_id IS NULL AND name='مصر'),'|',
    (SELECT COUNT(*) FROM address_hierarchy_entry WHERE parent_id IN (SELECT address_hierarchy_entry_id FROM address_hierarchy_entry WHERE parent_id IS NULL AND name='مصر')),'|',
    (SELECT COUNT(*) FROM address_hierarchy_entry WHERE parent_id IN (SELECT g.address_hierarchy_entry_id FROM address_hierarchy_entry g WHERE g.parent_id IN (SELECT address_hierarchy_entry_id FROM address_hierarchy_entry WHERE parent_id IS NULL AND name='مصر'))),'|',
    (SELECT COUNT(*) FROM address_hierarchy_entry WHERE parent_id IS NULL AND name='Cambodia')
  )")"
[ "$residence" = '1|27|365|0' ] || {
  echo "Native Egyptian residence hierarchy failed: Egypt|governorates|districts|Cambodia=$residence" >&2
  exit 70
}
}

check_imaging_state() {
ward_login_locations="$(mysql_query "
  SELECT COUNT(DISTINCT location.location_id)
  FROM location
  JOIN location_tag_map map ON map.location_id=location.location_id
  JOIN location_tag tag ON tag.location_tag_id=map.location_tag_id
  WHERE location.uuid IN (
    'bb3fb87e-9059-4f92-b8cd-f0ddb33c5cac',
    'b962c31a-a961-480f-a476-ceff228fa17d',
    '5e6433f6-f75e-41cc-96a7-70f5e431c46b',
    '2edb38e5-0572-48bc-a9d8-8dfc9a8447cc',
    'ff91c17c-9371-4019-ba77-0e1f7c1f956d',
    '6ac0b415-8241-41e3-9c1e-bbd82f053174'
  ) AND location.retired=0 AND tag.name='Login Location' AND tag.retired=0")"
[ "$ward_login_locations" = 6 ] || {
  echo "Mapped ward login-location readback failed: expected=6 actual=$ward_login_locations" >&2
  exit 70
}

ward_transfer_locations="$(mysql_query "
  SELECT COUNT(DISTINCT location.location_id)
  FROM location
  JOIN location_tag_map map ON map.location_id=location.location_id
  JOIN location_tag tag ON tag.location_tag_id=map.location_tag_id
  WHERE location.uuid IN (
    'bb3fb87e-9059-4f92-b8cd-f0ddb33c5cac',
    'b962c31a-a961-480f-a476-ceff228fa17d',
    '5e6433f6-f75e-41cc-96a7-70f5e431c46b',
    '2edb38e5-0572-48bc-a9d8-8dfc9a8447cc',
    'ff91c17c-9371-4019-ba77-0e1f7c1f956d',
    '6ac0b415-8241-41e3-9c1e-bbd82f053174'
  ) AND location.retired=0 AND tag.name='Transfer Location' AND tag.retired=0")"
[ "$ward_transfer_locations" = 6 ] || {
  echo "Mapped ward transfer-location readback failed: expected=6 actual=$ward_transfer_locations" >&2
  exit 70
}

imaging_metadata="$(mysql_query "
  SELECT CONCAT(
    (SELECT COUNT(*) FROM order_type ot
      WHERE ot.uuid='80a9242f-bf45-4f7d-9654-8b7fd7412532'
        AND ot.name='Imaging Order'
        AND ot.java_class_name='org.openmrs.module.orderexpansion.api.model.ProcedureOrder'
        AND ot.parent IS NULL AND ot.retired=0),'|',
    (SELECT COUNT(*) FROM order_type_class_map map
      JOIN order_type ot ON ot.order_type_id=map.order_type_id
      JOIN concept_class cc ON cc.concept_class_id=map.concept_class_id
      WHERE ot.uuid='80a9242f-bf45-4f7d-9654-8b7fd7412532'
        AND cc.name='Radiology/Imaging Procedure'),'|',
    (SELECT COUNT(*) FROM concept c
      JOIN concept_class cc ON cc.concept_class_id=c.class_id
      WHERE c.uuid='4193bcaa-7213-4349-bd6a-e230d2625aad'
        AND cc.name='Radiology/Imaging Procedure' AND c.retired=0),'|',
    (SELECT COUNT(*) FROM concept_set cs
      JOIN concept container ON container.concept_id=cs.concept_set
      JOIN concept member ON member.concept_id=cs.concept_id
      WHERE container.uuid='32f8bd5e-f8d4-4707-805c-79face17ec5a'
        AND member.uuid='4193bcaa-7213-4349-bd6a-e230d2625aad')
  )")"
[ "$imaging_metadata" = "1|1|1|1" ] || {
  echo "Imaging metadata readback failed: order-type|class-map|x-ray|set-member=$imaging_metadata" >&2
  exit 70
}

fulfillment_metadata="$(mysql_query "
  SELECT CONCAT(
    (SELECT COUNT(*) FROM concept_attribute_type
      WHERE uuid='7c3a3235-1588-413b-90dc-ff31ea97c7c3' AND retired=0),'|',
    (SELECT COUNT(*) FROM order_attribute_type
      WHERE uuid IN (
        '9e949566-a448-40c2-a7eb-e10378abb074',
        'c8822d27-7482-49e6-8b64-a773886d08fa',
        '75734900-5d9e-4a29-90ec-b3752bc01bf5',
        '9bfe1876-5abf-4d32-9f9e-3999ec777fbc',
        '64a4a9c3-88ec-4582-80d4-56729d05e6cd'
      ) AND retired=0),'|',
    (SELECT COUNT(*) FROM liquibasechangelog
      WHERE id IN (
        'orderexpansion-20260911-fulfillment-policy-attribute',
        'orderexpansion-20260911-fulfillment-destination-attribute',
        'orderexpansion-20260911-operating-organization-attribute',
        'orderexpansion-20260911-service-location-attribute',
        'orderexpansion-20260911-billing-responsibility-attribute',
        'orderexpansion-20260911-specimen-location-attribute',
        'orderexpansion-20260911-seed-orderable-fulfillment-policy',
        'orderexpansion-20260916-seed-native-test-drug-fulfillment-policy',
        'orderexpansion-20260916-seed-o3-test-set-fulfillment-policy'
      )),'|',
    (SELECT COUNT(*) FROM concept c
      WHERE c.retired=0 AND (
        EXISTS (SELECT 1 FROM order_type_class_map map WHERE map.concept_class_id=c.class_id)
        OR EXISTS (SELECT 1 FROM concept_class cc
          WHERE cc.concept_class_id=c.class_id AND cc.name='Test' AND cc.retired=0)
        OR EXISTS (SELECT 1 FROM drug d WHERE d.concept_id=c.concept_id AND d.retired=0)
        OR EXISTS (SELECT 1 FROM concept_set membership
          JOIN concept container ON container.concept_id=membership.concept_set
          WHERE membership.concept_id=c.concept_id
            AND container.uuid='1748a953-d12e-4be1-914c-f6b096c6cdef' AND container.retired=0)
      )),'|',
    (SELECT COUNT(*) FROM concept c
      WHERE c.retired=0 AND (
        EXISTS (SELECT 1 FROM order_type_class_map map WHERE map.concept_class_id=c.class_id)
        OR EXISTS (SELECT 1 FROM concept_class cc
          WHERE cc.concept_class_id=c.class_id AND cc.name='Test' AND cc.retired=0)
        OR EXISTS (SELECT 1 FROM drug d WHERE d.concept_id=c.concept_id AND d.retired=0)
        OR EXISTS (SELECT 1 FROM concept_set membership
          JOIN concept container ON container.concept_id=membership.concept_set
          WHERE membership.concept_id=c.concept_id
            AND container.uuid='1748a953-d12e-4be1-914c-f6b096c6cdef' AND container.retired=0)
      ) AND (SELECT COUNT(*) FROM concept_attribute ca
        JOIN concept_attribute_type cat ON cat.concept_attribute_type_id=ca.attribute_type_id
        WHERE ca.concept_id=c.concept_id AND ca.voided=0
          AND cat.uuid='7c3a3235-1588-413b-90dc-ff31ea97c7c3')<>1)
  )")"
IFS='|' read -r policy_types order_attribute_types fulfillment_changesets eligible_orderables invalid_policies \
  <<<"$fulfillment_metadata"
[ "$policy_types" = 1 ] && [ "$order_attribute_types" = 5 ] &&
  [ "$fulfillment_changesets" = 9 ] && [ "$eligible_orderables" -gt 0 ] &&
  [ "$invalid_policies" = 0 ] || {
    echo "Fulfillment metadata readback failed: policy-types|order-attribute-types|changesets|eligible|invalid=$fulfillment_metadata" >&2
    exit 70
  }
echo "SERVICE_FULFILLMENT_METADATA=PASS eligible=$eligible_orderables changesets=$fulfillment_changesets"

consultation_metadata="$(mysql_query "
  SELECT CONCAT(
    (SELECT COUNT(*) FROM order_attribute_type
      WHERE uuid='5461e57d-f7cd-4b1e-b7e3-8acee1145441' AND retired=0),'|',
    (SELECT COUNT(*) FROM concept c
      JOIN concept_attribute ca ON ca.concept_id=c.concept_id AND ca.voided=0
      JOIN concept_attribute_type cat ON cat.concept_attribute_type_id=ca.attribute_type_id
      WHERE c.uuid='e96e2ce6-e326-46f2-8015-17572689c401' AND c.retired=0
        AND cat.uuid='7c3a3235-1588-413b-90dc-ff31ea97c7c3'
        AND ca.value_reference='internal'),'|',
    (SELECT COUNT(*) FROM liquibasechangelog WHERE id IN (
      'orderexpansion-20260917-consultation-context-attribute',
      'orderexpansion-20260917-consultation-fulfillment-policy'
    ))
  )")"
[ "$consultation_metadata" = "1|1|2" ] || {
  echo "Consultation ServiceRequest metadata readback failed: attribute|policy|changesets=$consultation_metadata" >&2
  exit 70
}
echo "CONSULTATION_SERVICE_REQUEST_METADATA=PASS"

# The D99 browser journey creates the request. This read-only verifier reports
# whether that exact native POST has reached retained OpenMRS state without
# turning the earlier R1-only run into an R2 gate.
imaging_order_count="$(mysql_query "
  SELECT COUNT(*) FROM orders o
    JOIN order_type ot ON ot.order_type_id=o.order_type_id
    JOIN concept c ON c.concept_id=o.concept_id
    WHERE ot.uuid='80a9242f-bf45-4f7d-9654-8b7fd7412532'
      AND c.uuid='4193bcaa-7213-4349-bd6a-e230d2625aad'")"
if [ "$imaging_order_count" -gt 0 ]; then
  echo "IMAGING_PROCEDURE_ORDER_READBACK=PASS count=$imaging_order_count"
else
  echo "IMAGING_PROCEDURE_ORDER_READBACK=NOT_OBSERVED action=run-D99-imaging-browser-journey"
fi

# Classify retained native imaging facts before any browser or EIP activity.
# Zero is a valid not-yet-performed state; ambiguous or mismatched state fails
# closed and is never repaired, selected or rewritten here.
imaging_state_rows="$(mysql_query "
  SELECT o.uuid,
    (SELECT COUNT(*) FROM obs n JOIN concept nc ON nc.concept_id=n.concept_id
      WHERE n.order_id=o.order_id AND n.voided=0
        AND nc.uuid='1392AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA'),
    (SELECT COUNT(*) FROM obs a
      WHERE a.order_id=o.order_id AND a.voided=0
        AND a.value_complex LIKE '%radiology-image.png%'),
    (SELECT COUNT(DISTINCT r.diagnostic_report_id) FROM fhir_diagnostic_report r
      WHERE r.uuid=o.uuid OR EXISTS (
        SELECT 1 FROM fhir_diagnostic_report_service_request sr
         WHERE sr.diagnostic_report_id=r.diagnostic_report_id AND sr.order_id=o.order_id)),
    (SELECT COUNT(DISTINCT p.procedure_id) FROM emrapi_procedure p
      WHERE p.voided=0 AND (p.uuid=o.uuid OR p.requested_order_id=o.order_id))
  FROM orders o
  JOIN order_type ot ON ot.order_type_id=o.order_type_id
  WHERE o.voided=0 AND o.order_action<>'DISCONTINUE'
    AND ot.uuid='80a9242f-bf45-4f7d-9654-8b7fd7412532'
  ORDER BY o.uuid")"

while IFS=$'\t' read -r order_uuid narratives attachments reports procedures; do
  [ -n "$order_uuid" ] || continue
  echo "IMAGING_RETAINED_STATE order=$order_uuid narrative=$narratives attachment=$attachments report=$reports procedure=$procedures"
  [ "$narratives" -le 1 ] && [ "$attachments" -le 1 ] && [ "$reports" -le 1 ] && [ "$procedures" -le 1 ] || {
    echo "Imaging retained state is ambiguous for order $order_uuid" >&2
    exit 70
  }

  validity="$(mysql_query "
    SELECT CONCAT(
      (SELECT COUNT(*) FROM obs n
        JOIN concept nc ON nc.concept_id=n.concept_id
        JOIN orders no ON no.order_id=n.order_id
        WHERE no.uuid='$order_uuid' AND n.voided=0 AND n.uuid=no.uuid
          AND n.person_id=no.patient_id AND n.encounter_id=no.encounter_id
          AND nc.uuid='1392AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA'
          AND UPPER(n.status) IN ('PRELIMINARY','FINAL')
          AND TRIM(COALESCE(n.value_text,''))<>''),'|',
      (SELECT COUNT(*) FROM obs a
        JOIN orders ao ON ao.order_id=a.order_id
        WHERE ao.uuid='$order_uuid' AND a.voided=0
          AND a.person_id=ao.patient_id
          AND a.value_complex LIKE '%radiology-image.png%'
          AND a.comments LIKE '%/stone-webviewer/index.html?study=%'
          AND TRIM(SUBSTRING_INDEX(a.comments,'/stone-webviewer/index.html?study=',-1))<>''),'|',
      (SELECT COUNT(DISTINCT r.diagnostic_report_id)
        FROM fhir_diagnostic_report r
        JOIN orders ro ON ro.uuid='$order_uuid'
        JOIN concept rc ON rc.concept_id=r.concept_id
        WHERE r.uuid=ro.uuid AND r.subject_id=ro.patient_id
          AND r.encounter_id=ro.encounter_id AND rc.concept_id=ro.concept_id
          AND r.voided=0 AND r.issued IS NOT NULL
          AND UPPER(r.status) IN ('PRELIMINARY','FINAL')
          AND (SELECT COUNT(*) FROM fhir_diagnostic_report_service_request sr
                WHERE sr.diagnostic_report_id=r.diagnostic_report_id
                  AND sr.order_id=ro.order_id)=1
          AND (SELECT COUNT(*) FROM fhir_diagnostic_report_performers rp
                JOIN provider pv ON pv.provider_id=rp.provider_id AND pv.retired=0
                WHERE rp.diagnostic_report_id=r.diagnostic_report_id)=1
          AND (SELECT COUNT(*) FROM fhir_diagnostic_report_results rr
                WHERE rr.diagnostic_report_id=r.diagnostic_report_id)=2
          AND (SELECT COUNT(*) FROM fhir_diagnostic_report_results rr
                JOIN obs n ON n.obs_id=rr.obs_id AND n.voided=0
                JOIN concept nc ON nc.concept_id=n.concept_id
                WHERE rr.diagnostic_report_id=r.diagnostic_report_id
                  AND n.uuid=ro.uuid AND n.order_id=ro.order_id
                  AND nc.uuid='1392AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA')=1
          AND (SELECT COUNT(*) FROM fhir_diagnostic_report_results rr
                JOIN obs a ON a.obs_id=rr.obs_id AND a.voided=0
                WHERE rr.diagnostic_report_id=r.diagnostic_report_id
                  AND a.order_id=ro.order_id
                  AND a.value_complex LIKE '%radiology-image.png%'
                  AND a.comments LIKE '%/stone-webviewer/index.html?study=%'
                  AND TRIM(SUBSTRING_INDEX(a.comments,'/stone-webviewer/index.html?study=',-1))<>'')=1),'|',
      (SELECT COUNT(DISTINCT p.procedure_id) FROM emrapi_procedure p
        JOIN orders po ON po.uuid='$order_uuid'
        JOIN emrapi_procedure_type pt ON pt.procedure_type_id=p.procedure_type_id
        JOIN concept pc ON pc.concept_id=p.procedure_coded
        JOIN concept bs ON bs.concept_id=p.body_site_coded
        JOIN concept ps ON ps.concept_id=p.status_coded
        JOIN provider pp ON pp.provider_id=p.performer_provider_id
        WHERE p.voided=0 AND p.uuid=po.uuid AND p.requested_order_id=po.order_id
          AND p.patient_id=po.patient_id AND p.encounter_id=po.encounter_id
          AND pt.uuid='b8bd2919-21c2-4f44-b5ea-8b40a124e33f'
          AND pt.retired=0 AND pc.concept_id=po.concept_id AND pc.retired=0
          AND bs.retired=0 AND pp.retired=0
          AND ps.uuid='1267AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA'
          AND p.start_date_time IS NOT NULL AND p.end_date_time IS NOT NULL
          AND p.end_date_time>=p.start_date_time
          AND NULLIF(TRIM(COALESCE(p.estimated_start_date,'')),'') IS NULL),'|',
      COALESCE((SELECT LOWER(n.status) FROM obs n JOIN orders no ON no.order_id=n.order_id
        JOIN concept nc ON nc.concept_id=n.concept_id
        WHERE no.uuid='$order_uuid' AND n.voided=0
          AND nc.uuid='1392AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA' LIMIT 1),''),'|',
      COALESCE((SELECT LOWER(r.status) FROM fhir_diagnostic_report r
        JOIN orders ro ON ro.uuid='$order_uuid'
        WHERE r.uuid=ro.uuid OR EXISTS (
          SELECT 1 FROM fhir_diagnostic_report_service_request sr
           WHERE sr.diagnostic_report_id=r.diagnostic_report_id AND sr.order_id=ro.order_id)
        LIMIT 1),'')
    )")"
  IFS='|' read -r valid_narratives valid_attachments valid_reports valid_procedures narrative_status report_status \
    <<<"$validity"
  [ "$valid_narratives" = "$narratives" ] &&
    [ "$valid_attachments" = "$attachments" ] &&
    [ "$valid_reports" = "$reports" ] &&
    [ "$valid_procedures" = "$procedures" ] || {
      echo "Imaging retained state has invalid native linkage for order $order_uuid" >&2
      exit 70
    }
  if [ "$reports" = 1 ]; then
    [ "$narratives" = 1 ] && [ "$attachments" = 1 ] || {
      echo "Imaging report lacks its exact narrative or acquired attachment for order $order_uuid" >&2
      exit 70
    }
    case "$report_status|$narrative_status" in
      preliminary\|preliminary|preliminary\|final|final\|final) ;;
      *) echo "Imaging report and narrative statuses conflict for order $order_uuid" >&2; exit 70 ;;
    esac
  elif [ "$narrative_status" = final ]; then
    echo "Final imaging narrative lacks its exact report for order $order_uuid" >&2
    exit 70
  fi
  if [ "$procedures" = 1 ] && ! { [ "$report_status" = final ] && [ "$narrative_status" = final ]; }; then
    echo "Performed imaging Procedure lacks a final report for order $order_uuid" >&2
    exit 70
  fi
done <<<"$imaging_state_rows"
}

check_odoo_projection() {
attempts=1
[ "$WAIT" = false ] || attempts=120
demo_patient_uuids="$(mysql_query "
  SELECT DISTINCT person.uuid
    FROM patient p
    JOIN person ON person.person_id=p.patient_id AND person.voided=0
    JOIN person_attribute pa ON pa.person_id=p.patient_id AND pa.voided=0
    JOIN person_attribute_type pat ON pat.person_attribute_type_id=pa.person_attribute_type_id
   WHERE p.voided=0 AND pat.name='demo_patient' AND pa.value='true'
   ORDER BY person.uuid")"
missing_odoo_demo_patients=""
for attempt in $(seq 1 "$attempts"); do
  odoo_patients="$(postgres_query odoo "SELECT count(*) FROM res_partner WHERE srx_openmrs_patient_uuid IS NOT NULL")"
  odoo_patient_uuids="$(postgres_query odoo "SELECT srx_openmrs_patient_uuid FROM res_partner WHERE srx_openmrs_patient_uuid IS NOT NULL ORDER BY srx_openmrs_patient_uuid")"
  missing_odoo_demo_patients="$(LC_ALL=C comm -23 \
    <(printf '%s\n' "$demo_patient_uuids" | sed '/^$/d' | sort -u) \
    <(printf '%s\n' "$odoo_patient_uuids" | sed '/^$/d' | sort -u))"
  [ -z "$missing_odoo_demo_patients" ] && break
  sleep 5
done
[ -z "$missing_odoo_demo_patients" ] || {
  echo "Odoo is missing $(printf '%s\n' "$missing_odoo_demo_patients" | sed '/^$/d' | wc -l) demo-patient projection(s); retained total=$odoo_patients" >&2
  exit 70
}

check_odoo_demographics() {
openmrs_demographics="$(mysql_query "
  SELECT person.uuid, TRIM(CONCAT_WS(' ', n.given_name,n.middle_name,n.family_name)), ph.value, a.address1, a.city_village
    FROM patient p JOIN person ON person.person_id=p.patient_id AND person.voided=0
    JOIN person_name n ON n.person_id=p.patient_id AND n.voided=0 AND n.preferred=1
    JOIN person_address a ON a.person_id=p.patient_id AND a.voided=0 AND a.preferred=1
    JOIN person_attribute marker ON marker.person_id=p.patient_id AND marker.voided=0 AND marker.value='true'
    JOIN person_attribute_type marker_type ON marker_type.person_attribute_type_id=marker.person_attribute_type_id AND marker_type.name='demo_patient'
    JOIN person_attribute ph ON ph.person_id=p.patient_id AND ph.voided=0
    JOIN person_attribute_type ph_type ON ph_type.person_attribute_type_id=ph.person_attribute_type_id AND ph_type.uuid='14d4f066-15f5-102d-96e4-000c29c2a5d7'
   WHERE p.voided=0 ORDER BY person.uuid")"
all_odoo_demographics="$(postgres_query odoo "
  SELECT p.srx_openmrs_patient_uuid, p.name, p.phone, p.street, p.city
    FROM res_partner p WHERE p.srx_openmrs_patient_uuid IS NOT NULL
   ORDER BY p.srx_openmrs_patient_uuid")"
odoo_demographics="$(awk -F '\t' 'NR==FNR { wanted[$1]=1; next } $1 in wanted' \
  <(printf '%s\n' "$openmrs_demographics") <(printf '%s\n' "$all_odoo_demographics"))"
[ "$openmrs_demographics" = "$odoo_demographics" ] || {
  echo "Odoo demographic projection differs from OpenMRS native registration" >&2
  diff -u <(printf '%s\n' "$openmrs_demographics") <(printf '%s\n' "$odoo_demographics") >&2 || true
  exit 70
}
egypt_state_uuids="$(postgres_query odoo "
  SELECT p.srx_openmrs_patient_uuid FROM res_partner p
    JOIN res_country c ON c.id=p.country_id AND c.code='EG'
    JOIN res_country_state s ON s.id=p.state_id AND s.country_id=c.id
   WHERE p.srx_openmrs_patient_uuid IS NOT NULL ORDER BY p.srx_openmrs_patient_uuid")"
missing_egypt_states="$(LC_ALL=C comm -23 \
  <(printf '%s\n' "$openmrs_demographics" | cut -f1 | sort -u) \
  <(printf '%s\n' "$egypt_state_uuids" | sed '/^$/d' | sort -u))"
[ -z "$missing_egypt_states" ] || {
  echo "Odoo Egypt country/governorate projection is missing demo patients" >&2
  exit 70
}
}
}

senaite_exact_demo_orders() {
"${COMPOSE[@]}" exec -T -e SRX_V2_ORDER_UUIDS="$demo_order_csv" senaite \
    bin/instance run /dev/stdin <<'PY' | tail -n1
import os
from zope.site.hooks import setSite

site = app["senaite"]
setSite(site)
expected = set(value for value in os.environ["SRX_V2_ORDER_UUIDS"].split(",") if value)
observed = set()

def walk(obj):
    for child in getattr(obj, "objectValues", lambda: [])():
        if getattr(child, "portal_type", "") == "AnalysisRequest":
            observed.add(child.getClientSampleID())
        walk(child)

walk(site["clients"])
missing = expected - observed
if missing:
    raise RuntimeError("SENAITE lacks %s exact native demo TestOrders" % len(missing))
print("SENAITE_DEMO_ORDERS=PASS count=%s" % len(expected))
PY
}

check_senaite_state() {
attempts=1
[ "$WAIT" = false ] || attempts=120
demo_order_uuids="$(mysql_query "
  SELECT o.uuid FROM orders o
    JOIN order_type ot ON ot.order_type_id=o.order_type_id AND ot.uuid='52a447d3-a64a-11e3-9aeb-50e549534c5e'
    JOIN patient p ON p.patient_id=o.patient_id AND p.voided=0
    JOIN person_attribute pa ON pa.person_id=p.patient_id AND pa.voided=0 AND pa.value='true'
    JOIN person_attribute_type pat ON pat.person_attribute_type_id=pa.person_attribute_type_id AND pat.name='demo_patient'
   WHERE o.voided=0 ORDER BY o.uuid")"
[ -n "$demo_order_uuids" ] || { echo "No native demo TestOrders reached the EIP source" >&2; exit 70; }
demo_order_csv="$(paste -sd, <<<"$demo_order_uuids")"
for attempt in $(seq 1 "$attempts"); do
  if senaite_state="$("${COMPOSE[@]}" exec -T -e SRX_V2_TARGET="$TARGET" senaite \
      bin/instance run /dev/stdin <"$ROOT/tools/verify-egypt-v2-senaite.py" 2>&1)"; then
    printf '%s\n' "$senaite_state"
    break
  fi
  [ "$attempt" -lt "$attempts" ] || { printf '%s\n' "$senaite_state" >&2; exit 70; }
  sleep 5
done
for attempt in $(seq 1 "$attempts"); do
  if exact_orders="$(senaite_exact_demo_orders 2>&1)"; then
    printf '%s\n' "$exact_orders"
    return
  fi
  [ "$attempt" -lt "$attempts" ] || { printf '%s\n' "$exact_orders" >&2; exit 70; }
  sleep 5
done
}

check_analytics_control() {
attempts=1
[ "$WAIT" = false ] || attempts=120
jobs=""
connector_summary=""
connectors_ready=false
for attempt in $(seq 1 "$attempts"); do
  jobs="$("${COMPOSE[@]}" exec -T analytics sh -c \
    "curl -fsS http://127.0.0.1:8081/jobs/overview | grep -o '\"state\":\"RUNNING\"' | wc -l" 2>/dev/null || true)"
  connectors_ready=true
  connector_summary=""
  for connector in openmrs-connector odoo-connector; do
    connector_state="$("${COMPOSE[@]}" exec -T analytics-connect \
      curl -fsS --max-time 15 \
      "http://127.0.0.1:8083/connectors/$connector/status" 2>/dev/null || true)"
    connector_view="$(jq -c \
      '{connector: .connector.state, tasks: [.tasks[]? | {id, state}]}' \
      <<<"${connector_state:-{}}" 2>/dev/null || printf unavailable)"
    connector_summary="${connector_summary}${connector_summary:+ }$connector=$connector_view"
    jq -e '
      .connector.state == "RUNNING"
      and (.tasks | length) > 0
      and all(.tasks[]; .state == "RUNNING")
    ' <<<"$connector_state" >/dev/null 2>&1 || connectors_ready=false
  done
  [ "$jobs" = "$EXPECTED_JOBS" ] && [ "$connectors_ready" = true ] && break
  sleep 5
done
[ "$jobs" = "$EXPECTED_JOBS" ] && [ "$connectors_ready" = true ] || {
  echo "Analytics control plane is incomplete: jobs=$jobs expected=$EXPECTED_JOBS connectors=$connector_summary" >&2
  exit 70
}
}

check_openmrs_analytics_parity() {
attempts=1
[ "$WAIT" = false ] || attempts=120
source_counts="$(mysql_query "
  SELECT 'appointments',COUNT(*) FROM patient_appointment UNION ALL
  SELECT 'conditions',COUNT(*) FROM conditions UNION ALL
  SELECT 'encounter_diagnoses',COUNT(*) FROM encounter_diagnosis UNION ALL
  SELECT 'encounters',COUNT(*) FROM encounter UNION ALL
  SELECT 'observations',COUNT(*) FROM obs UNION ALL
  SELECT 'orders',COUNT(*) FROM orders UNION ALL
  SELECT 'diagnostic_report_results',COUNT(*)
    FROM fhir_diagnostic_report_results rr
    JOIN fhir_diagnostic_report r ON r.diagnostic_report_id=rr.diagnostic_report_id
    JOIN fhir_diagnostic_report_service_request sr ON sr.diagnostic_report_id=r.diagnostic_report_id
    JOIN orders o ON o.order_id=sr.order_id
    JOIN order_type ot ON ot.order_type_id=o.order_type_id
    JOIN fhir_diagnostic_report_performers rp ON rp.diagnostic_report_id=r.diagnostic_report_id
    WHERE ot.uuid='80a9242f-bf45-4f7d-9654-8b7fd7412532' UNION ALL
  SELECT 'procedures',COUNT(*) FROM emrapi_procedure UNION ALL
  SELECT 'patient_programs',COUNT(*) FROM patient_program UNION ALL
  SELECT 'patients',COUNT(*) FROM patient UNION ALL
  SELECT 'visits',COUNT(*) FROM visit")"
for attempt in $(seq 1 "$attempts"); do
  analytics_counts="$(postgres_query "$ANALYTICS_DB" "
    SELECT 'appointments',COUNT(*) FROM appointments UNION ALL
    SELECT 'conditions',COUNT(*) FROM conditions UNION ALL
    SELECT 'encounter_diagnoses',COUNT(*) FROM encounter_diagnoses UNION ALL
    SELECT 'encounters',COUNT(*) FROM encounters UNION ALL
    SELECT 'observations',COUNT(*) FROM observations UNION ALL
    SELECT 'orders',COUNT(*) FROM orders UNION ALL
    SELECT 'diagnostic_report_results',COUNT(*) FROM diagnostic_report_results UNION ALL
    SELECT 'procedures',COUNT(*) FROM procedures UNION ALL
    SELECT 'patient_programs',COUNT(*) FROM patient_programs UNION ALL
    SELECT 'patients',COUNT(*) FROM patients UNION ALL
    SELECT 'visits',COUNT(*) FROM visits ORDER BY 1")"
  [ "$(sort <<<"$source_counts")" = "$analytics_counts" ] && break
  sleep 5
done
[ "$(sort <<<"$source_counts")" = "$analytics_counts" ] || {
  echo "Analytics counts differ from OpenMRS" >&2
  diff -u <(sort <<<"$source_counts") <(printf '%s\n' "$analytics_counts") >&2 || true
  exit 70
}
}

check_odoo_analytics_parity() {
attempts=1
[ "$WAIT" = false ] || attempts=120
odoo_lines="$(postgres_query odoo "SELECT count(*) FROM sale_order_line l JOIN sale_order s ON s.id=l.order_id JOIN res_partner p ON p.id=s.partner_id WHERE p.srx_openmrs_patient_uuid IS NOT NULL")"
for attempt in $(seq 1 "$attempts"); do
  analytics_lines="$(postgres_query "$ANALYTICS_DB" 'SELECT count(*) FROM sale_order_lines')"
  [ "$odoo_lines" = "$analytics_lines" ] && break
  sleep 5
done
[ "$odoo_lines" = "$analytics_lines" ] || {
  echo "Analytics sale lines differ from Odoo: $analytics_lines != $odoo_lines" >&2
  exit 70
}
}

check_eip_queues() {
queue_rows="$("${COMPOSE[@]}" exec -T -e SRX_ORTHANC_ENABLED="$ORTHANC_ENABLED" mysql sh -eu -c '
  set -- "$EIP_DB_NAME_ODOO" "$EIP_DB_NAME_SENAITE"
  [ "$SRX_ORTHANC_ENABLED" != true ] || set -- "$@" "$EIP_DB_NAME_ORTHANC"
  for db in "$@"; do
    queued="$(mariadb -N -B -uroot -p"$MYSQL_ROOT_PASSWORD" -e "SELECT COUNT(*) FROM \`$db\`.debezium_event_queue")"
    retries="$(mariadb -N -B -uroot -p"$MYSQL_ROOT_PASSWORD" -e "SELECT COUNT(*) FROM \`$db\`.sender_retry_queue")"
    printf "%s %s %s\n" "$db" "$queued" "$retries"
  done
')"
queue_state=empty
while read -r database queued retries; do
  if [ "$queued" = 0 ] && [ "$retries" = 0 ]; then
    echo "EIP_QUEUE_OBSERVATION=EMPTY database=$database"
  else
    queue_state=nonempty
    echo "EIP_QUEUE_OBSERVATION=NONEMPTY database=$database queued=$queued retries=$retries action=diagnose-before-acceptance" >&2
  fi
done <<<"$queue_rows"
[ "$queue_state" = empty ] || {
  echo "EIP_QUEUE_ACCEPTANCE=FAIL reason=unexplained-backlog" >&2
  exit 70
}
}

check_eip_persistence() {
services=(eip-odoo-openmrs eip-openmrs-senaite)
[ "$ORTHANC_ENABLED" != true ] || services+=(eip-openmrs-orthanc)
for service in "${services[@]}"; do
  required='test -s /eip-home/.offsets.txt && test -s /eip-home/.history.txt'
  [ "$service" != eip-openmrs-senaite ] || required+=' && test -s /eip-home/.senaite-analysis-request.cursor'
  [ "$service" != eip-openmrs-orthanc ] || required+=' && test -s /eip-home/.orthanc-changes-cursor'
  "${COMPOSE[@]}" exec -T "$service" sh -eu -c "$required" || {
    echo "EIP_PERSISTENCE=FAIL service=$service" >&2
    exit 70
  }
done
}

run_check seed check_seed
run_check hospital-timezone check_hospital_timezone
run_check completeness check_completeness seed
run_check native-journeys check_native_journeys seed
run_check egyptian-residence check_egyptian_residence
run_check imaging-state check_imaging_state
run_check odoo-projection check_odoo_projection seed
run_check odoo-demographics check_odoo_demographics odoo-projection
run_check senaite-state check_senaite_state seed
run_check analytics-control check_analytics_control
run_check openmrs-analytics-parity check_openmrs_analytics_parity
run_check odoo-analytics-parity check_odoo_analytics_parity
run_check eip-queues check_eip_queues
run_check eip-persistence check_eip_persistence

if [ "${#failures[@]}" -gt 0 ] || [ "${#blocked[@]}" -gt 0 ]; then
  printf 'EGYPT_V2_RUNTIME=FAIL failures=%s blocked=%s services_unchanged=true\n' \
    "${failures[*]:-none}" "${blocked[*]:-none}" >&2
  exit 70
fi

printf 'EGYPT_V2_RUNTIME=PASS checks=%s orthanc_enabled=%s eip_queues=empty services_unchanged=true\n' \
  "${#CHECK_STATUS[@]}" "$ORTHANC_ENABLED"
