#!/usr/bin/env bash
# Idempotently reconcile the retained Keycloak realm with the canonical SEKMET identity contract.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_SCRIPT="${SRX_COMPOSE_SCRIPT:-$ROOT/deploy/srx-compose.sh}"
: "${ENABLE_ORTHANC:=true}"
case "$ENABLE_ORTHANC" in true|false) ;; *) echo "ENABLE_ORTHANC must be true or false" >&2; exit 2;; esac
export ENABLE_ORTHANC

projected_client_roles="$(python3 "$ROOT/tools/sekmet-iam.py" projection --orthanc true)"
[ -n "$projected_client_roles" ] || {
  echo "SEKMET_IDENTITY=FAIL reason=active-native-projections-absent" >&2
  exit 1
}
export SEKMET_IDENTITY_PROJECTED_ROLES="$projected_client_roles"

machine_projections="$(python3 - "$ROOT" <<'PY'
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
inventory = json.loads(
    (root / "contracts/sekmet-iam/inventory/internal-services.lock.json").read_text(
        encoding="utf-8"
    )
)
for principal in inventory.get("machinePrincipals", []):
    if principal.get("status") != "active":
        continue
    for grant in principal.get("grants", []):
        print("|".join((
            principal["id"],
            principal["clientId"],
            principal["serviceAccountClientId"],
            principal["serviceAccountUsername"],
            principal["enabledBy"],
            grant,
            principal["tokenRoleSourceClientId"],
            principal["tokenClaim"],
        )))
PY
)"
[ -n "$machine_projections" ] || {
  echo "SEKMET_IDENTITY=FAIL reason=machine-projections-absent" >&2
  exit 1
}
export SEKMET_IAM_MACHINE_PROJECTIONS="$machine_projections"

bash "$COMPOSE_SCRIPT" exec -T -e ENABLE_ORTHANC -e SEKMET_IDENTITY_PROJECTED_ROLES \
  -e SEKMET_IAM_MACHINE_PROJECTIONS keycloak bash -s <<'KEYCLOAK_SCRIPT'
set -euo pipefail
: "${ENABLE_ORTHANC:=true}"
: "${SEKMET_AUTHORITY_CLIENT_UUID:?SEKMET_AUTHORITY_CLIENT_UUID is required}"
: "${SEKMET_AUTHORITY_CLIENT_SECRET:?SEKMET_AUTHORITY_CLIENT_SECRET is required}"
: "${SEKMET_IDENTITY_PROJECTED_ROLES:?SEKMET_IDENTITY_PROJECTED_ROLES is required}"
: "${SEKMET_IAM_MACHINE_PROJECTIONS:?SEKMET_IAM_MACHINE_PROJECTIONS is required}"

KCADM_BIN="${KCADM_BIN:-/opt/keycloak/bin/kcadm.sh}"
tmp_home="$(mktemp -d /tmp/srx-sekmet-identity.XXXXXX)"
cleanup() { find "$tmp_home" -xdev -depth -delete; }
trap cleanup EXIT
export HOME="$tmp_home"

kcadm() { "$KCADM_BIN" "$@"; }
deadline=$((SECONDS + 180))
until kcadm config credentials \
    --server http://localhost:8080 \
    --realm master \
    --user "$KC_BOOTSTRAP_ADMIN_USERNAME" \
    --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null 2>&1; do
  [ "$SECONDS" -lt "$deadline" ] || {
    echo "SEKMET_IDENTITY=FAIL reason=keycloak-not-ready" >&2
    exit 1
  }
  sleep 3
done

