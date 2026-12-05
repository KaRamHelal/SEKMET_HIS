#!/usr/bin/env bash
set -euo pipefail
trap 'status=$?; printf "SEKMET_IDENTITY_RECONCILER_TEST=FAIL line=%s status=%s\n" "$LINENO" "$status" >&2' ERR

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
tmp="$(mktemp -d /tmp/srx-test-sekmet-identity.XXXXXX)"
cleanup() { find "$tmp" -xdev -depth -delete; }
trap cleanup EXIT

cat >"$tmp/kcadm" <<'MOCK_KCADM'
#!/usr/bin/env bash
set -euo pipefail
command="${1:-}"
shift || true
state="${MOCK_STATE_DIR:?}"
mode="$(<"$state/mode")"
printf '%s %s\n' "$command" "$*" >>"$state/kcadm-calls"
renamed=false
[ -f "$state/realm-renamed" ] && renamed=true

client_target() {
  case "$1" in
    uuid-clinical) echo sekmet-clinical ;;
    uuid-erp) echo sekmet-erp ;;
    uuid-laboratory) echo sekmet-laboratory ;;
    uuid-analytics) echo sekmet-analytics ;;
    uuid-authority) echo sekmet-authority ;;
    uuid-pacs) echo sekmet-pacs ;;
    uuid-eip) echo eip ;;
    cfc70890-04ab-4f75-aec3-8b9ef376f1b5) echo sekmet-partner ;;
    *) return 1 ;;
  esac
}
client_old() {
  case "$1" in
    uuid-clinical) echo openmrs ;;
    uuid-erp) echo odoo ;;
    uuid-laboratory) echo senaite ;;
    uuid-analytics) echo superset ;;
    uuid-authority) echo __none__ ;;
    uuid-pacs) echo __none__ ;;
    uuid-eip) echo eip ;;
    *) return 1 ;;
  esac
}
client_uuid() {
  case "$1" in
    openmrs|sekmet-clinical) echo uuid-clinical ;;
    odoo|sekmet-erp) echo uuid-erp ;;
    senaite|sekmet-laboratory) echo uuid-laboratory ;;
    superset|sekmet-analytics) echo uuid-analytics ;;
    sekmet-authority) echo uuid-authority ;;
    sekmet-pacs) echo uuid-pacs ;;
    eip) echo uuid-eip ;;
    *) return 1 ;;
  esac
}

