#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export SRX_TEST_ROOT="$ROOT"
task_tmp="$(mktemp -d /tmp/srx-test-sekmet-user.XXXXXX)"
cleanup() { find "$task_tmp" -xdev -depth -delete; }
trap cleanup EXIT

cat >"$task_tmp/kcadm" <<'MOCK_KCADM'
#!/usr/bin/env bash
set -euo pipefail
command="${1:-}"
shift || true
username=
client=
for ((i=1; i<=$#; i++)); do
  [ "${!i}" = --uusername ] && { j=$((i + 1)); username="${!j}"; }
  [ "${!i}" = --cclientid ] && { j=$((i + 1)); client="${!j}"; }
done
roles_for_erp_profile() {
  local profile="$1"
  # The mock follows the one protected-profile declaration instead of keeping
  # a second list of every Odoo role as collections change.
  source "$SRX_TEST_ROOT/tools/sekmet-access-profiles.sh"
  sekmet_profile_roles "$profile" true \
    | sed -n 's/^sekmet-erp|//p' \
    | python3 -c 'import json, sys; print(json.dumps([{"name": role.strip()} for role in sys.stdin if role.strip()]))'
}
roles_for() {
  if [ -z "$client" ]; then
    printf '[ { "name": "default-roles-sekmet" } ]\n'
  elif [ "$username" = sekmettest ]; then
    case "$client" in
      sekmet-clinical) printf '[ { "name": "Hospital Administrator" }, { "name": "Organizational: Billing Cashier" }, { "name": "Organizational: Doctor" }, { "name": "Organizational: Nurse" }, { "name": "Organizational: Radiologist" }, { "name": "Organizational: Radiology Scheduler" }, { "name": "Organizational: Registration Clerk" }, { "name": "Organizational: Ward Admitting Clerk" }, { "name": "Organizational: Pharmacist" }, { "name": "Prescribing Clinician" }, { "name": "System Developer" } ]\n' ;;
      sekmet-erp) roles_for_erp_profile golden-test ;;
      sekmet-laboratory) printf '[ { "name": "Analyst" }, { "name": "LabClerk" }, { "name": "LabManager" }, { "name": "Manager" } ]\n' ;;
      sekmet-analytics) printf '[ { "name": "Admin" }, { "name": "Hospital Analytics Author" }, { "name": "Hospital Analytics Viewer" } ]\n' ;;
      sekmet-authority) printf '[ { "name": "Authority Administrator" }, { "name": "Authority Clerk" } ]\n' ;;
      sekmet-pacs) printf '[ { "name": "Admin" }, { "name": "Clinical Image Viewer" }, { "name": "PACS Administrator" }, { "name": "Radiology Technician" } ]\n' ;;
    esac
  else
    case "$client" in
      sekmet-clinical) printf '[ { "name": "Hospital Administrator" }, { "name": "Organizational: Billing Cashier" }, { "name": "Organizational: Doctor" }, { "name": "Organizational: Nurse" }, { "name": "Organizational: Radiologist" }, { "name": "Organizational: Radiology Scheduler" }, { "name": "Organizational: Registration Clerk" }, { "name": "Organizational: Ward Admitting Clerk" }, { "name": "Organizational: Pharmacist" }, { "name": "Prescribing Clinician" } ]\n' ;;
      sekmet-erp) roles_for_erp_profile hospital-admin ;;
      sekmet-laboratory) printf '[ { "name": "LabManager" }, { "name": "Analyst" }, { "name": "LabClerk" } ]\n' ;;
      sekmet-analytics) printf '[ { "name": "Hospital Analytics Author" }, { "name": "Hospital Analytics Viewer" } ]\n' ;;
      sekmet-authority) printf '[ { "name": "Authority Administrator" }, { "name": "Authority Clerk" } ]\n' ;;
      sekmet-pacs) printf '[ { "name": "Clinical Image Viewer" }, { "name": "PACS Administrator" }, { "name": "Radiology Technician" } ]\n' ;;
    esac
  fi
}
case "$command" in
  config) exit 0 ;;
  get)
    if [ "${1:-}" = users ]; then
      query="$(printf '%s\n' "$*" | sed -n 's/.*username=\([^ ]*\).*/\1/p')"
      printf '[ { "id": "user-id", "username": "%s" } ]\n' "$query"
    elif [ "${1:-}" = groups ]; then
      profile="$(printf '%s\n' "$*" | sed -n 's/.*search=\([^ ]*\).*/\1/p')"
      printf '[ { "id": "protected-%s", "name": "%s", "path": "/sekmet/protected-profiles/%s" } ]\n' "$profile" "$profile" "$profile"
    elif [ "${1:-}" = "users/user-id/groups" ]; then
      printf '[ { "path": "/sekmet/protected-profiles/golden-test" }, { "path": "/sekmet/protected-profiles/hospital-admin" } ]\n'
    elif [ "${1:-}" = get-roles ]; then
      exit 1
    else
      exit 1
    fi
    ;;
  get-roles) roles_for ;;
  update) printf 'update %s\n' "$*" >>"$MOCK_CALLS" ;;
  set-password)
    printf '%s\n' "$*" >>"$MOCK_CALLS"
    grep -Fq -- "--new-password $EXPECTED_PASSWORD" <<<"$*"
    ;;
  add-roles|remove-roles) printf '%s %s\n' "$command" "$*" >>"$MOCK_CALLS" ;;
  *) exit 92 ;;