realm_exists() { kcadm get "realms/$1" >/dev/null 2>&1; }
json_id() { sed -n 's/.*"id"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n1; }
client_uuid() {
  kcadm get clients -r "$1" -q "clientId=$2" --fields id,clientId 2>/dev/null | json_id
}
role_exists() { kcadm get "roles/$2" -r "$1" >/dev/null 2>&1; }
json_names() {
  { grep -o '"name"[[:space:]]*:[[:space:]]*"[^"]*"' || true; } \
    | sed 's/^.*"name"[[:space:]]*:[[:space:]]*"//; s/"$//'
}
declare -A loaded_client_roles=()
declare -A client_roles=()
load_client_roles() {
  local client_uuid="$1" role
  [ -z "${loaded_client_roles[$client_uuid]:-}" ] || return 0
  while IFS= read -r role; do
    [ -z "$role" ] || client_roles["$client_uuid|$role"]=1
  done < <(kcadm get "clients/$client_uuid/roles" -r sekmet --fields name | json_names)
  loaded_client_roles[$client_uuid]=1
}
required_named_id() {
  local resource="$1" expected_name="$2" kind="$3" output object id="" count=0
  output="$(kcadm get "$resource" -r sekmet --fields id,name)"
  while IFS= read -r object || [ -n "$object" ]; do
    if grep -Eq "\"name\"[[:space:]]*:[[:space:]]*\"$expected_name\"" <<<"$object"; then
      id="$(json_id <<<"$object")"
      [ -n "$id" ] || {
        echo "SEKMET_IDENTITY=FAIL reason=canonical-object-id-absent kind=$kind name=$expected_name" >&2
        exit 1
      }
      count=$((count + 1))
    fi
  done < <(tr -d '\n\r' <<<"$output" | sed 's/}[[:space:]]*,[[:space:]]*{/}\n{/g')
  [ "$count" = 1 ] || {
    echo "SEKMET_IDENTITY=FAIL reason=canonical-object-count kind=$kind name=$expected_name count=$count" >&2
    exit 1
  }
  printf '%s\n' "$id"
}
role_count() {
  local output
  output="$(kcadm get "clients/$2/roles" -r "$1" --fields id,name)"
  grep -c '"id"' <<<"$output" || true
}
protocol_mapper_id() {
  local output object
  output="$(kcadm get "clients/$2/protocol-mappers/models" -r "$1" --fields id,name)"
  while IFS= read -r object || [ -n "$object" ]; do
    if grep -Eq '"name"[[:space:]]*:[[:space:]]*"client roles"' <<<"$object"; then
      json_id <<<"$object"
      return
    fi
  done < <(tr -d '\n\r' <<<"$output" | sed 's/}[[:space:]]*,[[:space:]]*{/}\n{/g')
}
user_attribute_mapper_id() {
  local output object mapper_name="$3"
  output="$(kcadm get "clients/$2/protocol-mappers/models" -r "$1" --fields id,name)"
  while IFS= read -r object || [ -n "$object" ]; do
    if grep -Eq "\"name\"[[:space:]]*:[[:space:]]*\"$mapper_name\"" <<<"$object"; then
      json_id <<<"$object"
      return
    fi
  done < <(tr -d '\n\r' <<<"$output" | sed 's/}[[:space:]]*,[[:space:]]*{/}\n{/g')
}
workplace_mapper_id() {
  local output object id="" count=0
  output="$(kcadm get "clients/$1/protocol-mappers/models" -r sekmet --fields id,name)"
  while IFS= read -r object || [ -n "$object" ]; do
    if grep -Eq '"name"[[:space:]]*:[[:space:]]*"sekmet\.workplace"' <<<"$object"; then
      id="$(json_id <<<"$object")"
      count=$((count + 1))
    fi
  done < <(tr -d '\n\r' <<<"$output" | sed 's/}[[:space:]]*,[[:space:]]*{/}\n{/g')
  [ "$count" -le 1 ] && { [ "$count" = 0 ] || [ -n "$id" ]; } || {
    echo "SEKMET_IDENTITY=FAIL reason=workplace-mapper-identity client_uuid=$1 count=$count" >&2
    return 1
  }
  printf '%s\n' "$id"
}
workplace_mapper_matches() {
  local compact
  compact="$(tr -d '[:space:]' <<<"$1")"
  grep -Fq '"name":"sekmet.workplace"' <<<"$compact" \
    && grep -Fq '"protocol":"openid-connect"' <<<"$compact" \
    && grep -Fq '"protocolMapper":"oidc-usermodel-attribute-mapper"' <<<"$compact" \
    && grep -Fq '"consentRequired":false' <<<"$compact" \
    && grep -Fq '"user.attribute":"sekmet.workplace"' <<<"$compact" \
    && grep -Fq '"claim.name":"sekmet.workplace"' <<<"$compact" \
    && grep -Fq '"jsonType.label":"String"' <<<"$compact" \
    && grep -Fq '"id.token.claim":"true"' <<<"$compact" \
    && grep -Fq '"access.token.claim":"true"' <<<"$compact" \
    && grep -Fq '"userinfo.token.claim":"true"' <<<"$compact"
}
reconcile_workplace_mapper() {
  local client_uuid="$1" mapper_id mapper_json
  local config='{"user.attribute":"sekmet.workplace","claim.name":"sekmet.workplace","jsonType.label":"String","id.token.claim":"true","access.token.claim":"true","userinfo.token.claim":"true"}'
  mapper_id="$(workplace_mapper_id "$client_uuid")"
  if [ -n "$mapper_id" ]; then
    mapper_json="$(kcadm get "clients/$client_uuid/protocol-mappers/models/$mapper_id" -r sekmet)"
    workplace_mapper_matches "$mapper_json" && return 0
    kcadm update "clients/$client_uuid/protocol-mappers/models/$mapper_id" -r sekmet \
      -s name=sekmet.workplace -s protocol=openid-connect \
      -s protocolMapper=oidc-usermodel-attribute-mapper \
      -s consentRequired=false -s "config=$config" >/dev/null
  else
    kcadm create "clients/$client_uuid/protocol-mappers/models" -r sekmet \
      -s name=sekmet.workplace -s protocol=openid-connect \
      -s protocolMapper=oidc-usermodel-attribute-mapper \
      -s consentRequired=false -s "config=$config" >/dev/null
  fi
  changed=true
  mapper_id="$(workplace_mapper_id "$client_uuid")"
  [ -n "$mapper_id" ] || {
    echo "SEKMET_IDENTITY=FAIL reason=workplace-mapper-absent client_uuid=$client_uuid" >&2
    return 1
  }
  mapper_json="$(kcadm get "clients/$client_uuid/protocol-mappers/models/$mapper_id" -r sekmet)"
  workplace_mapper_matches "$mapper_json" || {
    echo "SEKMET_IDENTITY=FAIL reason=workplace-mapper-readback client_uuid=$client_uuid" >&2
    return 1
  }
}
pacs_roles_mapper_id() {
  local output object
  output="$(kcadm get "clients/$2/protocol-mappers/models" -r "$1" --fields id,name)"
  while IFS= read -r object || [ -n "$object" ]; do
    if grep -Eq '"name"[[:space:]]*:[[:space:]]*"PACS roles for authorization service"' <<<"$object"; then
      json_id <<<"$object"
      return
    fi
  done < <(tr -d '\n\r' <<<"$output" | sed 's/}[[:space:]]*,[[:space:]]*{/}\n{/g')
}
pacs_audience_mapper_id() {
  local output object
  output="$(kcadm get "clients/$2/protocol-mappers/models" -r "$1" --fields id,name)"
  while IFS= read -r object || [ -n "$object" ]; do
    if grep -Eq '"name"[[:space:]]*:[[:space:]]*"PACS authorization audience"' <<<"$object"; then
      json_id <<<"$object"
      return
    fi
  done < <(tr -d '\n\r' <<<"$output" | sed 's/}[[:space:]]*,[[:space:]]*{/}\n{/g')
}
ensure_client_role() {
  local client_uuid="$1" role="$2" key
  key="$client_uuid|$role"
  load_client_roles "$client_uuid"
  if [ -z "${client_roles[$key]:-}" ]; then
    kcadm create "clients/$client_uuid/roles" -r sekmet -s "name=$role" >/dev/null
    client_roles[$key]=1
    changed=true
  fi
}
ensure_projected_client_roles() {
  local client_uuid="$1" client_id="$2" projected_client role found=false
  while IFS='|' read -r projected_client role; do
    [ -n "$projected_client" ] && [ -n "$role" ] || continue
    if [ "$projected_client" = "$client_id" ]; then
      ensure_client_role "$client_uuid" "$role"
      found=true
    fi
  done <<<"$SEKMET_IDENTITY_PROJECTED_ROLES"
  $found || {
    echo "SEKMET_IDENTITY=FAIL reason=client-native-projections-absent client=$client_id" >&2
    exit 1
  }
}
reconcile_logout_contract() {
  local client_uuid="$1" frontchannel_url="$2" post_logout_url="$3" client_json compact
  kcadm update "clients/$client_uuid" -r sekmet \
    -s frontchannelLogout=true \
    -s "attributes.\"frontchannel.logout.url\"=$frontchannel_url" \
    -s "attributes.\"post.logout.redirect.uris\"=$post_logout_url" >/dev/null
  client_json="$(kcadm get "clients/$client_uuid" -r sekmet --fields 'frontchannelLogout,attributes(*)')"
  compact="$(tr -d '[:space:]' <<<"$client_json")"
  if ! grep -Fq '"frontchannelLogout":true' <<<"$compact" || \
      ! grep -Fq "\"frontchannel.logout.url\":\"$frontchannel_url\"" <<<"$compact" || \
      ! grep -Fq "\"post.logout.redirect.uris\":\"$post_logout_url\"" <<<"$compact"; then
    echo "SEKMET_IDENTITY=FAIL reason=client-logout-contract-readback client_uuid=$client_uuid" >&2
    exit 1
  fi
}
reconcile_client_roles_mapper() {
  local client_id="$1" mapped_client_id="$2" mapper_id mapper_json compact config
  mapper_id="$(protocol_mapper_id sekmet "$client_id")"
  config="{\"introspection.token.claim\":\"true\",\"multivalued\":\"true\",\"userinfo.token.claim\":\"true\",\"id.token.claim\":\"true\",\"access.token.claim\":\"true\",\"claim.name\":\"roles\",\"jsonType.label\":\"String\",\"usermodel.clientRoleMapping.clientId\":\"$mapped_client_id\"}"

  if [ -z "$mapper_id" ]; then
    kcadm create "clients/$client_id/protocol-mappers/models" -r sekmet \
      -s 'name=client roles' -s protocol=openid-connect \
      -s protocolMapper=oidc-usermodel-client-role-mapper \
      -s consentRequired=false -s "config=$config" >/dev/null
    changed=true
    return
  fi

  mapper_json="$(kcadm get "clients/$client_id/protocol-mappers/models/$mapper_id" -r sekmet)"
  compact="$(tr -d '[:space:]' <<<"$mapper_json")"
  if grep -Fq '"name":"clientroles"' <<<"$compact" \
      && grep -Fq '"protocol":"openid-connect"' <<<"$compact" \
      && grep -Fq '"protocolMapper":"oidc-usermodel-client-role-mapper"' <<<"$compact" \
      && grep -Fq '"claim.name":"roles"' <<<"$compact" \
      && grep -Fq '"introspection.token.claim":"true"' <<<"$compact" \
      && grep -Fq '"userinfo.token.claim":"true"' <<<"$compact" \
      && grep -Fq '"id.token.claim":"true"' <<<"$compact" \
      && grep -Fq '"access.token.claim":"true"' <<<"$compact" \
      && grep -Fq "\"usermodel.clientRoleMapping.clientId\":\"$mapped_client_id\"" <<<"$compact"; then
    return
  fi

  kcadm update "clients/$client_id/protocol-mappers/models/$mapper_id" -r sekmet \
    -s 'name=client roles' -s protocol=openid-connect \
    -s protocolMapper=oidc-usermodel-client-role-mapper \
    -s consentRequired=false -s "config=$config" >/dev/null
  changed=true
}
reconcile_user_attribute_mapper() {
  local client_id="$1" mapper_name="$2" attribute="$3" multivalued="$4" mapper_id mapper_json compact config
  mapper_id="$(user_attribute_mapper_id sekmet "$client_id" "$mapper_name")"
  config="{\"user.attribute\":\"$attribute\",\"introspection.token.claim\":\"true\",\"userinfo.token.claim\":\"true\",\"id.token.claim\":\"true\",\"access.token.claim\":\"true\",\"claim.name\":\"$attribute\",\"jsonType.label\":\"String\",\"multivalued\":\"$multivalued\"}"

  if [ -z "$mapper_id" ]; then
    kcadm create "clients/$client_id/protocol-mappers/models" -r sekmet \
      -s "name=$mapper_name" -s protocol=openid-connect \
      -s protocolMapper=oidc-usermodel-attribute-mapper \
      -s consentRequired=false -s "config=$config" >/dev/null
    changed=true
    return
  fi

  mapper_json="$(kcadm get "clients/$client_id/protocol-mappers/models/$mapper_id" -r sekmet)"
  compact="$(tr -d '[:space:]' <<<"$mapper_json")"
  if grep -Fq '"protocolMapper":"oidc-usermodel-attribute-mapper"' <<<"$compact" \
      && grep -Fq "\"user.attribute\":\"$attribute\"" <<<"$compact" \
      && grep -Fq "\"claim.name\":\"$attribute\"" <<<"$compact" \
      && grep -Fq "\"multivalued\":\"$multivalued\"" <<<"$compact" \
      && grep -Fq '"userinfo.token.claim":"true"' <<<"$compact" \
      && grep -Fq '"id.token.claim":"true"' <<<"$compact" \
      && grep -Fq '"access.token.claim":"true"' <<<"$compact"; then
    return
  fi

  kcadm update "clients/$client_id/protocol-mappers/models/$mapper_id" -r sekmet \
    -s "name=$mapper_name" -s protocol=openid-connect \
    -s protocolMapper=oidc-usermodel-attribute-mapper \
    -s consentRequired=false -s "config=$config" >/dev/null
  changed=true
}
reconcile_user_profile() {
  local current compact readback
  current="$(kcadm get users/profile -r sekmet)"
  compact="$(tr -d '[:space:]' <<<"$current")"
  if grep -Fq '"unmanagedAttributePolicy":"ADMIN_EDIT"' <<<"$compact"; then
    return
  fi
  if ! grep -Fq '"unmanagedAttributePolicy":"ENABLED"' <<<"$compact"; then
    echo 'SEKMET_IDENTITY=FAIL reason=user-profile-policy-unexpected' >&2
    return 1
  fi
  sed -E 's/"unmanagedAttributePolicy"[[:space:]]*:[[:space:]]*"ENABLED"/"unmanagedAttributePolicy":"ADMIN_EDIT"/' \
    <<<"$current" >"$tmp_home/user-profile.json"
  kcadm update users/profile -r sekmet -f "$tmp_home/user-profile.json" >/dev/null
  readback="$(kcadm get users/profile -r sekmet | tr -d '[:space:]')"
  if ! grep -Fq '"unmanagedAttributePolicy":"ADMIN_EDIT"' <<<"$readback"; then
    echo 'SEKMET_IDENTITY=FAIL reason=user-profile-policy-readback' >&2
    return 1
  fi
  changed=true
}
reconcile_pacs_roles_mapper() {
  local client_id="$1" mapper_id mapper_json compact config
  mapper_id="$(pacs_roles_mapper_id sekmet "$client_id")"
  config='{"introspection.token.claim":"true","multivalued":"true","userinfo.token.claim":"true","id.token.claim":"true","access.token.claim":"true","claim.name":"realm_access.roles","jsonType.label":"String","usermodel.clientRoleMapping.clientId":"sekmet-pacs"}'

  if [ -z "$mapper_id" ]; then
    kcadm create "clients/$client_id/protocol-mappers/models" -r sekmet \
      -s 'name=PACS roles for authorization service' -s protocol=openid-connect \
      -s protocolMapper=oidc-usermodel-client-role-mapper \
      -s consentRequired=false -s "config=$config" >/dev/null
    changed=true
    return
  fi

  mapper_json="$(kcadm get "clients/$client_id/protocol-mappers/models/$mapper_id" -r sekmet)"
  compact="$(tr -d '[:space:]' <<<"$mapper_json")"
  if grep -Fq '"protocolMapper":"oidc-usermodel-client-role-mapper"' <<<"$compact" \
      && grep -Fq '"claim.name":"realm_access.roles"' <<<"$compact" \
      && grep -Fq '"usermodel.clientRoleMapping.clientId":"sekmet-pacs"' <<<"$compact" \
      && grep -Fq '"access.token.claim":"true"' <<<"$compact"; then
    return
  fi

  kcadm update "clients/$client_id/protocol-mappers/models/$mapper_id" -r sekmet \
    -s 'name=PACS roles for authorization service' -s protocol=openid-connect \
    -s protocolMapper=oidc-usermodel-client-role-mapper \
    -s consentRequired=false -s "config=$config" >/dev/null
  changed=true
}
reconcile_pacs_audience_mapper() {
  local client_id="$1" mapper_id mapper_json compact config
  mapper_id="$(pacs_audience_mapper_id sekmet "$client_id")"
  config='{"included.client.audience":"account","introspection.token.claim":"true","id.token.claim":"false","access.token.claim":"true"}'

  if [ -z "$mapper_id" ]; then
    kcadm create "clients/$client_id/protocol-mappers/models" -r sekmet \
      -s 'name=PACS authorization audience' -s protocol=openid-connect \
      -s protocolMapper=oidc-audience-mapper \
      -s consentRequired=false -s "config=$config" >/dev/null
    changed=true
    return
  fi

  mapper_json="$(kcadm get "clients/$client_id/protocol-mappers/models/$mapper_id" -r sekmet)"
  compact="$(tr -d '[:space:]' <<<"$mapper_json")"
  if grep -Fq '"protocolMapper":"oidc-audience-mapper"' <<<"$compact" \
      && grep -Fq '"included.client.audience":"account"' <<<"$compact" \
      && grep -Fq '"access.token.claim":"true"' <<<"$compact" \
      && grep -Fq '"id.token.claim":"false"' <<<"$compact"; then
    return
  fi

  kcadm update "clients/$client_id/protocol-mappers/models/$mapper_id" -r sekmet \
    -s 'name=PACS authorization audience' -s protocol=openid-connect \
    -s protocolMapper=oidc-audience-mapper \
    -s consentRequired=false -s "config=$config" >/dev/null
  changed=true
}
service_account_user_id() {
  local username="$1" client_id="$2" object id
  object="$(kcadm get "clients/$client_id/service-account-user" -r sekmet --fields id,username)"
  grep -Eq "\"username\"[[:space:]]*:[[:space:]]*\"$username\"" <<<"$object" || {
    echo "SEKMET_IDENTITY=FAIL reason=machine-service-account-client-mismatch user=$username" >&2
    exit 1
  }
  id="$(json_id <<<"$object")"
  [ -n "$id" ] || {
    echo "SEKMET_IDENTITY=FAIL reason=machine-service-account-id-absent user=$username" >&2
    exit 1
  }
  printf '%s\n' "$id"
}
direct_client_roles() {
  local username="$1" client_id="$2"
  { kcadm get-roles -r sekmet --uusername "$username" --cclientid "$client_id" 2>/dev/null || true; } \
    | json_names | sort
}
replace_direct_client_roles() {
  local username="$1" client_id="$2" desired="$3" role current
  current="$(direct_client_roles "$username" "$client_id")"
  [ "$current" = "$desired" ] || {
    while IFS= read -r role; do
      [ -z "$role" ] || kcadm remove-roles -r sekmet --uusername "$username" \
        --cclientid "$client_id" --rolename "$role" >/dev/null
    done <<<"$current"
    if [ -n "$desired" ]; then
      while IFS= read -r role; do
        [ -z "$role" ] || kcadm add-roles -r sekmet --uusername "$username" \
          --cclientid "$client_id" --rolename "$role" >/dev/null
      done <<<"$desired"
    fi
    changed=true
  }
  current="$(direct_client_roles "$username" "$client_id")"
  [ "$current" = "$desired" ] || {
    echo "SEKMET_IDENTITY=FAIL reason=machine-client-role-readback user=$username client=$client_id" >&2
    exit 1
  }
}
reconcile_eip_pacs_machine_projection() {
  local principal_id client_id service_client username enabled_by grant source_client claim extra
  local eip_uuid service_user_id mapper_id realm_roles groups
  IFS='|' read -r principal_id client_id service_client username enabled_by grant source_client claim extra \
    <<<"$SEKMET_IAM_MACHINE_PROJECTIONS"
  [ -z "${extra:-}" ] \
    && [ "$principal_id" = eip ] \
    && [ "$client_id" = eip ] \
    && [ "$service_client" = eip ] \
    && [ "$username" = service-account-eip ] \
    && [ "$enabled_by" = orthanc ] \
    && [ "$grant" = orthanc.role.radiology-technician ] \
    && [ "$source_client" = sekmet-pacs ] \
    && [ "$claim" = realm_access.roles ] || {
      echo "SEKMET_IDENTITY=FAIL reason=machine-projection-contract-mismatch" >&2
      exit 1
    }
  [ "$(grep -c . <<<"$SEKMET_IAM_MACHINE_PROJECTIONS")" = 1 ] || {
    echo "SEKMET_IDENTITY=FAIL reason=machine-projection-count" >&2
    exit 1
  }

  eip_uuid="$(client_uuid sekmet "$client_id")"
  [ -n "$eip_uuid" ] || {
    echo "SEKMET_IDENTITY=FAIL reason=machine-client-absent client=$client_id" >&2
    exit 1
  }
  service_user_id="$(service_account_user_id "$username" "$eip_uuid")"
  groups="$(kcadm get "users/$service_user_id/groups" -r sekmet --fields id,path)"
  ! grep -q '"id"' <<<"$groups" || {
    echo "SEKMET_IDENTITY=FAIL reason=machine-service-account-has-human-groups user=$username" >&2
    exit 1
  }

  if [ "$ENABLE_ORTHANC" = true ]; then
    [ -n "${pacs_uuid:-}" ] || {
      echo "SEKMET_IDENTITY=FAIL reason=machine-role-client-absent client=$source_client" >&2
      exit 1
    }
    replace_direct_client_roles "$username" "$source_client" 'Radiology Technician'
    reconcile_pacs_roles_mapper "$eip_uuid"
    # A second pass is the exact mapper readback for the create/update path.
    reconcile_pacs_roles_mapper "$eip_uuid"
    reconcile_pacs_audience_mapper "$eip_uuid"
    # A second pass is the exact audience mapper readback for the create/update path.
    reconcile_pacs_audience_mapper "$eip_uuid"
  else
    [ -z "${pacs_uuid:-}" ] || replace_direct_client_roles "$username" "$source_client" ''
    mapper_id="$(pacs_roles_mapper_id sekmet "$eip_uuid")"
    if [ -n "$mapper_id" ]; then
      kcadm delete "clients/$eip_uuid/protocol-mappers/models/$mapper_id" -r sekmet >/dev/null
      changed=true
    fi
    [ -z "$(pacs_roles_mapper_id sekmet "$eip_uuid")" ] || {
      echo "SEKMET_IDENTITY=FAIL reason=machine-pacs-mapper-retained client=$client_id" >&2
      exit 1
    }
    mapper_id="$(pacs_audience_mapper_id sekmet "$eip_uuid")"
    if [ -n "$mapper_id" ]; then
      kcadm delete "clients/$eip_uuid/protocol-mappers/models/$mapper_id" -r sekmet >/dev/null
      changed=true
    fi
    [ -z "$(pacs_audience_mapper_id sekmet "$eip_uuid")" ] || {
      echo "SEKMET_IDENTITY=FAIL reason=machine-pacs-audience-retained client=$client_id" >&2
      exit 1
    }
  fi

  realm_roles="$(kcadm get-roles -r sekmet --uusername "$username" | json_names | sort)"
  ! grep -Eq '^(Admin|Hospital Administrator|Radiology Technician)$' <<<"$realm_roles" || {
    echo "SEKMET_IDENTITY=FAIL reason=machine-realm-role-alias user=$username" >&2
    exit 1
  }
}
reconcile_builtin_client_roles_mapper() {
  local scope_id mapper_id mapper_json compact config
  scope_id="$(required_named_id client-scopes roles client-scope)"
  mapper_id="$(required_named_id "client-scopes/$scope_id/protocol-mappers/models" 'client roles' client-scope-mapper)"
  config='{"user.attribute":"foo","access.token.claim":"true","claim.name":"resource_access.${client_id}.roles","jsonType.label":"String","multivalued":"true"}'
  mapper_json="$(kcadm get "client-scopes/$scope_id/protocol-mappers/models/$mapper_id" -r sekmet)"
  compact="$(tr -d '[:space:]' <<<"$mapper_json")"

  if grep -Fq '"name":"clientroles"' <<<"$compact" \
      && grep -Fq '"protocol":"openid-connect"' <<<"$compact" \
      && grep -Fq '"protocolMapper":"oidc-usermodel-client-role-mapper"' <<<"$compact" \
      && grep -Fq '"user.attribute":"foo"' <<<"$compact" \
      && grep -Fq '"access.token.claim":"true"' <<<"$compact" \
      && grep -Fq '"claim.name":"resource_access.${client_id}.roles"' <<<"$compact" \
      && grep -Fq '"jsonType.label":"String"' <<<"$compact" \
      && grep -Fq '"multivalued":"true"' <<<"$compact"; then
    return
  fi

  kcadm update "client-scopes/$scope_id/protocol-mappers/models/$mapper_id" -r sekmet \
    -s 'name=client roles' -s protocol=openid-connect \
    -s protocolMapper=oidc-usermodel-client-role-mapper \
    -s consentRequired=false -s "config=$config" >/dev/null
  changed=true
}

write_authority_client() {
  local path="$1"
  umask 077
  cat >"$path" <<JSON
{
  "id": "$SEKMET_AUTHORITY_CLIENT_UUID",
  "clientId": "sekmet-authority",
  "name": "SEKMET Authority",
  "description": "Hospital IT organizational access portal",
  "rootUrl": "$SEKMET_PORTAL_URL",
  "adminUrl": "$SEKMET_PORTAL_URL",
  "baseUrl": "$SEKMET_PORTAL_URL/authority/",
  "enabled": true,
  "clientAuthenticatorType": "client-secret",
  "secret": "$SEKMET_AUTHORITY_CLIENT_SECRET",
  "redirectUris": ["$SEKMET_PORTAL_URL/authority/oauth/callback"],
  "webOrigins": [],
  "bearerOnly": false,
  "consentRequired": false,
  "standardFlowEnabled": true,
  "implicitFlowEnabled": false,
  "directAccessGrantsEnabled": false,
  "serviceAccountsEnabled": true,
  "publicClient": false,
  "frontchannelLogout": false,
  "protocol": "openid-connect",
  "attributes": {
    "oauth2.device.authorization.grant.enabled": "false",
    "backchannel.logout.revoke.offline.tokens": "true",
    "use.refresh.tokens": "false",
    "client_credentials.use_refresh_token": "false",
    "backchannel.logout.session.required": "true",
    "post.logout.redirect.uris": "$SEKMET_PORTAL_URL/login"
  },
  "fullScopeAllowed": false,
  "defaultClientScopes": ["web-origins", "acr", "roles", "profile", "basic", "email"],
  "optionalClientScopes": []
}
JSON
}

reconcile_authority_client() {
  local uuid payload="$tmp_home/sekmet-authority-client.json"
  uuid="$(client_uuid sekmet sekmet-authority)"
  write_authority_client "$payload"
  if [ -z "$uuid" ]; then
    kcadm create clients -r sekmet -f "$payload" >/dev/null
    uuid="$(client_uuid sekmet sekmet-authority)"
    changed=true
  fi
  [ "$uuid" = "$SEKMET_AUTHORITY_CLIENT_UUID" ] || {
    echo "SEKMET_IDENTITY=FAIL reason=client-id-mismatch client=sekmet-authority" >&2
    exit 1
  }
  kcadm update "clients/$uuid" -r sekmet -f "$payload" >/dev/null
  # Keycloak applies defaultClientScopes only when a client is created, so a
  # retained client receives the basic scope, which carries the sub claim the
  # portal identifies its user by, through the native assignment (D220).
  local basic_id
  basic_id="$(required_named_id client-scopes basic client-scope)"
  if ! kcadm get "clients/$uuid/default-client-scopes" -r sekmet | grep -Eq "\"id\"[[:space:]]*:[[:space:]]*\"$basic_id\""; then
    kcadm update "clients/$uuid/default-client-scopes/$basic_id" -r sekmet >/dev/null
    changed=true
    kcadm get "clients/$uuid/default-client-scopes" -r sekmet | grep -Eq "\"id\"[[:space:]]*:[[:space:]]*\"$basic_id\"" || {
      echo "SEKMET_IDENTITY=FAIL reason=authority-client-basic-scope-readback client=sekmet-authority" >&2
      exit 1
    }
  fi
  ensure_client_role "$uuid" 'Authority Clerk'
  ensure_client_role "$uuid" 'Authority Administrator'
}

# The external FHIR partner identity (HIS-0031 D3). Keycloak generates and owns
# its secret, and rotation and revocation are performed on the live client, so
# this creates the client when absent and converges only its shape: it never
# supplies a secret and never changes enabled after creation.
partner_client_uuid=cfc70890-04ab-4f75-aec3-8b9ef376f1b5
reconcile_partner_client() {
  local uuid shape setting service_user_id groups
  uuid="$(client_uuid sekmet sekmet-partner)"
  if [ -z "$uuid" ]; then
    kcadm create clients -r sekmet \
      -s id=$partner_client_uuid -s clientId=sekmet-partner -s enabled=true \
      -s protocol=openid-connect -s clientAuthenticatorType=client-secret \
      -s publicClient=false -s serviceAccountsEnabled=true >/dev/null
    uuid="$(client_uuid sekmet sekmet-partner)"
  fi
  [ "$uuid" = "$partner_client_uuid" ] || {
    echo "SEKMET_IDENTITY=FAIL reason=client-id-mismatch client=sekmet-partner" >&2
    exit 1
  }
  kcadm update "clients/$uuid" -r sekmet \
    -s 'name=SEKMET FHIR partner' \
    -s 'description=External FHIR R4 verifier, read-only (HIS-0031)' \
    -s publicClient=false -s bearerOnly=false -s clientAuthenticatorType=client-secret \
    -s serviceAccountsEnabled=true -s standardFlowEnabled=false \
    -s implicitFlowEnabled=false -s directAccessGrantsEnabled=false \
    -s fullScopeAllowed=false -s 'redirectUris=[]' -s 'webOrigins=[]' \
    -s 'attributes."client_credentials.use_refresh_token"=false' \
    -s 'attributes."oauth2.device.authorization.grant.enabled"=false' \
    -s 'attributes."oidc.ciba.grant.enabled"=false' >/dev/null
  shape="$(kcadm get "clients/$uuid" -r sekmet \
    --fields publicClient,bearerOnly,serviceAccountsEnabled,standardFlowEnabled,implicitFlowEnabled,directAccessGrantsEnabled,fullScopeAllowed,redirectUris,webOrigins)"
  for setting in publicClient:false bearerOnly:false serviceAccountsEnabled:true \
      standardFlowEnabled:false implicitFlowEnabled:false directAccessGrantsEnabled:false \
      fullScopeAllowed:false 'redirectUris:\[[[:space:]]*\]' 'webOrigins:\[[[:space:]]*\]'; do
    grep -Eq "\"${setting%%:*}\"[[:space:]]*:[[:space:]]*${setting#*:}" <<<"$shape" || {
      echo "SEKMET_IDENTITY=FAIL reason=partner-client-shape-readback field=${setting%%:*}" >&2
      exit 1
    }
  done
  service_user_id="$(service_account_user_id service-account-sekmet-partner "$uuid")"
  groups="$(kcadm get "users/$service_user_id/groups" -r sekmet --fields id,path)"
  ! grep -q '"id"' <<<"$groups" || {
    echo "SEKMET_IDENTITY=FAIL reason=machine-service-account-has-human-groups user=service-account-sekmet-partner" >&2
    exit 1
  }
}

has_old=false
has_new=false
realm_exists ozone && has_old=true
realm_exists sekmet && has_new=true
if $has_old && $has_new; then
  echo "SEKMET_IDENTITY=FAIL reason=conflicting-realms realms=ozone,sekmet" >&2
  exit 1
fi
if ! $has_old && ! $has_new; then
  echo "SEKMET_IDENTITY=FAIL reason=realm-absent expected=sekmet" >&2
  exit 1
fi

source_realm=sekmet
$has_old && source_realm=ozone
realm_before="$(kcadm get "realms/$source_realm" --fields id,realm | json_id)"
users_before="$(kcadm get users/count -r "$source_realm" | tr -d '[:space:]')"
roles_before="$(kcadm get roles -r "$source_realm" --fields id,name | grep -c '"id"' || true)"
[ -n "$realm_before" ] && [ -n "$users_before" ] || {
  echo "SEKMET_IDENTITY=FAIL reason=baseline-unreadable" >&2
  exit 1
}

changed=false
if $has_old; then
  kcadm update realms/ozone -s realm=sekmet >/dev/null
  realm_exists sekmet || {
    echo "SEKMET_IDENTITY=FAIL reason=realm-rename-not-visible" >&2
    exit 1
  }
  changed=true
fi

realm_after="$(kcadm get realms/sekmet --fields id,realm | json_id)"
users_after="$(kcadm get users/count -r sekmet | tr -d '[:space:]')"
roles_after="$(kcadm get roles -r sekmet --fields id,name | grep -c '"id"' || true)"
[ "$realm_after" = "$realm_before" ] || {
  echo "SEKMET_IDENTITY=FAIL reason=realm-id-changed" >&2
  exit 1
}
[ "$users_after" = "$users_before" ] || {
  echo "SEKMET_IDENTITY=FAIL reason=user-count-changed before=$users_before after=$users_after" >&2
  exit 1
}
[ "$roles_after" = "$roles_before" ] || {
  echo "SEKMET_IDENTITY=FAIL reason=realm-role-count-changed before=$roles_before after=$roles_after" >&2
  exit 1
}

if role_exists sekmet default-roles-ozone; then
  role_exists sekmet default-roles-sekmet && {
    echo "SEKMET_IDENTITY=FAIL reason=conflicting-default-roles" >&2
    exit 1
  }
  kcadm update roles/default-roles-ozone -r sekmet -s name=default-roles-sekmet >/dev/null
  changed=true
fi
role_exists sekmet default-roles-sekmet || {
  echo "SEKMET_IDENTITY=FAIL reason=canonical-default-role-absent" >&2
  exit 1
}

kcadm update realms/sekmet \
  -s 'displayName=SEKMET' \
  -s 'displayNameHtml=<div class="kc-logo-text"><span>SEKMET</span></div>' \
  -s loginTheme=sekmet -s accountTheme=sekmet -s adminTheme=sekmet >/dev/null

reconcile_builtin_client_roles_mapper
reconcile_user_profile

portal_url="${SEKMET_PORTAL_URL:-https://sekmet.example.org}"
odoo_url="${ODOO_PUBLIC_URL:-https://sekmet-erp.example.org}"
senaite_url="${SENAITE_PUBLIC_URL:-https://sekmet-lims.example.org}"
superset_url="${SUPERSET_PUBLIC_URL:-https://sekmet-analytics.example.org}"
pacs_url="${ORTHANC_PUBLIC_URL:-https://sekmet-pacs.example.org}"
pacs_accepted_url="${ORTHANC_ACCEPTED_PUBLIC_URL:-}"

while IFS='|' read -r old_id new_id; do
  old_uuid="$(client_uuid sekmet "$old_id")"
  new_uuid="$(client_uuid sekmet "$new_id")"
  if [ -n "$old_uuid" ] && [ -n "$new_uuid" ]; then
    echo "SEKMET_IDENTITY=FAIL reason=conflicting-clients clients=$old_id,$new_id" >&2
    exit 1
  fi
  uuid="$new_uuid"
  if [ -n "$old_uuid" ]; then
    uuid="$old_uuid"
    roles_for_client_before="$(role_count sekmet "$uuid")"
    kcadm update "clients/$uuid" -r sekmet -s "clientId=$new_id" >/dev/null
    [ "$(client_uuid sekmet "$new_id")" = "$uuid" ] || {
      echo "SEKMET_IDENTITY=FAIL reason=client-rename-failed client=$new_id" >&2
      exit 1
    }
    [ "$(role_count sekmet "$uuid")" = "$roles_for_client_before" ] || {
      echo "SEKMET_IDENTITY=FAIL reason=client-role-count-changed client=$new_id" >&2
      exit 1
    }
    changed=true
  fi
  [ -n "$uuid" ] || {
    echo "SEKMET_IDENTITY=FAIL reason=client-absent client=$new_id" >&2
    exit 1
  }

  # Realm import skips an existing retained realm, so values rendered into the
  # current JSON cannot repair a client that was created disabled by an older
  # topology. Reconciliation owns live convergence as well as canonical names.
  kcadm update "clients/$uuid" -r sekmet -s enabled=true >/dev/null

  case "$new_id" in
    sekmet-clinical)
      kcadm update "clients/$uuid" -r sekmet \
        -s 'name=SEKMET' -s 'description=SEKMET clinical system' \
        -s "rootUrl=$portal_url" -s "adminUrl=$portal_url" -s "baseUrl=$portal_url" \
        -s "redirectUris=[\"$portal_url/login/callback\"]" \
        -s "webOrigins=[\"$portal_url\"]" >/dev/null
      reconcile_logout_contract "$uuid" "$portal_url/logout" "$portal_url/login"
      ensure_client_role "$uuid" 'System Developer'
      ensure_client_role "$uuid" 'Hospital Administrator'
      reconcile_client_roles_mapper "$uuid" sekmet-clinical
      reconcile_user_attribute_mapper "$uuid" 'provider role uuid' provider_role_uuid false
      reconcile_user_attribute_mapper "$uuid" 'primary speciality' primary_speciality false
      reconcile_user_attribute_mapper "$uuid" 'additional specialities' additional_specialities true
      ;;
    sekmet-erp)
      kcadm update "clients/$uuid" -r sekmet \
        -s 'name=SEKMET ERP' -s 'description=SEKMET enterprise resource planning' \
        -s "rootUrl=$odoo_url" -s "adminUrl=$odoo_url" -s "baseUrl=$odoo_url" \
        -s "redirectUris=[\"$odoo_url/*\"]" -s "webOrigins=[\"$odoo_url\"]" >/dev/null
      reconcile_logout_contract "$uuid" "$odoo_url/web/session/logout" "$odoo_url/web/login"
      reconcile_workplace_mapper "$uuid"
      while IFS= read -r role; do
        ensure_client_role "$uuid" "$role"
      done <<'ODOO_ROLES'