case "$command" in
  config) exit 0 ;;
  get)
    resource="${1:-}"
    shift || true
    case "$resource" in
      realms/ozone)
        if [ "$mode" = both ] || { [ "$mode" = old ] && ! $renamed; }; then
          printf '{ "id": "realm-id", "realm": "ozone" }\n'
        else
          exit 1
        fi
        ;;
      realms/sekmet)
        if [ "$mode" = new ] || [ "$mode" = both ] || $renamed; then
          printf '{ "id": "realm-id", "realm": "sekmet" }\n'
        else
          exit 1
        fi
        ;;
      users/count) printf '1\n' ;;
      users/profile)
        if [ -f "$state/user-profile-updated" ]; then
          printf '{ "attributes": [], "unmanagedAttributePolicy": "ADMIN_EDIT" }\n'
        else
          printf '{ "attributes": [], "unmanagedAttributePolicy": "ENABLED" }\n'
        fi
        ;;
      users)
        # Keycloak 26.4.5 omits serviceAccountClientId from this user
        # representation. Client ownership is exposed by the native endpoint
        # below instead.
        printf '[ { "id": "uuid-service-account-eip", "username": "service-account-eip" } ]\n'
        ;;
      users/uuid-service-account-eip/groups) printf '[]\n' ;;
      roles) printf '[ { "id": "role-1" }, { "id": "role-2" } ]\n' ;;
      roles/default-roles-ozone)
        if { [ "$mode" = old ] || $renamed; } && [ ! -f "$state/role-renamed" ]; then
          printf '{ "id": "default-role-id" }\n'
        else
          exit 1
        fi
        ;;
      roles/default-roles-sekmet)
        if [ "$mode" = new ] || [ -f "$state/role-renamed" ]; then
          printf '{ "id": "default-role-id" }\n'
        else
          exit 1
        fi
        ;;
      client-scopes)
        printf '[ { "id": "uuid-roles", "name": "roles" }, { "id": "uuid-basic", "name": "basic" } ]\n'
        ;;
      clients/uuid-authority/default-client-scopes)
        if { [ "$mode" = new ] || [ -f "$state/authority-basic-scope" ]; } \
            && [ "${MOCK_DROP_AUTHORITY_BASIC_SCOPE:-}" != 1 ]; then
          printf '[ { "id": "uuid-profile", "name": "profile" }, { "id": "uuid-basic", "name": "basic" } ]\n'
        else
          printf '[ { "id": "uuid-profile", "name": "profile" } ]\n'
        fi
        ;;
      client-scopes/uuid-roles/protocol-mappers/models)
        printf '[ { "id": "mapper-builtin-client-roles", "name": "client roles" } ]\n'
        ;;
      client-scopes/uuid-roles/protocol-mappers/models/mapper-builtin-client-roles)
        if [ "$mode" = new ] || [ -f "$state/builtin-client-roles-updated" ]; then
          printf '{ "id": "mapper-builtin-client-roles", "name": "client roles", "protocol": "openid-connect", "protocolMapper": "oidc-usermodel-client-role-mapper", "config": { "user.attribute": "foo", "access.token.claim": "true", "claim.name": "resource_access.${client_id}.roles", "jsonType.label": "String", "multivalued": "true" } }\n'
        else
          printf '{ "id": "mapper-builtin-client-roles", "name": "client roles", "protocol": "openid-connect", "protocolMapper": "oidc-usermodel-client-role-mapper", "config": { "user.attribute": "foo", "access.token.claim": "true", "claim.name": "resource_access..roles", "jsonType.label": "String", "multivalued": "true" } }\n'
        fi
        ;;
      clients)
        query=""
        while [ "$#" -gt 0 ]; do
          if [ "$1" = -q ]; then shift; query="${1#clientId=}"; break; fi
          shift
        done
        if [ "$query" = sekmet-partner ]; then
          if [ -f "$state/client-sekmet-partner" ]; then
            printf '[ { "id": "cfc70890-04ab-4f75-aec3-8b9ef376f1b5", "clientId": "sekmet-partner" } ]\n'
          else
            printf '[]\n'
          fi
          exit 0
        fi
        uuid="$(client_uuid "$query")" || { printf '[]\n'; exit 0; }
        target="$(client_target "$uuid")"
        old="$(client_old "$uuid")"
        if [ "$query" = eip ]; then
          printf '[ { "id": "uuid-eip", "clientId": "eip" } ]\n'
        elif [ "$query" = "$target" ] && { [ "$mode" = new ] || [ -f "$state/client-$target" ]; }; then
          printf '[ { "id": "%s", "clientId": "%s" } ]\n' "$uuid" "$target"
        elif [ "$query" = "$old" ] && [ "$mode" != new ] && [ ! -f "$state/client-$target" ]; then
          printf '[ { "id": "%s", "clientId": "%s" } ]\n' "$uuid" "$old"
        else
          printf '[]\n'
        fi
        ;;
      clients/uuid-authority/roles)
        printf '['
        separator=''
        if [ "$mode" = new ] || [ -f "$state/authority-role-clerk" ]; then
          printf ' { "id": "role-authority-clerk", "name": "Authority Clerk" }'
          separator=,
        fi
        if [ "$mode" = new ] || [ -f "$state/authority-role-administrator" ]; then
          printf '%s { "id": "role-authority-administrator", "name": "Authority Administrator" }' "$separator"
        fi
        printf ' ]\n'
        ;;
      clients/*/roles)
        cat <<'CLIENT_ROLES'
[ { "id": "client-role-id", "name": "System Developer" },
  { "name": "Hospital Administrator" },
  { "name": "Administration / Settings" },
  { "name": "Sales / Administrator" },
  { "name": "Inventory / Administrator" },
  { "name": "Invoicing / Billing Administrator" },
  { "name": "Purchase / Administrator" },
  { "name": "Employees / Administrator" },
  { "name": "Attendances / Administrator" },
  { "name": "Expenses / Administrator" },
  { "name": "Recruitment / Administrator" },
  { "name": "Time Off / Administrator" },
  { "name": "Maintenance / Equipment Manager" },
  { "name": "Manufacturing / Administrator" },
  { "name": "Point of Sale / Administrator" },
  { "name": "Dashboard / Admin" },
  { "name": "Bank / Validate bank account" },
  { "name": "Extra Rights / Contact Creation" },
  { "name": "Manager" }, { "name": "Admin" } ]
CLIENT_ROLES
        uuid="${resource#clients/}"
        uuid="${uuid%/roles}"
        if [ -f "$state/created-roles-$uuid" ]; then
          while IFS= read -r role; do
            printf '{ "name": "%s" }\n' "$role"
          done <"$state/created-roles-$uuid"
        fi
        ;;
      clients/*/roles/*) printf '{ "id": "client-role-id" }\n' ;;
      clients/uuid-clinical/protocol-mappers/models)
        printf '[ { "id": "mapper-clinical-roles", "name": "client roles" }, { "id": "mapper-provider-role", "name": "provider role uuid" }'
        [ ! -f "$state/mapper-primary-created" ] || printf ', { "id": "mapper-primary", "name": "primary speciality" }'
        [ ! -f "$state/mapper-additional-created" ] || printf ', { "id": "mapper-additional", "name": "additional specialities" }'
        printf ' ]\n'
        ;;
      clients/uuid-clinical/protocol-mappers/models/mapper-clinical-roles)
        printf '{ "id": "mapper-clinical-roles", "name": "client roles", "protocol": "openid-connect", "protocolMapper": "oidc-usermodel-client-role-mapper", "config": { "claim.name": "roles", "introspection.token.claim": "true", "userinfo.token.claim": "true", "id.token.claim": "true", "access.token.claim": "true", "usermodel.clientRoleMapping.clientId": "sekmet-clinical" } }\n'
        ;;
      clients/uuid-clinical/protocol-mappers/models/mapper-provider-role)
        printf '{ "id": "mapper-provider-role", "name": "provider role uuid", "protocol": "openid-connect", "protocolMapper": "oidc-usermodel-attribute-mapper", "config": { "user.attribute": "provider_role_uuid", "claim.name": "provider_role_uuid", "multivalued": "false", "userinfo.token.claim": "true", "id.token.claim": "true", "access.token.claim": "true" } }\n'
        ;;
      clients/uuid-clinical/protocol-mappers/models/mapper-primary)
        printf '{ "id": "mapper-primary", "name": "primary speciality", "protocol": "openid-connect", "protocolMapper": "oidc-usermodel-attribute-mapper", "config": { "user.attribute": "primary_speciality", "claim.name": "primary_speciality", "multivalued": "false", "userinfo.token.claim": "true", "id.token.claim": "true", "access.token.claim": "true" } }\n'
        ;;
      clients/uuid-clinical/protocol-mappers/models/mapper-additional)
        printf '{ "id": "mapper-additional", "name": "additional specialities", "protocol": "openid-connect", "protocolMapper": "oidc-usermodel-attribute-mapper", "config": { "user.attribute": "additional_specialities", "claim.name": "additional_specialities", "multivalued": "true", "userinfo.token.claim": "true", "id.token.claim": "true", "access.token.claim": "true" } }\n'
        ;;
      clients/uuid-erp/protocol-mappers/models)
        if [ "$mode" = new ] || [ -f "$state/workplace-mapper-created" ] || [ -f "$state/workplace-mapper-stale" ]; then
          printf '[ { "id": "mapper-workplace", "name": "sekmet.workplace" } ]\n'
        else
          printf '[]\n'
        fi
        ;;
      clients/uuid-erp/protocol-mappers/models/mapper-workplace)
        if { [ "$mode" = new ] || [ -f "$state/workplace-mapper-created" ] || [ -f "$state/workplace-mapper-updated" ]; } \
            && { [ ! -f "$state/workplace-mapper-stale" ] || [ -f "$state/workplace-mapper-updated" ]; } \
            && [ "${MOCK_DROP_WORKPLACE_READBACK:-}" != 1 ]; then
          printf '{ "id": "mapper-workplace", "name": "sekmet.workplace", "protocol": "openid-connect", "protocolMapper": "oidc-usermodel-attribute-mapper", "consentRequired": false, "config": { "user.attribute": "sekmet.workplace", "claim.name": "sekmet.workplace", "jsonType.label": "String", "id.token.claim": "true", "access.token.claim": "true", "userinfo.token.claim": "true" } }\n'
        else
          printf '{ "id": "mapper-workplace", "name": "sekmet.workplace", "protocol": "openid-connect", "protocolMapper": "oidc-usermodel-attribute-mapper", "consentRequired": true, "config": { "user.attribute": "old.workplace", "claim.name": "old.workplace", "jsonType.label": "String", "id.token.claim": "false", "access.token.claim": "false", "userinfo.token.claim": "false" } }\n'
        fi
        ;;
      clients/uuid-laboratory/protocol-mappers/models)
        printf '[ { "id": "mapper-lab-roles", "name": "client roles" } ]\n'
        ;;
      clients/uuid-laboratory/protocol-mappers/models/mapper-lab-roles)
        printf '{ "id": "mapper-lab-roles", "name": "client roles", "protocol": "openid-connect", "protocolMapper": "oidc-usermodel-client-role-mapper", "config": { "claim.name": "roles", "introspection.token.claim": "true", "userinfo.token.claim": "true", "id.token.claim": "true", "access.token.claim": "true", "usermodel.clientRoleMapping.clientId": "sekmet-laboratory" } }\n'
        ;;
      clients/uuid-analytics/protocol-mappers/models)
        printf '[ { "id": "mapper-roles", "name": "client roles" } ]\n'
        ;;
      clients/uuid-analytics/protocol-mappers/models/mapper-roles)
        if [ "$mode" = new ] || [ -f "$state/mapper-updated" ]; then
          printf '{ "id": "mapper-roles", "name": "client roles", "protocol": "openid-connect", "protocolMapper": "oidc-usermodel-client-role-mapper", "config": { "claim.name": "roles", "introspection.token.claim": "true", "userinfo.token.claim": "true", "id.token.claim": "true", "access.token.claim": "true", "usermodel.clientRoleMapping.clientId": "sekmet-analytics" } }\n'
        else
          printf '{ "id": "mapper-roles", "name": "client roles", "protocol": "openid-connect", "protocolMapper": "oidc-usermodel-client-role-mapper", "config": { "claim.name": "roles", "introspection.token.claim": "true", "userinfo.token.claim": "true", "id.token.claim": "true", "access.token.claim": "true", "usermodel.clientRoleMapping.clientId": "superset" } }\n'
        fi
        ;;
      clients/uuid-pacs/protocol-mappers/models)
        if [ "$mode" = new ] || [ -f "$state/mapper-pacs" ]; then
          printf '[ { "id": "mapper-pacs", "name": "PACS roles for authorization service" } ]\n'
        else
          printf '[]\n'
        fi
        ;;
      clients/uuid-pacs/protocol-mappers/models/mapper-pacs)
        printf '{ "id": "mapper-pacs", "name": "PACS roles for authorization service", "protocol": "openid-connect", "protocolMapper": "oidc-usermodel-client-role-mapper", "config": { "claim.name": "realm_access.roles", "access.token.claim": "true", "usermodel.clientRoleMapping.clientId": "sekmet-pacs" } }\n'
        ;;
      clients/uuid-eip/protocol-mappers/models)
        printf '['
        separator=''
        if [ "$mode" = new ] || [ -f "$state/mapper-eip-pacs" ]; then
          printf ' { "id": "mapper-eip-pacs", "name": "PACS roles for authorization service" }'
          separator=,
        fi
        if [ "$mode" = new ] || [ -f "$state/mapper-eip-pacs-audience" ]; then
          printf '%s { "id": "mapper-eip-pacs-audience", "name": "PACS authorization audience" }' "$separator"
        fi
        printf ' ]\n'
        ;;
      clients/uuid-eip/protocol-mappers/models/mapper-eip-pacs)
        printf '{ "id": "mapper-eip-pacs", "name": "PACS roles for authorization service", "protocol": "openid-connect", "protocolMapper": "oidc-usermodel-client-role-mapper", "config": { "claim.name": "realm_access.roles", "access.token.claim": "true", "usermodel.clientRoleMapping.clientId": "sekmet-pacs" } }\n'
        ;;
      clients/uuid-eip/protocol-mappers/models/mapper-eip-pacs-audience)
        printf '{ "id": "mapper-eip-pacs-audience", "name": "PACS authorization audience", "protocol": "openid-connect", "protocolMapper": "oidc-audience-mapper", "config": { "included.client.audience": "account", "introspection.token.claim": "true", "id.token.claim": "false", "access.token.claim": "true" } }\n'
        ;;
      clients/cfc70890-04ab-4f75-aec3-8b9ef376f1b5/service-account-user)
        printf '{ "id": "uuid-service-account-partner", "username": "service-account-sekmet-partner" }\n'
        ;;
      users/uuid-service-account-partner/groups) printf '[]\n' ;;
      clients/cfc70890-04ab-4f75-aec3-8b9ef376f1b5)
        if [ -f "$state/partner-shape" ]; then
          printf '{ "publicClient" : false, "bearerOnly" : false, "serviceAccountsEnabled" : true, "standardFlowEnabled" : false, "implicitFlowEnabled" : false, "directAccessGrantsEnabled" : false, "fullScopeAllowed" : false, "redirectUris" : [ ], "webOrigins" : [ ] }\n'
        else
          printf '{ "publicClient" : false, "bearerOnly" : false, "serviceAccountsEnabled" : true, "standardFlowEnabled" : true, "implicitFlowEnabled" : false, "directAccessGrantsEnabled" : true, "fullScopeAllowed" : true, "redirectUris" : [ "*" ], "webOrigins" : [ ] }\n'
        fi
        ;;
      clients/uuid-eip/service-account-user)
        printf '{ "id": "uuid-service-account-eip", "username": "service-account-eip" }\n'
        ;;
      clients/uuid-clinical|clients/uuid-erp|clients/uuid-laboratory|clients/uuid-analytics)
        uuid="${resource#clients/}"
        target="$(client_target "$uuid")"
        fields=""
        while [ "$#" -gt 0 ]; do
          if [ "$1" = --fields ]; then
            fields="${2:-}"
            break
          fi
          shift
        done
        if [ -f "$state/client-frontchannel-logout-$target" ] && \
            [ -f "$state/client-frontchannel-url-$target" ] && \
            [ -f "$state/client-post-logout-url-$target" ]; then
          # Keycloak's Admin CLI returns an empty object unless nested fields
          # are selected explicitly with the object(*) syntax.
          if [ "$fields" = frontchannelLogout,attributes ]; then
            printf '{ "frontchannelLogout": true, "attributes": {} }\n'
          else
            printf '{ "frontchannelLogout": true, "attributes": { "frontchannel.logout.url": "%s", "post.logout.redirect.uris": "%s" } }\n' \
              "$(<"$state/client-frontchannel-url-$target")" \
              "$(<"$state/client-post-logout-url-$target")"
          fi
        else
          printf '{ "frontchannelLogout": false, "attributes": {} }\n'
        fi
        ;;
      clients/uuid-pacs)
        if [ -f "$state/client-enabled-sekmet-pacs" ]; then
          printf '{ "enabled": true }\n'
        else
          printf '{ "enabled": false }\n'
        fi
        ;;
      *) exit 1 ;;
    esac
    ;;
  update)
    resource="${1:-}"
    shift || true
    case "$resource" in
      realms/ozone) touch "$state/realm-renamed" ;;
      realms/sekmet) true ;;
      users/profile)
        payload="${!#}"
        grep -Fq '"unmanagedAttributePolicy":"ADMIN_EDIT"' "$payload"
        touch "$state/user-profile-updated"
        printf 'updated\n' >>"$state/user-profile-update-count"
        ;;
      roles/default-roles-ozone) touch "$state/role-renamed" ;;
      client-scopes/uuid-roles/protocol-mappers/models/mapper-builtin-client-roles)
        touch "$state/builtin-client-roles-updated"
        printf 'updated\n' >>"$state/builtin-client-roles-update-count"
        ;;
      clients/uuid-analytics/protocol-mappers/models/mapper-roles)
        touch "$state/mapper-updated"
        ;;
      clients/uuid-laboratory/protocol-mappers/models/mapper-lab-roles) true ;;
      clients/uuid-clinical/protocol-mappers/models/mapper-clinical-roles) true ;;
      clients/uuid-clinical/protocol-mappers/models/mapper-provider-role) true ;;
      clients/uuid-clinical/protocol-mappers/models/mapper-primary) true ;;
      clients/uuid-clinical/protocol-mappers/models/mapper-additional) true ;;
      clients/uuid-erp/protocol-mappers/models/mapper-workplace)
        grep -Fxq 'name=sekmet.workplace' <(printf '%s\n' "$@")
        grep -Fxq 'protocol=openid-connect' <(printf '%s\n' "$@")
        grep -Fxq 'protocolMapper=oidc-usermodel-attribute-mapper' <(printf '%s\n' "$@")
        grep -Fxq 'consentRequired=false' <(printf '%s\n' "$@")
        grep -Fxq 'config={"user.attribute":"sekmet.workplace","claim.name":"sekmet.workplace","jsonType.label":"String","id.token.claim":"true","access.token.claim":"true","userinfo.token.claim":"true"}' <(printf '%s\n' "$@")
        touch "$state/workplace-mapper-updated"
        printf 'updated\n' >>"$state/workplace-mapper-update-count"
        ;;
      clients/uuid-pacs/protocol-mappers/models/mapper-pacs) true ;;
      clients/uuid-authority/default-client-scopes/uuid-basic)
        touch "$state/authority-basic-scope"
        printf 'assigned\n' >>"$state/authority-basic-scope-count"
        ;;
      clients/uuid-eip/protocol-mappers/models/mapper-eip-pacs) true ;;
      clients/uuid-eip/protocol-mappers/models/mapper-eip-pacs-audience) true ;;
      clients/*)
        uuid="${resource#clients/}"
        target="$(client_target "$uuid")"
        printf '%s\n' "$@" >>"$state/client-updates-$target"
        if [ "$target" = sekmet-partner ] && [ "${MOCK_DROP_PARTNER_SHAPE:-}" != 1 ] \
            && printf '%s\n' "$@" | grep -Fxq 'directAccessGrantsEnabled=false'; then
          touch "$state/partner-shape"
        fi
        if [ "$target" = sekmet-authority ]; then
          [ "$#" = 4 ] && [ "$1" = -r ] && [ "$2" = sekmet ] && [ "$3" = -f ] || exit 91
          payload="$4"
          grep -Fq '"clientId": "sekmet-authority"' "$payload"
          grep -Fq '"secret": "retainedAuthoritySecret42"' "$payload"
          grep -Fq '"serviceAccountsEnabled": true' "$payload"
          grep -Fq '"directAccessGrantsEnabled": false' "$payload"
          grep -Fq '"defaultClientScopes": ["web-origins", "acr", "roles", "profile", "basic", "email"]' "$payload"
          touch "$state/authority-client-payload-verified"
          touch "$state/client-enabled-sekmet-authority"
        fi
        for arg in "$@"; do
          [ "$arg" = "clientId=$target" ] && touch "$state/client-$target"
          [ "$arg" = "enabled=true" ] && touch "$state/client-enabled-$target"
          [ "$arg" = "enabled=false" ] && rm -f "$state/client-enabled-$target"
          [ "$arg" = "frontchannelLogout=true" ] && touch "$state/client-frontchannel-logout-$target"
          case "$arg" in
            'attributes."frontchannel.logout.url"='*)
              printf '%s\n' "${arg#attributes.\"frontchannel.logout.url\"=}" >"$state/client-frontchannel-url-$target"
              ;;
            'attributes."post.logout.redirect.uris"='*)
              if [ "${MOCK_DROP_LOGOUT_CLIENT:-}" != "$target" ]; then
                printf '%s\n' "${arg#attributes.\"post.logout.redirect.uris\"=}" >"$state/client-post-logout-url-$target"
              fi
              ;;
          esac
        done
        true
        ;;
      *) exit 1 ;;
    esac
    ;;
  create)
    case "${1:-}" in
      logout-all) touch "$state/logout-all" ;;
      clients)
        shift
        if printf '%s\n' "$@" | grep -Fxq -- -f; then
          [ "$#" = 4 ] && [ "$1" = -r ] && [ "$2" = sekmet ] && [ "$3" = -f ] || exit 92
          payload="${!#}"
          grep -Fq '"id": "uuid-authority"' "$payload"
          grep -Fq '"secret": "retainedAuthoritySecret42"' "$payload"
          touch "$state/client-sekmet-authority"
          printf 'created\n' >>"$state/authority-client-create-count"
        elif printf '%s\n' "$@" | grep -Fxq 'clientId=sekmet-partner'; then
          printf '%s\n' "$@" >"$state/partner-create-args"
          printf 'created\n' >>"$state/partner-client-create-count"
          touch "$state/client-sekmet-partner" "$state/client-enabled-sekmet-partner"
        else
          touch "$state/client-sekmet-pacs"
        fi
        ;;
      clients/uuid-pacs/protocol-mappers/models) touch "$state/mapper-pacs" ;;
      clients/uuid-clinical/protocol-mappers/models)
        if printf '%s\n' "$@" | grep -Fq 'name=primary speciality'; then
          touch "$state/mapper-primary-created"
          printf 'created\n' >>"$state/mapper-primary-create-count"
        elif printf '%s\n' "$@" | grep -Fq 'name=additional specialities'; then
          touch "$state/mapper-additional-created"
          printf 'created\n' >>"$state/mapper-additional-create-count"
        else
          exit 1
        fi
        ;;
      clients/uuid-erp/protocol-mappers/models)
        grep -Fxq 'name=sekmet.workplace' <(printf '%s\n' "$@")
        grep -Fxq 'protocol=openid-connect' <(printf '%s\n' "$@")
        grep -Fxq 'protocolMapper=oidc-usermodel-attribute-mapper' <(printf '%s\n' "$@")
        grep -Fxq 'consentRequired=false' <(printf '%s\n' "$@")
        grep -Fxq 'config={"user.attribute":"sekmet.workplace","claim.name":"sekmet.workplace","jsonType.label":"String","id.token.claim":"true","access.token.claim":"true","userinfo.token.claim":"true"}' <(printf '%s\n' "$@")
        touch "$state/workplace-mapper-created"
        printf 'created\n' >>"$state/workplace-mapper-create-count"
        ;;
      clients/uuid-eip/protocol-mappers/models)
        if printf '%s\n' "$@" | grep -Fq 'name=PACS authorization audience'; then
          touch "$state/mapper-eip-pacs-audience"
        else
          touch "$state/mapper-eip-pacs"
        fi
        ;;
      clients/uuid-authority/roles)
        if printf '%s\n' "$@" | grep -Fq 'name=Authority Clerk'; then
          touch "$state/authority-role-clerk"
        fi
        if printf '%s\n' "$@" | grep -Fq 'name=Authority Administrator'; then
          touch "$state/authority-role-administrator"
        fi
        ;;
      clients/*/roles)
        resource="${1:-}"
        uuid="${resource#clients/}"
        uuid="${uuid%/roles}"
        while [ "$#" -gt 0 ]; do
          case "$1" in name=*) printf '%s\n' "${1#name=}" >>"$state/created-roles-$uuid" ;; esac
          shift
        done
        ;;
      *) exit 1 ;;
    esac
    ;;
  get-roles)
    username=""
    client=""
    while [ "$#" -gt 0 ]; do
      case "$1" in
        --uusername) shift; username="${1:-}" ;;
        --cclientid) shift; client="${1:-}" ;;
      esac
      shift || true
    done
    if [ "$username" = service-account-eip ] && [ "$client" = sekmet-pacs ]; then
      if [ "$mode" = new ] || [ -f "$state/eip-pacs-role" ]; then
        printf '[ { "name": "Radiology Technician" } ]\n'
      else
        printf '[]\n'
      fi
    elif [ "$username" = service-account-eip ] && [ -z "$client" ]; then
      printf '[ { "name": "default-roles-sekmet" } ]\n'
    else
      printf '[]\n'
    fi
    ;;
  add-roles)
    printf '%s\n' "$*" >>"$state/machine-role-calls"
    touch "$state/eip-pacs-role"
    ;;
  remove-roles)
    printf '%s\n' "$*" >>"$state/machine-role-calls"
    rm -f "$state/eip-pacs-role"
    ;;
  delete)
    case "${1:-}" in
      clients/uuid-eip/protocol-mappers/models/mapper-eip-pacs)
        rm -f "$state/mapper-eip-pacs"
        ;;
      clients/uuid-eip/protocol-mappers/models/mapper-eip-pacs-audience)
        rm -f "$state/mapper-eip-pacs-audience"
        ;;
      *) exit 1 ;;
    esac
    ;;
  *) exit 1 ;;
