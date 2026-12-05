#!/usr/bin/env bash
# Read-only native projection verification for the two managed SEKMET profiles.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/tools/sekmet-access-profiles.sh"
COMPOSE=(bash "$ROOT/deploy/srx-compose.sh")

case "${1:-}" in
  --scope) scope="${2:-}" ;;
  *) echo "usage: $0 --scope live" >&2; exit 2 ;;
esac
[ "$#" -eq 2 ] || { echo "usage: $0 --scope live" >&2; exit 2; }
case "$scope" in
  live)
    [ "${SRX_DEPLOYMENT_SCOPE:-live}" = live ] || { echo "scope argument conflicts with SRX_DEPLOYMENT_SCOPE" >&2; exit 2; }
    export SRX_DEPLOYMENT_SCOPE=live
    state_root="${SRX_STATE_ROOT:-/opt/srx-his-state}"
    ;;
  *) echo "usage: $0 --scope live" >&2; exit 2 ;;
esac
[ -f "${SRX_PRIMARY_ROOT:-$ROOT}/deploy/srx-compose.sh" ] || {
  echo "SEKMET access runtime verification requires a valid repository checkout" >&2
  exit 78
}

timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
evidence_dir="$state_root/access-evidence"
mkdir -p "$evidence_dir"
receipt="$evidence_dir/sekmet-access-$timestamp.txt"
task_tmp="$(mktemp -d /tmp/srx-sekmet-access.XXXXXX)"
cleanup() { find "$task_tmp" -xdev -depth -delete; }
trap cleanup EXIT

# Every probe here is read-only, so one drift never invalidates another
# system's evidence. Collect the complete result set, write the receipt
# whatever the outcome, and fail once at the end.
failures=()
record_failure() {
  failures+=("$1")
  echo "$1" >&2
}
section_marker() {
  local marker="$1" before="$2" suffix="$3"
  if [ "${#failures[@]}" -eq "$before" ]; then
    printf '%s=PASS %s\n' "$marker" "$suffix"
  else
    printf '%s=FAIL %s\n' "$marker" "$suffix"
  fi
}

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

env_value() { sed -n "s/^$1=//p" "$ROOT/deploy/golden.env" | tail -n1; }
superset_db="$(env_value SUPERSET_DB)"
[ -n "$superset_db" ] || { echo "SUPERSET_DB is absent" >&2; exit 65; }
orthanc_enabled="${ENABLE_ORTHANC:-true}"
case "$orthanc_enabled" in
  true|false) ;;
  *) echo "ENABLE_ORTHANC must be true or false" >&2; exit 64 ;;
esac

expected_lines=
for profile in golden-test hospital-admin; do
  username="$(sekmet_profile_username "$profile")"
  while IFS='|' read -r client role; do
    expected_lines+="$profile|$username|$client|$role"$'\n'
  done < <(sekmet_profile_roles "$profile" "$orthanc_enabled")
done

keycloak_output="$(SEKMET_ACCESS_EXPECTATIONS="$expected_lines" \
  "${COMPOSE[@]}" exec -T -e SEKMET_ACCESS_EXPECTATIONS \
    -e SEKMET_ORTHANC_ENABLED="$orthanc_enabled" keycloak bash -s <<'KEYCLOAK'
set -euo pipefail
expectations="${SEKMET_ACCESS_EXPECTATIONS:-}"
orthanc_enabled="${SEKMET_ORTHANC_ENABLED:-true}"
unset SEKMET_ACCESS_EXPECTATIONS
unset SEKMET_ORTHANC_ENABLED
[ -n "$expectations" ] || exit 2
task_tmp="$(mktemp -d /tmp/srx-keycloak-access.XXXXXX)"
cleanup() { find "$task_tmp" -xdev -depth -delete; }
trap cleanup EXIT
export HOME="$task_tmp"
kcadm=/opt/keycloak/bin/kcadm.sh
"$kcadm" config credentials --server http://localhost:8080 --realm master \
  --user "$KC_BOOTSTRAP_ADMIN_USERNAME" --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null
