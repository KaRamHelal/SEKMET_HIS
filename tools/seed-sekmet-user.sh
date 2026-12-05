#!/usr/bin/env bash
# Idempotently reconcile one declared SEKMET account profile in Keycloak.
# With --sso-signin, sign the profile into Odoo, OpenMRS, SENAITE and Superset
# through their public SSO flows instead (HIS-0020 D211, D217); each creates
# and role-maps its user only at that sign-in.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/tools/sekmet-access-profiles.sh"
COMPOSE_SCRIPT="${SRX_COMPOSE_SCRIPT:-$ROOT/deploy/srx-compose.sh}"
LOCAL_ENV="${ENV_FILE:-/run/srx-his/secrets/application.env}"
PROFILE="${1:-}"
MODE="${2:-}"
case "$MODE" in ''|--sso-signin) ;; *) echo "usage: $0 {golden-test|hospital-admin} [--sso-signin]" >&2; exit 2;; esac
: "${ENABLE_ORTHANC:=true}"
case "$ENABLE_ORTHANC" in true|false) ;; *) echo "ENABLE_ORTHANC must be true or false" >&2; exit 2;; esac
export ENABLE_ORTHANC

username="$(sekmet_profile_username "$PROFILE")" || {
  echo "usage: $0 {golden-test|hospital-admin} [--sso-signin]" >&2
  exit 2
}
password_variable="$(sekmet_profile_password_variable "$PROFILE")"

desired_password="${!password_variable:-}"
if [ -z "$desired_password" ] && [ -f "$LOCAL_ENV" ]; then
  desired_password="$(sed -n "s/^${password_variable}=//p" "$LOCAL_ENV" | tail -n1)"
fi
if [ -z "$desired_password" ] && [ -t 0 ]; then
  read -rsp "Password for $username: " desired_password
  printf '\n' >&2
elif [ -z "$desired_password" ]; then
  IFS= read -r desired_password || true
fi

[ -n "$desired_password" ] || {
  echo "$password_variable must be supplied through the environment, OpenBao materialization or stdin" >&2
  exit 2
}

if [ "$MODE" = --sso-signin ]; then
  signin_email="$(sekmet_profile_email "$PROFILE")"
  for application in odoo openmrs senaite superset; do
    SRX_SIGNIN_PASSWORD="$desired_password" SRX_SIGNIN_EXPECTED_LOGIN="$signin_email" \
      python3 "$ROOT/tools/sekmet-sso-signin.py" "$application" "$PROFILE" "$username" || exit
  done
  exit 0
fi

# The credential is never placed on a command line. The in-container shell
# captures and unsets it before invoking kcadm.
SEKMET_ACCOUNT_USERNAME="$(sekmet_profile_username "$PROFILE")" \
SEKMET_ACCOUNT_FIRST_NAME="$(sekmet_profile_first_name "$PROFILE")" \
SEKMET_ACCOUNT_LAST_NAME="$(sekmet_profile_last_name "$PROFILE")" \
SEKMET_ACCOUNT_EMAIL="$(sekmet_profile_email "$PROFILE")" \
SEKMET_ACCOUNT_ROLES="$(sekmet_profile_roles "$PROFILE" "$ENABLE_ORTHANC")" \
SEKMET_PROFILE="$PROFILE" SEKMET_ACCOUNT_PASSWORD="$desired_password" \
  bash "$COMPOSE_SCRIPT" exec -T -e SEKMET_PROFILE -e SEKMET_ACCOUNT_PASSWORD \
  -e SEKMET_ACCOUNT_USERNAME -e SEKMET_ACCOUNT_FIRST_NAME \
  -e SEKMET_ACCOUNT_LAST_NAME -e SEKMET_ACCOUNT_EMAIL -e SEKMET_ACCOUNT_ROLES \
  -e ENABLE_ORTHANC \
  keycloak bash -s <<'KEYCLOAK_SCRIPT'