esac
MOCK_KCADM
chmod +x "$tmp/kcadm"

cat >"$tmp/compose" <<'MOCK_COMPOSE'
#!/usr/bin/env bash
set -euo pipefail
[ "$*" = "exec -T -e ENABLE_ORTHANC -e SEKMET_IDENTITY_PROJECTED_ROLES -e SEKMET_IAM_MACHINE_PROJECTIONS keycloak bash -s" ] || exit 80
export KC_BOOTSTRAP_ADMIN_USERNAME=admin
export KC_BOOTSTRAP_ADMIN_PASSWORD=not-logged
export KCADM_BIN="$MOCK_KCADM"
export SEKMET_AUTHORITY_CLIENT_UUID=uuid-authority
export SEKMET_AUTHORITY_CLIENT_SECRET=retainedAuthoritySecret42
export SEKMET_PORTAL_URL=https://sekmet.example.org
export ODOO_PUBLIC_URL=https://sekmet-erp.example.org
export SENAITE_PUBLIC_URL=https://sekmet-lims.example.org
export SUPERSET_PUBLIC_URL=https://sekmet-analytics.example.org
export ORTHANC_PUBLIC_URL=https://sekmet-pacs.example.org
export ORTHANC_ACCEPTED_PUBLIC_URL=https://sekmet-his-pacs.example.org
if [ "${TRACE_SEKMET_IDENTITY_TEST:-0}" = 1 ]; then
  bash -x -s