Administration / Settings
Sales / Administrator
Inventory / Administrator
Invoicing / Billing
Invoicing / Billing Administrator
Purchase / Administrator
Employees / Administrator
Attendances / Administrator
Expenses / Administrator
Recruitment / Administrator
Time Off / Administrator
Maintenance / Equipment Manager
Manufacturing / Administrator
Point of Sale / Administrator
Dashboard / Admin
Bank / Validate bank account
Extra Rights / Contact Creation
ODOO_ROLES
      ;;
    sekmet-laboratory)
      kcadm update "clients/$uuid" -r sekmet \
        -s 'name=SEKMET Laboratory' -s 'description=SEKMET laboratory system' \
        -s "rootUrl=$senaite_url/senaite" -s "adminUrl=$senaite_url/senaite" \
        -s "baseUrl=$senaite_url/senaite" \
        -s "redirectUris=[\"$senaite_url/senaite/oidc/callback\",\"$senaite_url/*\"]" \
        -s "webOrigins=[\"$senaite_url\"]" >/dev/null
      reconcile_logout_contract "$uuid" "$senaite_url/logout" "$senaite_url"
      ensure_client_role "$uuid" Manager
      reconcile_client_roles_mapper "$uuid" sekmet-laboratory
      ;;
    sekmet-analytics)
      kcadm update "clients/$uuid" -r sekmet \
        -s 'name=SEKMET Analytics' -s 'description=SEKMET analytics system' \
        -s "rootUrl=$superset_url" -s "adminUrl=$superset_url" -s "baseUrl=$superset_url" \
        -s "redirectUris=[\"$superset_url/*\"]" -s "webOrigins=[\"$superset_url\"]" >/dev/null
      reconcile_logout_contract "$uuid" "$superset_url/logout" "$superset_url"
      ensure_client_role "$uuid" Admin
      ensure_client_role "$uuid" 'Hospital Administrator'
      reconcile_client_roles_mapper "$uuid" sekmet-analytics
      ;;
  esac
  ensure_projected_client_roles "$uuid" "$new_id"