esac
MOCK_KCADM
chmod +x "$task_tmp/kcadm"

cat >"$task_tmp/compose" <<'MOCK_COMPOSE'
#!/usr/bin/env bash
set -euo pipefail
[ "$*" = "exec -T -e SEKMET_PROFILE -e SEKMET_ACCOUNT_PASSWORD -e SEKMET_ACCOUNT_USERNAME -e SEKMET_ACCOUNT_FIRST_NAME -e SEKMET_ACCOUNT_LAST_NAME -e SEKMET_ACCOUNT_EMAIL -e SEKMET_ACCOUNT_ROLES -e ENABLE_ORTHANC keycloak bash -s" ] || exit 80
export KC_BOOTSTRAP_ADMIN_USERNAME=admin
export KC_BOOTSTRAP_ADMIN_PASSWORD=not-logged
export KCADM_BIN="$MOCK_KCADM"
export EXPECTED_PASSWORD="$SEKMET_ACCOUNT_PASSWORD"
bash -s
MOCK_COMPOSE
chmod +x "$task_tmp/compose"

export MOCK_KCADM="$task_tmp/kcadm"
export MOCK_CALLS="$task_tmp/calls"

EXPECTED_PASSWORD=runtime-test-value
output="$(SEKMET_TEST_PASSWORD="$EXPECTED_PASSWORD" SRX_COMPOSE_SCRIPT="$task_tmp/compose" ENABLE_ORTHANC=true \
  bash "$ROOT/tools/seed-sekmet-user.sh" golden-test)"
grep -Fq 'SEKMET_ACCOUNT=PASS profile=golden-test username=sekmettest' <<<"$output"
grep -Fq -- '--cclientid sekmet-clinical --rolename System Developer' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-clinical --rolename Prescribing Clinician' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-clinical --rolename Organizational: Radiologist' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-clinical --rolename Organizational: Ward Admitting Clerk' "$MOCK_CALLS"
# HIS-0020 D218: the cashier desk role is part of the hospital union.
grep -Fq -- '--cclientid sekmet-clinical --rolename Organizational: Billing Cashier' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-laboratory --rolename Manager' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-analytics --rolename Admin' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-analytics --rolename Hospital Analytics Author' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-erp --rolename General Manager Approver' "$MOCK_CALLS"
for role in 'Employees / Administrator' 'Attendances / Administrator' 'Expenses / Administrator' 'Recruitment / Administrator' 'Time Off / Administrator'; do
  grep -Fq -- "--cclientid sekmet-erp --rolename $role" "$MOCK_CALLS"
done
grep -Fq -- '--cclientid sekmet-authority --rolename Authority Administrator' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-pacs --rolename Admin' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-pacs --rolename PACS Administrator' "$MOCK_CALLS"
# Membership of the protected branch is what makes the profile unwritable by
# the Authority service account; the portal's username check is not the guard.
grep -Fq -- 'update users/user-id/groups/protected-golden-test' "$MOCK_CALLS"
grep -Fq 'protected_group=/sekmet/protected-profiles/golden-test' <<<"$output"

: >"$MOCK_CALLS"
output="$(SEKMET_HOSPITAL_ADMIN_PASSWORD=hospital-test-value SRX_COMPOSE_SCRIPT="$task_tmp/compose" \
  ENABLE_ORTHANC=true bash "$ROOT/tools/seed-sekmet-user.sh" hospital-admin)"