else
  bash -s
fi
MOCK_COMPOSE
chmod +x "$tmp/compose"

run_case() {
  local mode="$1" expected="$2" state="$tmp/$1" status=0
  mkdir -p "$state"
  printf '%s\n' "$mode" >"$state/mode"
  MOCK_STATE_DIR="$state" MOCK_KCADM="$tmp/kcadm" SRX_COMPOSE_SCRIPT="$tmp/compose" ENABLE_ORTHANC=true \
    bash "$ROOT/tools/reconcile-sekmet-identity.sh" >"$state/output" 2>&1 || status=$?
  [ "$status" = "$expected" ] || { cat "$state/output"; return 1; }
}

run_case old 0
grep -Fq 'SEKMET_IDENTITY=PASS realm=sekmet' "$tmp/old/output"
grep -Fq 'machine_principal=eip machine_pacs=true' "$tmp/old/output"
grep -Fq 'migrated=true' "$tmp/old/output"
[ -f "$tmp/old/logout-all" ]
[ -f "$tmp/old/builtin-client-roles-updated" ]
[ -f "$tmp/old/user-profile-updated" ]
[ -f "$tmp/old/mapper-primary-created" ]
[ -f "$tmp/old/mapper-additional-created" ]
[ "$(wc -l <"$tmp/old/user-profile-update-count")" = 1 ]
[ "$(wc -l <"$tmp/old/mapper-primary-create-count")" = 1 ]
[ "$(wc -l <"$tmp/old/mapper-additional-create-count")" = 1 ]
[ -f "$tmp/old/workplace-mapper-created" ]
[ "$(wc -l <"$tmp/old/workplace-mapper-create-count")" = 1 ]
[ "$(wc -l <"$tmp/old/builtin-client-roles-update-count")" = 1 ]
[ "$(wc -l <"$tmp/old/workplace-mapper-create-count")" = 1 ]
[ ! -f "$tmp/old/workplace-mapper-update-count" ]
for client in sekmet-clinical sekmet-erp sekmet-laboratory sekmet-analytics sekmet-authority sekmet-pacs; do
  [ -f "$tmp/old/client-$client" ]
  [ -f "$tmp/old/client-enabled-$client" ]