names() {
  { grep -o '"name"[[:space:]]*:[[:space:]]*"[^"]*"' || true; } \
    | sed 's/^.*"name"[[:space:]]*:[[:space:]]*"//; s/"$//' | sort
}
printf '%s' "$expectations" | cut -d'|' -f1-3 | sort -u | while IFS='|' read -r profile username client; do
  expected="$(printf '%s' "$expectations" | sed -n "s/^$profile|$username|$client|//p" | sort)"
  actual="$("$kcadm" get-roles -r sekmet --uusername "$username" --cclientid "$client" | names)"
  [ "$actual" = "$expected" ] || {
    echo "KEYCLOAK_ACCESS=FAIL profile=$profile client=$client expected=$(tr '\n' ',' <<<"$expected") actual=$(tr '\n' ',' <<<"$actual")" >&2
    exit 70
  }
  realm_roles="$("$kcadm" get-roles -r sekmet --uusername "$username" | names)"
  [ "$realm_roles" = default-roles-sekmet ] || {
    echo "KEYCLOAK_ACCESS=FAIL profile=$profile realm_roles=$(tr '\n' ',' <<<"$realm_roles")" >&2
    exit 70
  }
  echo "KEYCLOAK_ACCESS profile=$profile user=$username client=$client roles=$(tr '\n' ',' <<<"$actual" | sed 's/,$//')"
done
if [ "$orthanc_enabled" = false ]; then
  for username in sekmettest sekmet-50; do
    pacs_json="$("$kcadm" get clients -r sekmet -q clientId=sekmet-pacs --fields id 2>/dev/null || true)"
    if grep -q '"id"' <<<"$pacs_json"; then
      # A retained, disabled client can legitimately have no roles to return.
      # kcadm exits non-zero for that empty native state, so normalize only that
      # read to empty and let the explicit assertion below reject actual drift.
      pacs_roles="$("$kcadm" get-roles -r sekmet --uusername "$username" --cclientid sekmet-pacs 2>/dev/null | names || true)"
      [ -z "$pacs_roles" ] || { echo "KEYCLOAK_ACCESS=FAIL user=$username stale_pacs_roles=true" >&2; exit 70; }
    fi
  done
fi
echo "KEYCLOAK_ACCESS=PASS profiles=golden-test,hospital-admin pacs_enabled=$orthanc_enabled"
KEYCLOAK
)" || true
if ! grep -q '^KEYCLOAK_ACCESS=PASS' <<<"$keycloak_output"; then
  record_failure "KEYCLOAK_ACCESS=FAIL profiles=golden-test,hospital-admin"
  keycloak_output+=$'\n'"KEYCLOAK_ACCESS=FAIL profiles=golden-test,hospital-admin"
fi

openmrs_output=
openmrs_before="${#failures[@]}"
# A native superuser role holds every privilege through OpenMRS code and
# legitimately owns no role_privilege row, so its locked effective closure
# can never appear in the SQL closure below. Its claim is asserted directly
# instead: the live privilege catalogue must equal the locked one that claim
# is written against.
locked_privileges="$(python3 - "$ROOT" <<'PY' | LC_ALL=C sort -u
import json
import sys
from pathlib import Path

catalogue = json.loads(
    (Path(sys.argv[1]) / "contracts/sekmet-iam/inventory/openmrs-native.lock.json").read_text()
)
print("\n".join(item["nativeId"] for item in catalogue["primitives"]))
PY
)"
live_privileges="$(mysql_query "SELECT privilege FROM privilege" | LC_ALL=C sort -u)"
if [ "$live_privileges" != "$locked_privileges" ]; then
  diff -u <(printf '%s\n' "$locked_privileges") <(printf '%s\n' "$live_privileges") >&2 || true
  record_failure "OPENMRS_ACCESS=FAIL privilege-catalogue-drift"