grep -Fq 'SEKMET_ACCOUNT=PASS profile=hospital-admin username=sekmet-50' <<<"$output"
grep -Fq -- '--cclientid sekmet-clinical --rolename Organizational: Doctor' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-clinical --rolename Organizational: Nurse' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-clinical --rolename Organizational: Registration Clerk' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-clinical --rolename Organizational: Pharmacist' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-clinical --rolename Prescribing Clinician' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-clinical --rolename Hospital Administrator' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-laboratory --rolename LabManager' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-laboratory --rolename Analyst' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-laboratory --rolename LabClerk' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-analytics --rolename Hospital Analytics Viewer' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-erp --rolename Billing Cashier' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-erp --rolename Finance Officer' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-erp --rolename General Manager Approver' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-erp --rolename Pharmacist' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-erp --rolename Storekeeper' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-erp --rolename Inventory Manager' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-erp --rolename Procurement Officer' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-erp --rolename Credit Control / Manager' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-erp --rolename Financial Risk / Manager' "$MOCK_CALLS"
for role in 'Employees / Administrator' 'Attendances / Administrator' 'Expenses / Administrator' 'Recruitment / Administrator' 'Time Off / Administrator'; do
  grep -Fq -- "--cclientid sekmet-erp --rolename $role" "$MOCK_CALLS"
done
grep -Fq -- '--cclientid sekmet-authority --rolename Authority Clerk' "$MOCK_CALLS"
grep -Fq -- 'update users/user-id/groups/protected-hospital-admin' "$MOCK_CALLS"
grep -Fq 'protected_group=/sekmet/protected-profiles/hospital-admin' <<<"$output"
grep -Fq -- '--cclientid sekmet-authority --rolename Authority Administrator' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-pacs --rolename Radiology Technician' "$MOCK_CALLS"
grep -Fq -- '--cclientid sekmet-pacs --rolename Clinical Image Viewer' "$MOCK_CALLS"
if grep -Eq 'Administration / (Settings|Access Rights)|System Developer|runtime-test-value' "$MOCK_CALLS"; then
  echo "hospital administrator received implementation roles or a credential leaked" >&2
  exit 1
fi

# D211/D217: --sso-signin hands the profile's password to the SSO sign-in helper
# through its environment only, for both protected profiles, and touches no
# Keycloak state.
mkdir -p "$task_tmp/bin"
real_python="$(command -v python3)"
cat >"$task_tmp/bin/python3" <<MOCK_PYTHON
#!/usr/bin/env bash
case "\${1:-}" in
  */tools/sekmet-sso-signin.py)
    printf '%s|%s|%s|%s|%s\\n' "\$2" "\$3" "\$4" "\${SRX_SIGNIN_EXPECTED_LOGIN:-}" \\
      "\$([ "\${SRX_SIGNIN_PASSWORD:-}" = "\$EXPECTED_SIGNIN_PASSWORD" ] && echo env || echo missing)" \\
      >>"$task_tmp/signin-calls"
    printf '%s\\n' "\$*" >>"$task_tmp/signin-argv"
    echo "SEKMET_SSO_SIGNIN=PASS application=\$2 profile=\$3"
    ;;
  *) exec "$real_python" "\$@" ;;
esac
MOCK_PYTHON
chmod +x "$task_tmp/bin/python3"
: >"$MOCK_CALLS"
signin_password=signin-test-value
PATH="$task_tmp/bin:$PATH" EXPECTED_SIGNIN_PASSWORD="$signin_password" \
  SEKMET_TEST_PASSWORD="${signin_password}" SRX_COMPOSE_SCRIPT="$task_tmp/compose" \
  bash "$ROOT/tools/seed-sekmet-user.sh" golden-test --sso-signin </dev/null
PATH="$task_tmp/bin:$PATH" EXPECTED_SIGNIN_PASSWORD="$signin_password" \
  SEKMET_HOSPITAL_ADMIN_PASSWORD="${signin_password}" SRX_COMPOSE_SCRIPT="$task_tmp/compose" \
  bash "$ROOT/tools/seed-sekmet-user.sh" hospital-admin --sso-signin </dev/null
for application in odoo openmrs senaite superset; do
  grep -Fxq "$application|golden-test|sekmettest|sekmettest@example.org|env" "$task_tmp/signin-calls"
  grep -Fxq "$application|hospital-admin|sekmet-50|sekmet-50@example.org|env" "$task_tmp/signin-calls"
done
[ "$(wc -l <"$task_tmp/signin-calls")" -eq 8 ]
if grep -Fq signin-test-value "$task_tmp/signin-argv" || [ -s "$MOCK_CALLS" ]; then
  echo "SSO sign-in placed a credential on the command line or touched Keycloak" >&2
  exit 1
fi

echo "SEKMET_ACCOUNT_RECONCILER_TEST=PASS profiles=golden-test,hospital-admin sso_signin=both"