done
while IFS='|' read -r uuid role; do
  grep -Fxq "$role" "$tmp/old/created-roles-$uuid"
done <<'PROJECTED_CLIENT_ROLES'
uuid-clinical|Organizational: Doctor
uuid-clinical|Organizational: Nurse
uuid-clinical|Organizational: Pharmacist
uuid-clinical|Organizational: Registration Clerk
uuid-clinical|Prescribing Clinician
uuid-erp|Billing Cashier
uuid-erp|Credit Control / Manager
uuid-erp|Finance Officer
uuid-erp|Financial Risk / Manager
uuid-erp|Inventory Manager
uuid-erp|Pharmacist
uuid-erp|Procurement Officer
uuid-erp|Storekeeper
uuid-laboratory|Analyst
uuid-laboratory|LabClerk
uuid-laboratory|LabManager
uuid-pacs|Clinical Image Viewer
uuid-pacs|PACS Administrator
uuid-pacs|Radiology Technician
PROJECTED_CLIENT_ROLES
grep -Fxq 'Invoicing / Billing' "$tmp/old/created-roles-uuid-erp"
grep -Fxq 'Radiology Technician' "$tmp/old/created-roles-uuid-pacs"
[ -f "$tmp/old/eip-pacs-role" ]
[ -f "$tmp/old/mapper-eip-pacs" ]
[ -f "$tmp/old/mapper-eip-pacs-audience" ]
grep -Fq -- '--uusername service-account-eip --cclientid sekmet-pacs --rolename Radiology Technician' \
  "$tmp/old/machine-role-calls"