set -euo pipefail
profile="${SEKMET_PROFILE:-}"
account_password="${SEKMET_ACCOUNT_PASSWORD:-}"
username="${SEKMET_ACCOUNT_USERNAME:-}"
first_name="${SEKMET_ACCOUNT_FIRST_NAME:-}"
last_name="${SEKMET_ACCOUNT_LAST_NAME:-}"
email="${SEKMET_ACCOUNT_EMAIL:-}"
account_roles="${SEKMET_ACCOUNT_ROLES:-}"
unset SEKMET_PROFILE SEKMET_ACCOUNT_PASSWORD SEKMET_ACCOUNT_USERNAME \
  SEKMET_ACCOUNT_FIRST_NAME SEKMET_ACCOUNT_LAST_NAME SEKMET_ACCOUNT_EMAIL \
  SEKMET_ACCOUNT_ROLES
[ -n "$profile" ] && [ -n "$account_password" ] && [ -n "$username" ] && \
  [ -n "$first_name" ] && [ -n "$last_name" ] && [ -n "$email" ] && \
  [ -n "$account_roles" ] || exit 2
: "${ENABLE_ORTHANC:=true}"
desired_roles() { printf '%s\n' "$account_roles"; }

KCADM_BIN="${KCADM_BIN:-/opt/keycloak/bin/kcadm.sh}"
task_tmp="$(mktemp -d /tmp/srx-sekmet-account.XXXXXX)"
cleanup() { find "$task_tmp" -xdev -depth -delete; }
trap cleanup EXIT
export HOME="$task_tmp"
kcadm() { "$KCADM_BIN" "$@"; }
json_names() {
  grep -o '"name"[[:space:]]*:[[:space:]]*"[^"]*"' \
    | sed 's/^.*"name"[[:space:]]*:[[:space:]]*"//; s/"$//' || true
}

deadline=$((SECONDS + 180))
until kcadm config credentials --server http://localhost:8080 --realm master \
    --user "$KC_BOOTSTRAP_ADMIN_USERNAME" \
    --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null 2>&1; do
  [ "$SECONDS" -lt "$deadline" ] || {
    echo "SEKMET_ACCOUNT=FAIL profile=$profile reason=keycloak-not-ready" >&2
    exit 1
  }
  sleep 3
done

user_json="$(kcadm get users -r sekmet -q "username=$username" -q exact=true --fields id,username)"
user_id="$(sed -n 's/.*"id"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' <<<"$user_json" | head -n1)"
if [ -z "$user_id" ]; then
  kcadm create users -r sekmet -s "username=$username" -s enabled=true \
    -s emailVerified=true -s "firstName=$first_name" -s "lastName=$last_name" \
    -s "email=$email" >/dev/null
  user_json="$(kcadm get users -r sekmet -q "username=$username" -q exact=true --fields id,username)"
  user_id="$(sed -n 's/.*"id"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' <<<"$user_json" | head -n1)"
fi
[ -n "$user_id" ] || {
  echo "SEKMET_ACCOUNT=FAIL profile=$profile reason=user-not-found" >&2
  exit 1
}

kcadm update "users/$user_id" -r sekmet -s enabled=true -s emailVerified=true \
  -s "firstName=$first_name" -s "lastName=$last_name" -s "email=$email" \
  -s 'attributes={"gender":["O"],"provider":["true"],"provider_role_uuid":["7d68b81d-aa2f-5fd6-a24b-d1dca6a64ac9"]}' >/dev/null
kcadm set-password -r sekmet --username "$username" --new-password "$account_password" >/dev/null
unset account_password

# Realm scope is exact: the canonical default role and nothing else directly.
while IFS= read -r role; do
  [ -n "$role" ] || continue
  [ "$role" = default-roles-sekmet ] || \
    kcadm remove-roles -r sekmet --uusername "$username" --rolename "$role" >/dev/null