else
  openmrs_output+="OPENMRS_PRIVILEGE_CATALOGUE count=$(wc -l <<<"$live_privileges") source=contracts/sekmet-iam/inventory/openmrs-native.lock.json"$'\n'
fi
for profile in golden-test hospital-admin; do
  username="$(sekmet_profile_username "$profile")"
  expected_roles="$(sekmet_profile_roles "$profile" false | sed -n 's/^sekmet-clinical|//p' | sort)"
  actual_roles="$(mysql_query "SELECT ur.role FROM users u JOIN user_role ur ON ur.user_id=u.user_id WHERE u.username='${username}' ORDER BY ur.role")"
  if [ "$actual_roles" != "$expected_roles" ]; then
    diff -u <(printf '%s\n' "$expected_roles") <(printf '%s\n' "$actual_roles") >&2 || true
    record_failure "OPENMRS_ACCESS=FAIL profile=$profile direct-role-drift"
    continue
  fi
  openmrs_output+="OPENMRS_ACCESS profile=$profile user=$username direct_roles=$(tr '\n' ',' <<<"$actual_roles" | sed 's/,$//')"$'\n'
  role_model="$(SEKMET_EXPECTED_OPENMRS_ROLES="$expected_roles" python3 - "$ROOT" <<'PY'
import csv
import json
import os
import sys
from pathlib import Path

root = Path(sys.argv[1])
roles = os.environ["SEKMET_EXPECTED_OPENMRS_ROLES"].splitlines()
catalogue = json.loads((root / "contracts/sekmet-iam/inventory/openmrs-native.lock.json").read_text())
containers = {item["nativeId"]: item for item in catalogue["containers"]}
with (root / "ozone/ozone/distro/configs/openmrs/initializer_config/roles/roles.csv").open(
    newline="", encoding="utf-8"
) as handle:
    source_roles = {row["Role name"]: row for row in csv.DictReader(handle)}
missing = sorted(set(roles) - set(containers))
if missing:
    raise SystemExit("candidate OpenMRS catalogue omits expected roles: %s" % ",".join(missing))
catalogued = {item["nativeId"] for item in catalogue["primitives"]}
values = set()
for role in roles:
    container = containers[role]
    if container.get("nativeSuperuser"):
        # Checked against the live privilege catalogue, not the SQL closure.
        if set(container["effectivePrimitives"]) != catalogued:
            raise SystemExit(
                "superuser role %s does not claim the complete locked privilege catalogue" % role
            )
        print("SUPERUSER\t%s" % role)
        continue
    values.update(container["effectivePrimitives"])
    source_role = source_roles.get(role)
    if source_role:
        values.update(
            item.strip()
            for item in source_role["Privileges"].split(";")
            if item.strip()
        )
for value in sorted(values):
    print("PRIVILEGE\t%s" % value)
PY
)" || {
    record_failure "OPENMRS_ACCESS=FAIL profile=$profile expectation-unresolvable"
    continue
  }
  expected_privileges="$(printf '%s\n' "$role_model" | sed -n $'s/^PRIVILEGE\t//p' | LC_ALL=C sort -u)"
  superuser_roles="$(printf '%s\n' "$role_model" | sed -n $'s/^SUPERUSER\t//p' | LC_ALL=C sort -u)"
  [ -z "$superuser_roles" ] || openmrs_output+="OPENMRS_SUPERUSER profile=$profile roles=$(tr '\n' ',' <<<"$superuser_roles" | sed 's/,$//') catalogue_privileges=$(wc -l <<<"$live_privileges")"$'\n'
  actual_privileges="$(mysql_query "
    WITH RECURSIVE effective_roles(role) AS (
      SELECT ur.role FROM users u JOIN user_role ur ON ur.user_id=u.user_id WHERE u.username='${username}'
      UNION
      SELECT rr.parent_role FROM role_role rr JOIN effective_roles er ON er.role=rr.child_role
    )
    SELECT DISTINCT rp.privilege FROM effective_roles er JOIN role_privilege rp ON rp.role=er.role" | LC_ALL=C sort -u)"
  if [ "$actual_privileges" != "$expected_privileges" ]; then
    diff -u <(printf '%s\n' "$expected_privileges") <(printf '%s\n' "$actual_privileges") >&2 || true
    record_failure "OPENMRS_ACCESS=FAIL profile=$profile effective-privilege-drift"
  fi
  openmrs_output+="OPENMRS_PRIVILEGES profile=$profile count=$(wc -l <<<"$actual_privileges") names=$(tr '\n' ',' <<<"$actual_privileges" | sed 's/,$//')"$'\n'