grep -Fxq 'get clients/uuid-eip/service-account-user -r sekmet --fields id,username' \
  "$tmp/old/kcadm-calls"
! grep -Eq '^get users([[:space:]]|$)' "$tmp/old/kcadm-calls"
grep -Fxq 'redirectUris=["https://sekmet-pacs.example.org/*","https://sekmet-his-pacs.example.org/*"]' \
  "$tmp/old/client-updates-sekmet-pacs"
grep -Fxq 'webOrigins=["https://sekmet-pacs.example.org","https://sekmet-his-pacs.example.org"]' \
  "$tmp/old/client-updates-sekmet-pacs"
[ -f "$tmp/old/authority-client-payload-verified" ]
[ -f "$tmp/old/authority-role-clerk" ]
[ -f "$tmp/old/authority-role-administrator" ]
# D220: Keycloak applies defaultClientScopes only when a client is created,
# so a retained Authority client receives the basic scope (the sub claim)
# by explicit assignment.
[ "$(wc -l <"$tmp/old/authority-basic-scope-count")" = 1 ]
! grep -Fq retainedAuthoritySecret42 "$tmp/old/output"
# The external FHIR partner client (HIS-0031 D3) is created confidential and
# client_credentials-only, converged to that shape, and its secret is left to
# Keycloak: the reconciler never supplies one.
grep -Fq 'partner_client=sekmet-partner' "$tmp/old/output"
[ "$(wc -l <"$tmp/old/partner-client-create-count")" = 1 ]
grep -Fxq 'id=cfc70890-04ab-4f75-aec3-8b9ef376f1b5' "$tmp/old/partner-create-args"
grep -Fxq 'publicClient=false' "$tmp/old/partner-create-args"
grep -Fxq 'serviceAccountsEnabled=true' "$tmp/old/partner-create-args"
! grep -Eq '^secret=' "$tmp/old/partner-create-args"
[ -f "$tmp/old/partner-shape" ]
for setting in standardFlowEnabled=false implicitFlowEnabled=false directAccessGrantsEnabled=false \
    fullScopeAllowed=false publicClient=false serviceAccountsEnabled=true 'redirectUris=[]' 'webOrigins=[]'; do
  grep -Fxq "$setting" "$tmp/old/client-updates-sekmet-partner"
done
! grep -Eq '^(secret|enabled)=' "$tmp/old/client-updates-sekmet-partner"
while IFS='|' read -r client frontchannel post_logout; do
  updates="$tmp/old/client-updates-$client"
  grep -Fxq 'frontchannelLogout=true' "$updates"
  grep -Fxq "attributes.\"frontchannel.logout.url\"=$frontchannel" "$updates"
  grep -Fxq "attributes.\"post.logout.redirect.uris\"=$post_logout" "$updates"
done <<'LOGOUT_CONTRACTS'
sekmet-clinical|https://sekmet.example.org/logout|https://sekmet.example.org/login
sekmet-erp|https://sekmet-erp.example.org/web/session/logout|https://sekmet-erp.example.org/web/login
sekmet-laboratory|https://sekmet-lims.example.org/logout|https://sekmet-lims.example.org
sekmet-analytics|https://sekmet-analytics.example.org/logout|https://sekmet-analytics.example.org
LOGOUT_CONTRACTS

MOCK_STATE_DIR="$tmp/old" MOCK_KCADM="$tmp/kcadm" SRX_COMPOSE_SCRIPT="$tmp/compose" ENABLE_ORTHANC=true \
  bash "$ROOT/tools/reconcile-sekmet-identity.sh" >"$tmp/old/idempotent-output"
