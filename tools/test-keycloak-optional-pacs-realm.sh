#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
compose="$ROOT/ozone/ozone-docker-compose/docker-compose-keycloak.yml"
realm="$ROOT/ozone/ozone/distro/configs/keycloak/realms/sekmet-realm.json"

grep -Fq -- '- ENABLE_ORTHANC=${ENABLE_ORTHANC:-false}' "$compose"
grep -Fq -- '- ORTHANC_PUBLIC_URL=${SERVER_SCHEME}://${ORTHANC_HOSTNAME}' "$compose"
grep -Fq -- '- ORTHANC_ACCEPTED_PUBLIC_URL=${SERVER_SCHEME}://${ORTHANC_ACCEPTED_HOSTNAME}' "$compose"
grep -Fq -- 'start_period: 2m' "$compose"

python3 - "$realm" <<'PY'
import json
import pathlib
import sys

template = pathlib.Path(sys.argv[1]).read_text()
for enabled in (False, True):
    rendered = template.replace("${ENABLE_ORTHANC}", str(enabled).lower())
    rendered = rendered.replace("${SUPERSET_CLIENT_ENABLED}", "true")
    rendered = rendered.replace(
        "${ORTHANC_PUBLIC_URL}", "https://sekmet-pacs.example.org"
    )
    rendered = rendered.replace(
        "${ORTHANC_ACCEPTED_PUBLIC_URL}", "https://sekmet-his-pacs.example.org"
    )
    realm = json.loads(rendered)
    clients = [
        client for client in realm["clients"]
        if client.get("clientId") == "sekmet-pacs"
    ]
    assert len(clients) == 1, clients
    client = clients[0]
    assert client["enabled"] is enabled, client["enabled"]
    assert client["rootUrl"] == "https://sekmet-pacs.example.org"
    assert client["adminUrl"] == "https://sekmet-pacs.example.org"
    assert client["baseUrl"] == "https://sekmet-pacs.example.org"
    assert client["redirectUris"] == [
        "https://sekmet-pacs.example.org/*",
        "https://sekmet-his-pacs.example.org/*",
    ]
    assert client["webOrigins"] == [
        "https://sekmet-pacs.example.org",
        "https://sekmet-his-pacs.example.org",
    ]
    roles = {
        role["name"]
        for role in realm["roles"]["client"]["sekmet-pacs"]
    }
    assert roles == {"Admin", "Hospital Administrator", "Radiology Technician", "Clinical Image Viewer", "PACS Administrator"}
PY

echo "KEYCLOAK_OPTIONAL_PACS_REALM=PASS default=disabled optional=enabled"
