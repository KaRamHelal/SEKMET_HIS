# External FHIR partner access

How an external party is provisioned, rotated off, and revoked from read-only
access to the SEKMET FHIR R4 boundary. The boundary itself, including what it
exposes and its known constraints, is described in
[the clinical exchange profile](../architecture/fhir/clinical-exchange-profile.md).

## What the partner receives

Replace the example hostnames below with the `O3_HOSTNAME` and
`KEYCLOAK_HOSTNAME` values configured in your `deploy/site.env`.

| Item | Value |
| --- | --- |
| FHIR base URL | `https://sekmet-clinical.example.org/openmrs/ws/fhir2/R4` |
| Token endpoint | `https://sekmet-auth.example.org/realms/sekmet/protocol/openid-connect/token` |
| Grant | `client_credentials` |
| Client ID | `sekmet-partner` |
| Client secret | Out of band only (see [Custody](#custody)) |

A token is requested and used like this:

```bash
token="$(curl -s https://sekmet-auth.example.org/realms/sekmet/protocol/openid-connect/token \
  -d grant_type=client_credentials -d client_id=sekmet-partner \
  --data-urlencode "client_secret=$SEKMET_PARTNER_CLIENT_SECRET" | jq -r .access_token)"
curl -s -H "Authorization: Bearer $token" \
  'https://sekmet-clinical.example.org/openmrs/ws/fhir2/R4/Patient?_count=5'
```

Tokens last as long as the realm's access-token lifespan and carry no refresh
token. The partner requests a new one when the old one expires.

## What the credential can do

The token authenticates as the OpenMRS user `service-account-sekmet-partner`.
That user holds exactly one role, `FHIR Partner Read`, which contains only
native `Get …` privileges. It can read and search the resources the server
advertises. Every `create`, `update`, `patch`, and `delete` is refused because
the role holds no write privilege. It holds no Keycloak client role and no
group, so it reaches no other SEKMET application.

## Who owns what

- **The Keycloak client** is created and kept in shape by the release identity
  reconciler, `tools/reconcile-sekmet-identity.sh`. That shape is confidential,
  `client_credentials` only, with no browser flow, password grant, redirect URI,
  or refresh token. The reconciler never writes the secret and never changes
  `enabled` once the client exists, so a rotation or revocation below survives
  every later release.
- **The secret** is generated and held by Keycloak. It is not a deployment
  secret, and OpenBao does not hold it because no internal SEKMET service
  consumes it.
- **The OpenMRS user and role** come from the OpenMRS Initializer: the
  service-account Liquibase changeset and the `FHIR Partner Read` row in
  `roles.csv`.

## Operator access to the client

Every operation below runs the Keycloak Admin CLI inside the running Keycloak
container from the deployment checkout root (for example `/opt/sekmet-his`),
authenticated the same way the identity reconciler is:

```bash
cd /opt/sekmet-his
bash deploy/srx-compose.sh exec -T keycloak bash -s <<'KC'
set -euo pipefail
export HOME="$(mktemp -d)"
kcadm=/opt/keycloak/bin/kcadm.sh
$kcadm config credentials --server http://localhost:8080 --realm master \
  --user "$KC_BOOTSTRAP_ADMIN_USERNAME" --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null
id=cfc70890-04ab-4f75-aec3-8b9ef376f1b5
# one operation from the sections below
KC
```

The client's Keycloak ID `cfc70890-04ab-4f75-aec3-8b9ef376f1b5` is fixed by
the reconciler.

## Custody

Store every issued partner secret in a root-owned `0600` file outside the
repository (for example under `/etc/sekmet-his/partner-credentials/` and an
encrypted offline backup). Never print it to a terminal, paste it into chat or
email, or write it to the repository or any log.

Capture the secret directly from the Keycloak Admin CLI into a restricted
custody file:

```bash
sudo install -d -m 0700 -o root -g root /etc/sekmet-his/partner-credentials
bash deploy/srx-compose.sh exec -T keycloak bash -s <<'KC' 2>/dev/null \
  | grep '^SEKMET_PARTNER_CLIENT_SECRET=' \
  | sudo tee /etc/sekmet-his/partner-credentials/sekmet-partner-fhir.env >/dev/null
set -euo pipefail
export HOME="$(mktemp -d)"
kcadm=/opt/keycloak/bin/kcadm.sh
$kcadm config credentials --server http://localhost:8080 --realm master \
  --user "$KC_BOOTSTRAP_ADMIN_USERNAME" --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null
$kcadm get clients/cfc70890-04ab-4f75-aec3-8b9ef376f1b5/client-secret -r sekmet \
  | sed -n 's/.*"value" *: *"\([^"]*\)".*/SEKMET_PARTNER_CLIENT_SECRET=\1/p'
KC
sudo chmod 0600 /etc/sekmet-his/partner-credentials/sekmet-partner-fhir.env
```

Verify that the file holds exactly one non-empty line without displaying its
value (`sudo wc -l /etc/sekmet-his/partner-credentials/sekmet-partner-fhir.env`).
Deliver the secret to the partner through a dedicated out-of-band channel
agreed with them for secrets, never in the same message as the client ID.

## Rotate

Replace `# one operation` above with:

```bash
$kcadm create clients/$id/client-secret -r sekmet >/dev/null
```

Then reissue into custody as above. The previous secret stops working at once,
though tokens already issued stay valid until they expire. Confirm that a token
request with the old secret returns `401`.

## Revoke and restore

```bash
$kcadm update clients/$id -r sekmet -s enabled=false   # revoke
$kcadm update clients/$id -r sekmet -s enabled=true    # restore
```

A disabled client can obtain no token. For an immediate cut-off, rotate the
secret as well. OpenMRS checks only the token's signature and expiry, so a
token issued before revocation remains usable until it expires.

## Verify

With a valid partner token:

- `GET /Patient?_count=1` returns `200` and a Bundle.
- `POST /Patient` returns `403`.
- Unauthenticated `GET /Patient` returns `401`.
- Unauthenticated `GET /metadata` returns `200`.

Log verification outcomes without recording any token or client secret.