grep -Fq 'migrated=false' "$tmp/old/idempotent-output"
[ "$(wc -l <"$tmp/old/builtin-client-roles-update-count")" = 1 ]
[ "$(wc -l <"$tmp/old/authority-client-create-count")" = 1 ]
[ "$(wc -l <"$tmp/old/authority-basic-scope-count")" = 1 ]
[ "$(wc -l <"$tmp/old/partner-client-create-count")" = 1 ]
! grep -Fq retainedAuthoritySecret42 "$tmp/old/idempotent-output"
[ "$(wc -l <"$tmp/old/machine-role-calls")" = 1 ]

: >"$tmp/old/kcadm-calls"
MOCK_STATE_DIR="$tmp/old" MOCK_KCADM="$tmp/kcadm" SRX_COMPOSE_SCRIPT="$tmp/compose" ENABLE_ORTHANC=true \
  bash "$ROOT/tools/reconcile-sekmet-identity.sh" >"$tmp/old/cached-role-output"
[ "$(grep -Ec '^get clients/[^ ]+/roles -r sekmet --fields name$' "$tmp/old/kcadm-calls")" = 6 ]

run_case new 0
grep -Fq 'migrated=true' "$tmp/new/output"
[ ! -f "$tmp/new/authority-basic-scope-count" ]
[ ! -f "$tmp/new/workplace-mapper-create-count" ]
[ ! -f "$tmp/new/workplace-mapper-update-count" ]
for client in sekmet-clinical sekmet-erp sekmet-laboratory sekmet-analytics sekmet-authority sekmet-pacs; do
  [ -f "$tmp/new/client-enabled-$client" ]
done
MOCK_STATE_DIR="$tmp/new" MOCK_KCADM="$tmp/kcadm" SRX_COMPOSE_SCRIPT="$tmp/compose" ENABLE_ORTHANC=true \
  bash "$ROOT/tools/reconcile-sekmet-identity.sh" >"$tmp/new/idempotent-output"
grep -Fq 'migrated=false' "$tmp/new/idempotent-output"

mkdir -p "$tmp/workplace-stale"
printf 'new\n' >"$tmp/workplace-stale/mode"
touch "$tmp/workplace-stale/workplace-mapper-stale"
MOCK_STATE_DIR="$tmp/workplace-stale" MOCK_KCADM="$tmp/kcadm" \
  SRX_COMPOSE_SCRIPT="$tmp/compose" ENABLE_ORTHANC=true \
  bash "$ROOT/tools/reconcile-sekmet-identity.sh" >"$tmp/workplace-stale/output"
[ "$(wc -l <"$tmp/workplace-stale/workplace-mapper-update-count")" = 1 ]
MOCK_STATE_DIR="$tmp/workplace-stale" MOCK_KCADM="$tmp/kcadm" \
  SRX_COMPOSE_SCRIPT="$tmp/compose" ENABLE_ORTHANC=true \
  bash "$ROOT/tools/reconcile-sekmet-identity.sh" >"$tmp/workplace-stale/idempotent-output"
[ "$(wc -l <"$tmp/workplace-stale/workplace-mapper-update-count")" = 1 ]

mkdir -p "$tmp/workplace-readback-failure"
printf 'old\n' >"$tmp/workplace-readback-failure/mode"
workplace_status=0
MOCK_DROP_WORKPLACE_READBACK=1 MOCK_STATE_DIR="$tmp/workplace-readback-failure" \
  MOCK_KCADM="$tmp/kcadm" SRX_COMPOSE_SCRIPT="$tmp/compose" ENABLE_ORTHANC=true \
  bash "$ROOT/tools/reconcile-sekmet-identity.sh" \
    >"$tmp/workplace-readback-failure/output" 2>&1 || workplace_status=$?
[ "$workplace_status" = 1 ] || {
  cat "$tmp/workplace-readback-failure/output"
  echo "expected retained workplace mapper readback failure" >&2
  exit 1
}
grep -Fq 'reason=workplace-mapper-readback' "$tmp/workplace-readback-failure/output"

MOCK_STATE_DIR="$tmp/old" MOCK_KCADM="$tmp/kcadm" SRX_COMPOSE_SCRIPT="$tmp/compose" ENABLE_ORTHANC=false \
  bash "$ROOT/tools/reconcile-sekmet-identity.sh" >"$tmp/old/orthanc-off-output"
grep -Fq 'pacs_enabled=false' "$tmp/old/orthanc-off-output"
grep -Fq 'machine_principal=eip machine_pacs=false' "$tmp/old/orthanc-off-output"
[ ! -f "$tmp/old/eip-pacs-role" ]
[ ! -f "$tmp/old/mapper-eip-pacs" ]
[ ! -f "$tmp/old/mapper-eip-pacs-audience" ]
[ "$(wc -l <"$tmp/old/machine-role-calls")" = 2 ]

MOCK_STATE_DIR="$tmp/old" MOCK_KCADM="$tmp/kcadm" SRX_COMPOSE_SCRIPT="$tmp/compose" ENABLE_ORTHANC=false \
  bash "$ROOT/tools/reconcile-sekmet-identity.sh" >"$tmp/old/orthanc-off-idempotent-output"
grep -Fq 'migrated=false' "$tmp/old/orthanc-off-idempotent-output"
[ "$(wc -l <"$tmp/old/machine-role-calls")" = 2 ]

# A retained realm whose PACS client is disabled still carries the complete
# projected PACS role catalogue, so Authority collections can project it.
mkdir -p "$tmp/pacs-off"
printf 'old\n' >"$tmp/pacs-off/mode"
touch "$tmp/pacs-off/client-sekmet-pacs"
MOCK_STATE_DIR="$tmp/pacs-off" MOCK_KCADM="$tmp/kcadm" SRX_COMPOSE_SCRIPT="$tmp/compose" ENABLE_ORTHANC=false \
  bash "$ROOT/tools/reconcile-sekmet-identity.sh" >"$tmp/pacs-off/output"
grep -Fq 'pacs_enabled=false' "$tmp/pacs-off/output"
for role in 'Clinical Image Viewer' 'PACS Administrator' 'Radiology Technician'; do
  grep -Fxq "$role" "$tmp/pacs-off/created-roles-uuid-pacs"
done

MOCK_STATE_DIR="$tmp/old" MOCK_KCADM="$tmp/kcadm" SRX_COMPOSE_SCRIPT="$tmp/compose" ENABLE_ORTHANC=true \
  bash "$ROOT/tools/reconcile-sekmet-identity.sh" >"$tmp/old/orthanc-reenabled-output"