done
openmrs_output+="$(section_marker OPENMRS_ACCESS "$openmrs_before" profiles=golden-test,hospital-admin)"$'\n'

odoo_output=
odoo_before="${#failures[@]}"
for profile in golden-test hospital-admin; do
  username="$(sekmet_profile_username "$profile")"
  odoo_login="$(sekmet_profile_email "$profile")"
  expected_groups="$(sekmet_profile_roles "$profile" false | sed -n 's/^sekmet-erp|//p' | sort)"
  actual_groups="$(postgres_query odoo "
    SELECT CASE WHEN c.id IS NULL THEN g.name->>'en_US' ELSE (c.name->>'en_US') || ' / ' || (g.name->>'en_US') END
    FROM res_groups_users_rel rel
    JOIN res_users u ON u.id=rel.uid
    JOIN res_groups g ON g.id=rel.gid
    LEFT JOIN ir_module_category c ON c.id=g.category_id
    WHERE u.login='${odoo_login}' ORDER BY 1")"
  [ -n "$actual_groups" ] || { record_failure "ODOO_ACCESS=FAIL profile=$profile native-user-or-groups-absent"; continue; }
  missing="$(comm -23 <(printf '%s\n' "$expected_groups") <(printf '%s\n' "$actual_groups" | sort))"
  [ -z "$missing" ] || { record_failure "ODOO_ACCESS=FAIL profile=$profile missing_groups=$(tr '\n' ',' <<<"$missing")"; continue; }
  expected_group_sql="$(printf '%s\n' "$expected_groups" | sed "s/'/''/g; s/^/'/; s/$/'/" | paste -sd, -)"
  expected_effective_groups="$(postgres_query odoo "
    WITH RECURSIVE group_names AS (
      SELECT g.id, CASE WHEN c.id IS NULL THEN g.name->>'en_US' ELSE (c.name->>'en_US') || ' / ' || (g.name->>'en_US') END AS full_name
      FROM res_groups g LEFT JOIN ir_module_category c ON c.id=g.category_id
    ), effective_groups(id) AS (
      SELECT id FROM group_names WHERE full_name IN (${expected_group_sql})
      UNION
      SELECT rel.hid FROM res_groups_implied_rel rel JOIN effective_groups eg ON rel.gid=eg.id
    )
    SELECT gn.full_name FROM effective_groups eg JOIN group_names gn ON gn.id=eg.id ORDER BY 1")"
  if [ "$actual_groups" != "$expected_effective_groups" ]; then
    diff -u <(printf '%s\n' "$expected_effective_groups") <(printf '%s\n' "$actual_groups") >&2 || true
    record_failure "ODOO_ACCESS=FAIL profile=$profile effective-group-drift"
    continue
  fi
  acl="$(postgres_query odoo "
    SELECT m.model || '|' || bool_or(a.perm_read)::int || bool_or(a.perm_write)::int || bool_or(a.perm_create)::int || bool_or(a.perm_unlink)::int
    FROM res_users u
    JOIN res_groups_users_rel rel ON rel.uid=u.id
    JOIN ir_model_access a ON a.group_id=rel.gid AND a.active
    JOIN ir_model m ON m.id=a.model_id
    WHERE u.login='${odoo_login}' GROUP BY m.model ORDER BY m.model")"
  rules="$(postgres_query odoo "
    SELECT DISTINCT r.name
    FROM res_users u
    JOIN res_groups_users_rel rel ON rel.uid=u.id
    JOIN rule_group_rel x ON x.group_id=rel.gid
    JOIN ir_rule r ON r.id=x.rule_group_id AND r.active
    WHERE u.login='${odoo_login}' ORDER BY 1")"
  odoo_output+="ODOO_ACCESS profile=$profile user=$username native_login=$odoo_login groups=$(tr '\n' ',' <<<"$actual_groups" | sed 's/,$//')"$'\n'
  odoo_output+="ODOO_ACL profile=$profile entries=$(wc -l <<<"$acl") values=$(tr '\n' ',' <<<"$acl" | sed 's/,$//')"$'\n'
  odoo_output+="ODOO_RULES profile=$profile entries=$(wc -l <<<"$rules") names=$(tr '\n' ',' <<<"$rules" | sed 's/,$//')"$'\n'