done < <(kcadm get-roles -r sekmet --uusername "$username" | json_names)
kcadm add-roles -r sekmet --uusername "$username" --rolename default-roles-sekmet >/dev/null

clients=(sekmet-clinical sekmet-erp sekmet-laboratory sekmet-analytics sekmet-authority)
[ "$ENABLE_ORTHANC" != true ] || clients+=(sekmet-pacs)
if [ "$ENABLE_ORTHANC" != true ]; then
  pacs_client="$(kcadm get clients -r sekmet -q clientId=sekmet-pacs --fields id,clientId 2>/dev/null || true)"
  if grep -q '"id"' <<<"$pacs_client"; then
    while IFS= read -r role; do
      [ -n "$role" ] || continue
      kcadm remove-roles -r sekmet --uusername "$username" \
        --cclientid sekmet-pacs --rolename "$role" >/dev/null
    done < <(kcadm get-roles -r sekmet --uusername "$username" --cclientid sekmet-pacs | json_names)
  fi
fi
for client in "${clients[@]}"; do
  while IFS= read -r role; do
    [ -n "$role" ] || continue
    if ! desired_roles | grep -Fxq "$client|$role"; then
      kcadm remove-roles -r sekmet --uusername "$username" \
        --cclientid "$client" --rolename "$role" >/dev/null
    fi
  done < <(kcadm get-roles -r sekmet --uusername "$username" --cclientid "$client" | json_names)
done
while IFS='|' read -r client role; do
  kcadm add-roles -r sekmet --uusername "$username" \
    --cclientid "$client" --rolename "$role" >/dev/null
done < <(desired_roles)

realm_roles="$(kcadm get-roles -r sekmet --uusername "$username" | json_names)"
[ "$realm_roles" = default-roles-sekmet ] || {
  echo "SEKMET_ACCOUNT=FAIL profile=$profile reason=realm-role-drift" >&2
  exit 1
}
for client in "${clients[@]}"; do
  actual="$(kcadm get-roles -r sekmet --uusername "$username" --cclientid "$client" | json_names | sort)"
  expected="$(desired_roles | sed -n "s/^$client|//p" | sort)"
  [ "$actual" = "$expected" ] || {
    echo "SEKMET_ACCOUNT=FAIL profile=$profile client=$client reason=client-role-drift" >&2
    exit 1
  }
done

# The protected branch is the only place a manage deny remains, and Keycloak
# resolves user management through the member's group ancestry. Membership is
# therefore what makes this profile unwritable by the Authority service
# account, instead of relying on the portal refusing the username.
protected_path="/sekmet/protected-profiles/$profile"
protected_id="$(kcadm get groups -r sekmet -q "search=$profile" -q exact=true \
  -q briefRepresentation=false -q populateHierarchy=false --fields id,name,path 2>/dev/null \
  | tr -d ' \n' | grep -o "{\"id\":\"[^\"]*\",\"name\":\"$profile\",\"path\":\"$protected_path\"" \
  | sed 's/{"id":"//; s/".*//' | head -n1)"
[ -n "$protected_id" ] || {
  echo "SEKMET_ACCOUNT=FAIL profile=$profile reason=protected-group-absent" >&2
  exit 1
}
kcadm update "users/$user_id/groups/$protected_id" -r sekmet -n >/dev/null
memberships="$(kcadm get "users/$user_id/groups" -r sekmet --fields path | tr -d ' \n')"
case "$memberships" in
  *"\"path\":\"$protected_path\""*) ;;
  *)
    echo "SEKMET_ACCOUNT=FAIL profile=$profile reason=protected-membership-readback" >&2
    exit 1
    ;;
esac

client_list="$(IFS=,; echo "${clients[*]}")"
echo "SEKMET_ACCOUNT=PASS profile=$profile username=$username clients=$client_list protected_group=$protected_path pacs_enabled=$ENABLE_ORTHANC"
KEYCLOAK_SCRIPT

unset desired_password