[ -f "$tmp/old/eip-pacs-role" ]
[ -f "$tmp/old/mapper-eip-pacs" ]
[ -f "$tmp/old/mapper-eip-pacs-audience" ]
[ "$(wc -l <"$tmp/old/machine-role-calls")" = 3 ]

: >"$tmp/new/kcadm-calls"
MOCK_STATE_DIR="$tmp/new" MOCK_KCADM="$tmp/kcadm" SRX_COMPOSE_SCRIPT="$tmp/compose" ENABLE_ORTHANC=true \
  bash "$ROOT/tools/reconcile-sekmet-identity.sh" >"$tmp/new/cached-role-output"
[ "$(grep -Ec '^get clients/[^ ]+/roles -r sekmet --fields name$' "$tmp/new/kcadm-calls")" = 6 ]

# Revocation is disabling the client. A later release must not undo it.
mkdir -p "$tmp/partner-revoked"
printf 'new\n' >"$tmp/partner-revoked/mode"
touch "$tmp/partner-revoked/client-sekmet-partner"
MOCK_STATE_DIR="$tmp/partner-revoked" MOCK_KCADM="$tmp/kcadm" SRX_COMPOSE_SCRIPT="$tmp/compose" ENABLE_ORTHANC=true \
  bash "$ROOT/tools/reconcile-sekmet-identity.sh" >"$tmp/partner-revoked/output"
[ ! -f "$tmp/partner-revoked/partner-client-create-count" ]
[ ! -f "$tmp/partner-revoked/client-enabled-sekmet-partner" ]
! grep -Eq '^(secret|enabled)=' "$tmp/partner-revoked/client-updates-sekmet-partner"

mkdir -p "$tmp/partner-shape-failure"
printf 'new\n' >"$tmp/partner-shape-failure/mode"
partner_status=0
MOCK_DROP_PARTNER_SHAPE=1 MOCK_STATE_DIR="$tmp/partner-shape-failure" MOCK_KCADM="$tmp/kcadm" \
  SRX_COMPOSE_SCRIPT="$tmp/compose" ENABLE_ORTHANC=true \
  bash "$ROOT/tools/reconcile-sekmet-identity.sh" >"$tmp/partner-shape-failure/output" 2>&1 || partner_status=$?
[ "$partner_status" = 1 ] || {
  cat "$tmp/partner-shape-failure/output"
  echo "expected partner client shape readback failure" >&2
  exit 1
}
grep -Fq 'reason=partner-client-shape-readback' "$tmp/partner-shape-failure/output"

run_case both 1
grep -Fq 'reason=conflicting-realms' "$tmp/both/output"

mkdir -p "$tmp/logout-readback-failure"
printf 'new\n' >"$tmp/logout-readback-failure/mode"
logout_status=0
MOCK_DROP_LOGOUT_CLIENT=sekmet-clinical MOCK_STATE_DIR="$tmp/logout-readback-failure" \
  MOCK_KCADM="$tmp/kcadm" SRX_COMPOSE_SCRIPT="$tmp/compose" ENABLE_ORTHANC=true \
  bash "$ROOT/tools/reconcile-sekmet-identity.sh" \
    >"$tmp/logout-readback-failure/output" 2>&1 || logout_status=$?
[ "$logout_status" = 1 ] || {
  cat "$tmp/logout-readback-failure/output"
  echo "expected retained logout-contract readback failure" >&2
  exit 1
}
grep -Fq 'reason=client-logout-contract-readback' "$tmp/logout-readback-failure/output"

mkdir -p "$tmp/authority-basic-scope-failure"
printf 'old\n' >"$tmp/authority-basic-scope-failure/mode"
basic_status=0
MOCK_DROP_AUTHORITY_BASIC_SCOPE=1 MOCK_STATE_DIR="$tmp/authority-basic-scope-failure" \
  MOCK_KCADM="$tmp/kcadm" SRX_COMPOSE_SCRIPT="$tmp/compose" ENABLE_ORTHANC=true \
  bash "$ROOT/tools/reconcile-sekmet-identity.sh" \
    >"$tmp/authority-basic-scope-failure/output" 2>&1 || basic_status=$?
[ "$basic_status" = 1 ] || {
  cat "$tmp/authority-basic-scope-failure/output"
  echo "expected Authority client basic-scope readback failure" >&2
  exit 1
}
grep -Fq 'reason=authority-client-basic-scope-readback' "$tmp/authority-basic-scope-failure/output"

realm="$ROOT/ozone/ozone/distro/configs/keycloak/realms/sekmet-realm.json"
# Every SEKMET browser sign-in client carries the basic scope in the realm
# seed, so a cold import issues tokens with the sub claim (D220).
python3 - "$realm" <<'REALM_BASIC'
import json, re, sys
text = re.sub(r':\s*\$\{[A-Z0-9_]+\}', ': true', open(sys.argv[1]).read())
text = re.sub(r'\$\{[^}]*\}', 'x', text)
missing = [
    c["clientId"] for c in json.loads(text)["clients"]
    if c["clientId"].startswith("sekmet-") and c.get("standardFlowEnabled", True)
    and not c.get("bearerOnly") and "basic" not in c.get("defaultClientScopes", [])
]
if missing:
    sys.exit("realm seed sign-in clients without basic scope: " + ",".join(missing))
REALM_BASIC
for value in \
  '"frontchannel.logout.url": "${OPENMRS_PUBLIC_URL}/logout"' \
  '"post.logout.redirect.uris": "${OPENMRS_PUBLIC_URL}/login"' \
  '"frontchannel.logout.url": "${ODOO_PUBLIC_URL}/web/session/logout"' \
  '"post.logout.redirect.uris": "${ODOO_PUBLIC_URL}/web/login"' \
  '"frontchannel.logout.url": "${SENAITE_PUBLIC_URL}/logout"' \
  '"post.logout.redirect.uris": "${SENAITE_PUBLIC_URL}"' \
  '"frontchannel.logout.url": "${SUPERSET_PUBLIC_URL}/logout"' \
  '"post.logout.redirect.uris": "${SUPERSET_PUBLIC_URL}"'; do
  grep -Fq "$value" "$realm"
done

echo "SEKMET_IDENTITY_RECONCILER_TEST=PASS old,new,idempotent,conflict"