done
odoo_output+="$(section_marker ODOO_ACCESS "$odoo_before" profiles=golden-test,hospital-admin)"$'\n'

senaite_before="${#failures[@]}"
senaite_expected_roles="$(printf '%s' "$expected_lines" \
  | awk -F'|' '$3 == "sekmet-laboratory" { print $2 "\t" $4 }' | LC_ALL=C sort -u)"
senaite_output="$(SEKMET_SENAITE_EXPECTED_ROLES="$senaite_expected_roles" \
  "${COMPOSE[@]}" exec -T -e SEKMET_SENAITE_EXPECTED_ROLES senaite \
    bin/instance run /dev/stdin <"$ROOT/tools/verify-sekmet-access-senaite.py" 2>&1)" \
  || record_failure "SENAITE_ACCESS=FAIL native-probe-unavailable"
senaite_expected="$(python3 - "$ROOT" <<'PY' | LC_ALL=C sort -u
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
catalogue = json.loads((root / "contracts/sekmet-iam/inventory/senaite-native.lock.json").read_text())
for container in catalogue["containers"]:
    if container["nativeId"] in {"Manager", "LabManager", "Analyst", "LabClerk"}:
        for permission in container["directPrimitives"]:
            print("%s\t%s" % (container["nativeId"], permission))
PY
)"
senaite_actual="$(printf '%s\n' "$senaite_output" | sed -n $'s/^SENAITE_PERMISSION_MAP\t//p' | LC_ALL=C sort -u)"
[ "$senaite_actual" = "$senaite_expected" ] || {
  diff -u <(printf '%s\n' "$senaite_expected") <(printf '%s\n' "$senaite_actual") >&2 || true
  record_failure "SENAITE_ACCESS=FAIL native-permission-map-drift"
}
if [ "${#failures[@]}" -ne "$senaite_before" ]; then
  senaite_output+=$'\n'"SENAITE_ACCESS=FAIL profiles=golden-test,hospital-admin"
fi

expected_superset="$(python3 - "$ROOT" <<'PY'
import json
import sys
from pathlib import Path
catalogue = json.loads((Path(sys.argv[1]) / "contracts/sekmet-iam/inventory/superset-native.lock.json").read_text())
role = next(item for item in catalogue["containers"] if item["nativeId"] == "Gamma")
print("\n".join(role["effectivePrimitives"]))
PY
)"
superset_output=
superset_before="${#failures[@]}"
for profile in golden-test hospital-admin; do
  username="$(sekmet_profile_username "$profile")"
  expected_role="$(sekmet_profile_roles "$profile" false | sed -n 's/^sekmet-analytics|//p')"
  actual_role="$(postgres_query "$superset_db" "
    SELECT r.name FROM ab_user u JOIN ab_user_role ur ON ur.user_id=u.id JOIN ab_role r ON r.id=ur.role_id
    WHERE u.username='${username}' ORDER BY r.name")"
  [ "$actual_role" = "$expected_role" ] || { record_failure "SUPERSET_ACCESS=FAIL profile=$profile role=${actual_role:-absent}"; continue; }
  superset_output+="SUPERSET_ACCESS profile=$profile user=$username role=$actual_role"$'\n'