done <<'CLIENTS'
openmrs|sekmet-clinical
odoo|sekmet-erp
senaite|sekmet-laboratory
superset|sekmet-analytics
CLIENTS

reconcile_authority_client
reconcile_partner_client

pacs_uuid="$(client_uuid sekmet sekmet-pacs)"
identity_clients=sekmet-clinical,sekmet-erp,sekmet-laboratory,sekmet-analytics,sekmet-authority
if [ "$ENABLE_ORTHANC" = true ]; then
  if [ -z "$pacs_uuid" ]; then
    kcadm create clients -r sekmet \
      -s id=302a7d71-89b1-5322-b577-c8b5ab5bdebe \
      -s clientId=sekmet-pacs -s name='SEKMET PACS' \
      -s description='SEKMET radiology viewer' -s enabled=true \
      -s publicClient=true -s standardFlowEnabled=true \
      -s directAccessGrantsEnabled=false -s protocol=openid-connect >/dev/null
    pacs_uuid="$(client_uuid sekmet sekmet-pacs)"
    changed=true
  fi
  [ -n "$pacs_uuid" ] || {
    echo "SEKMET_IDENTITY=FAIL reason=client-absent client=sekmet-pacs" >&2
    exit 1
  }
  pacs_redirect_uris="[\"$pacs_url/*\"]"
  pacs_web_origins="[\"$pacs_url\"]"
  if [ -n "$pacs_accepted_url" ] && [ "$pacs_accepted_url" != "$pacs_url" ]; then
    pacs_redirect_uris="[\"$pacs_url/*\",\"$pacs_accepted_url/*\"]"
    pacs_web_origins="[\"$pacs_url\",\"$pacs_accepted_url\"]"
  fi
  kcadm update "clients/$pacs_uuid" -r sekmet \
    -s enabled=true -s publicClient=true -s standardFlowEnabled=true \
    -s directAccessGrantsEnabled=false \
    -s 'name=SEKMET PACS' -s 'description=SEKMET radiology viewer' \
    -s "rootUrl=$pacs_url" -s "adminUrl=$pacs_url" -s "baseUrl=$pacs_url" \
    -s "redirectUris=$pacs_redirect_uris" -s "webOrigins=$pacs_web_origins" >/dev/null
  ensure_client_role "$pacs_uuid" Admin
  ensure_client_role "$pacs_uuid" 'Hospital Administrator'
  ensure_projected_client_roles "$pacs_uuid" sekmet-pacs
  reconcile_pacs_roles_mapper "$pacs_uuid"
  identity_clients="$identity_clients,sekmet-pacs"
elif [ -n "$pacs_uuid" ]; then
  # Keep the canonical native role catalogue complete during the short RC3
  # transition in which the client can still be disabled. This allows the
  # Authority collection reconciler to project the approved roles without
  # granting application access or creating a second activation boundary.
  ensure_projected_client_roles "$pacs_uuid" sekmet-pacs
  pacs_json="$(kcadm get "clients/$pacs_uuid" -r sekmet --fields enabled)"
  if grep -Eq '"enabled"[[:space:]]*:[[:space:]]*true' <<<"$pacs_json"; then
    changed=true
  fi
  kcadm update "clients/$pacs_uuid" -r sekmet -s enabled=false >/dev/null
fi

reconcile_eip_pacs_machine_projection

if $changed; then
  kcadm create logout-all -r sekmet >/dev/null
fi

echo "SEKMET_IDENTITY=PASS realm=sekmet clients=$identity_clients machine_principal=eip machine_pacs=$ENABLE_ORTHANC pacs_enabled=$ENABLE_ORTHANC migrated=$changed users=$users_after partner_client=sekmet-partner"
KEYCLOAK_SCRIPT