done
actual_superset="$(postgres_query "$superset_db" "
  SELECT p.name || '|' || v.name
  FROM ab_role r
  JOIN ab_permission_view_role pvr ON pvr.role_id=r.id
  JOIN ab_permission_view pv ON pv.id=pvr.permission_view_id
  JOIN ab_permission p ON p.id=pv.permission_id
  JOIN ab_view_menu v ON v.id=pv.view_menu_id
  WHERE r.name='Gamma' ORDER BY 1")"
missing_superset="$(comm -23 <(printf '%s\n' "$expected_superset" | sort) <(printf '%s\n' "$actual_superset" | sort))"
[ -z "$missing_superset" ] || record_failure "SUPERSET_ACCESS=FAIL missing_permission_views=$(tr '\n' ',' <<<"$missing_superset")"
extra_superset="$(comm -13 <(printf '%s\n' "$expected_superset" | sort) <(printf '%s\n' "$actual_superset" | sort))"
[ -z "$extra_superset" ] || record_failure "SUPERSET_ACCESS=FAIL unexpected_permission_views=$(tr '\n' ',' <<<"$extra_superset")"
superset_output+="SUPERSET_PERMISSIONS profile=hospital-admin role=Gamma count=$(wc -l <<<"$actual_superset") values=$(tr '\n' ',' <<<"$actual_superset" | sed 's/,$//')"$'\n'
superset_output+="$(section_marker SUPERSET_ACCESS "$superset_before" profiles=golden-test,hospital-admin)"$'\n'

orthanc_output="ORTHANC_ACCESS enabled=false source=deploy/config/orthanc/permissions.json"
if [ "$orthanc_enabled" = true ]; then
  expected_orthanc="$(python3 - "$ROOT/deploy/config/orthanc/permissions.json" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    print(json.dumps(json.load(handle), ensure_ascii=False, sort_keys=True, separators=(",", ":")))
PY
)"
  actual_orthanc="$("${COMPOSE[@]}" exec -T orthanc-auth-service \
    /opt/orthanc-auth-service/bin/python -c \
    'import json; print(json.dumps(json.load(open("/orthanc_auth_service/permissions.json", encoding="utf-8")), ensure_ascii=False, sort_keys=True, separators=(",", ":")))')"
  orthanc_before="${#failures[@]}"
  [ "$actual_orthanc" = "$expected_orthanc" ] || {
    diff -u <(printf '%s\n' "$expected_orthanc") <(printf '%s\n' "$actual_orthanc") >&2 || true
    record_failure "ORTHANC_ACCESS=FAIL native-permission-policy-drift"
  }
  orthanc_roles="$(python3 - "$ROOT/deploy/config/orthanc/permissions.json" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    print(",".join(sorted(json.load(handle)["roles"])))
PY
)"
  orthanc_output="$(section_marker ORTHANC_ACCESS "$orthanc_before" "enabled=true roles=$orthanc_roles source=deploy/config/orthanc/permissions.json")"
fi

{
  echo "SEKMET_ACCESS_RECEIPT scope=$scope timestamp=$timestamp source=$(git -C "$ROOT" rev-parse HEAD)"
  printf '%s\n' "$keycloak_output"
  printf '%s' "$openmrs_output"
  printf '%s' "$odoo_output"
  printf '%s\n' "$senaite_output"
  printf '%s' "$superset_output"
  echo "$orthanc_output"
  if [ "${#failures[@]}" -eq 0 ]; then
    echo "SEKMET_ACCESS_RUNTIME=PASS scope=$scope receipt=$receipt"
  else
    printf '%s\n' "${failures[@]}"
    echo "SEKMET_ACCESS_RUNTIME=FAIL scope=$scope failures=${#failures[@]} receipt=$receipt"
  fi
} | tee "$receipt"
[ "${#failures[@]}" -eq 0 ] || exit 70
