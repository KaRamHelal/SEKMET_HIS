#!/usr/bin/env python3
"""Static contract for the thin Keycloak-owned SEKMET Authority portal."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parent.parent


def load(path: str):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def text(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def load_realm_template() -> dict:
    raw = text("ozone/ozone/distro/configs/keycloak/realms/sekmet-realm.json")
    rendered = re.sub(r"(:\s*)\$\{(?:SUPERSET_CLIENT_ENABLED|ENABLE_ORTHANC)\}", r"\1false", raw)
    return json.loads(rendered)


class ComposeLoader(yaml.SafeLoader):
    """Safe YAML that tolerates Compose merge tags such as !override."""


ComposeLoader.add_multi_constructor(
    "!",
    lambda loader, suffix, node: (
        loader.construct_mapping(node) if isinstance(node, yaml.MappingNode)
        else loader.construct_sequence(node) if isinstance(node, yaml.SequenceNode)
        else loader.construct_scalar(node)
    ),
)


def unsupplied_realm_placeholders() -> list[str]:
    """Environment placeholders the realm import can never resolve.

    Keycloak's import keeps an unresolved ${NAME} verbatim, and a URL field
    holding one fails the realm and the server. A cold database is the only
    time the realm is imported, so nothing else would reveal it.
    """
    raw = text("ozone/ozone/distro/configs/keycloak/realms/sekmet-realm.json")
    # Upper-case names are environment inputs; lower-case ones are Keycloak's
    # own localisation keys such as ${role_view-users}.
    wanted = set(re.findall(r"\$\{([A-Z][A-Z0-9_]*)\}", raw))
    supplied: set[str] = set()
    listing = text("deploy/compose/docker-compose-files.txt")
    for line in listing.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        compose = yaml.load(text(line), Loader=ComposeLoader) or {}
        for name in ("keycloak", "env-substitution"):
            environment = ((compose.get("services") or {}).get(name) or {}).get("environment") or {}
            if isinstance(environment, dict):
                supplied.update(environment)
            else:
                supplied.update(item.split("=", 1)[0] for item in environment)
    return sorted(wanted - supplied)


def check_authorization_response_contract() -> str | None:
    """Prove Keycloak 26.4 search and policy-resource update statuses."""
    path = ROOT / "tools/reconcile-sekmet-authority.py"
    spec = importlib.util.spec_from_file_location("sekmet_authority_reconcile_check", path)
    if spec is None or spec.loader is None:
        return "Authority reconciler could not be loaded for permission-search fixture"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    fgap = module.desired().get("fineGrainedAdmin", {})
    if fgap.get("serviceAccountRole") != "sekmet-authority-runtime":
        return "Authority FGAP does not use its exact runtime service-account role"
    if fgap.get("serviceAccountPolicy") != "sekmet-authority-runtime-role":
        return "Authority FGAP does not use its exact runtime role policy"

    class EmptySearchAdmin:
        def __init__(self):
            self.created = 0

        def admin(self, method, path, body=None, expected=(200,)):
            if method == "GET" and "/permission/scope/search?name=" in path:
                if expected != (200, 204):
                    raise AssertionError("empty permission search does not bind Keycloak HTTP 200/204")
                return None, {}
            if method == "POST" and path.endswith("/permission/scope"):
                self.created += 1
                return {"id": "created-permission"}, {}
            raise AssertionError(f"unexpected permission fixture request: {method} {path}")

    admin = EmptySearchAdmin()
    try:
        module.upsert_permission(admin, "admin-permissions-uuid", {"name": "missing-permission"})
    except Exception as exc:  # fixture must report through the aggregate marker
        return f"empty Keycloak permission search fixture failed: {exc}"
    if admin.created != 1:
        return "empty Keycloak permission search did not create exactly one permission"

    class ExistingPolicyAdmin:
        def __init__(self):
            self.updated = 0

        def admin(self, method, path, body=None, expected=(200,)):
            if method == "GET" and path.endswith("/policy/user"):
                return [{"id": "existing-policy", "name": "managed-policy"}], {}
            if method == "PUT" and path.endswith("/policy/user/existing-policy"):
                if expected != (201,):
                    raise AssertionError("policy update does not bind Keycloak HTTP 201")
                self.updated += 1
                return None, {}
            raise AssertionError(f"unexpected policy fixture request: {method} {path}")

    policy_admin = ExistingPolicyAdmin()
    try:
        identifier = module.upsert_policy(
            policy_admin,
            "admin-permissions-uuid",
            "user",
            {"name": "managed-policy"},
        )
    except Exception as exc:
        return f"existing Keycloak policy update fixture failed: {exc}"
    if identifier != "existing-policy" or policy_admin.updated != 1:
        return "existing Keycloak policy was not updated exactly once"

    class ExistingPermissionAdmin:
        def __init__(self):
            self.updated = 0

        def admin(self, method, path, body=None, expected=(200,)):
            if method == "GET" and "/permission/scope/search?name=" in path:
                if expected != (200, 204):
                    raise AssertionError("permission search does not bind Keycloak HTTP 200/204")
                return {"id": "existing-permission"}, {}
            if method == "PUT" and path.endswith("/permission/scope/existing-permission"):
                if expected != (201,):
                    raise AssertionError("permission update does not bind Keycloak HTTP 201")
                self.updated += 1
                return None, {}
            raise AssertionError(f"unexpected permission fixture request: {method} {path}")

    permission_admin = ExistingPermissionAdmin()
    try:
        module.upsert_permission(
            permission_admin,
            "admin-permissions-uuid",
            {"name": "managed-permission"},
        )
    except Exception as exc:
        return f"existing Keycloak permission update fixture failed: {exc}"
    if permission_admin.updated != 1:
        return "existing Keycloak permission was not updated exactly once"
    return None


def main() -> int:
    failures: list[str] = []
    access = load("contracts/sekmet-iam/access-models.json")
    applications = load("contracts/sekmet-iam/applications.json")
    authority_inventory = load("contracts/sekmet-iam/inventory/sekmet-authority.lock.json")
    keycloak_inventory = load("contracts/sekmet-iam/inventory/keycloak.lock.json")
    secret_contract = load("contracts/deployment-secrets.yaml")
    realm = load_realm_template()
    components = load("deploy/application-component-lock.json")
    stack = load("deploy/stack-contract.json")
    source = text("platform/sekmet-authority-portal/authority.py")
    reconcile = text("tools/reconcile-sekmet-authority.py")
    identity_reconcile = text("tools/reconcile-sekmet-identity.sh")
    compose = text("deploy/compose/docker-compose-authority-sso.yml")
    keycloak_compose = text("ozone/ozone-docker-compose/docker-compose-keycloak.yml")
    compose_files = text("deploy/compose/docker-compose-files.txt")
    release_wrapper = text("deploy/srx-compose.sh")
    proxy = text("ozone/ozone-docker-compose/proxy/default.conf.template")
    dockerfile = text("platform/sekmet-authority-portal/Dockerfile")

    collections = {item["id"]: item for item in access["collections"]}
    required = {
        "doctor", "nurse", "pharmacist", "lab-manager", "lab-technician",
        "lab-reception-clerk", "registration-clerk", "finance-officer",
        "billing-cashier", "storekeeper", "inventory-manager", "procurement-officer",
        "analytics-viewer", "clinical-administrator", "hospital-it-clerk",
        "hospital-it-administrator", "radiology-technician",
        "general-manager", "medical-manager", "financial-manager",
        "analytics-author", "ward-admitting-clerk", "medical-records-clerk",
        "emergency-support", "operating-room-support", "recovery-room-support",
        "delivery-room-support", "blood-station-support", "dental-support",
        "dietetics-support", "social-work-support", "human-resources-support",
        "facilities-support", "housekeeping-support", "security-support",
        "radiologist", "radiology-scheduler", "radiology-manager", "pacs-administrator",
        "cashier-desk",
    }
    if set(collections) != required:
        failures.append("supplied collection set is not the exact hospital template")
    for identifier, item in collections.items():
        if not item.get("label", {}).get("en") or not item.get("label", {}).get("ar"):
            failures.append(f"collection is not bilingual: {identifier}")
        if not item.get("description", {}).get("en") or not item.get("description", {}).get("ar"):
            failures.append(f"staff application capabilities are not described bilingually: {identifier}")
    for identifier in required:
        if collections.get(identifier, {}).get("status") != "active" or collections[identifier].get("assignable") is not True:
            failures.append(f"supplied hospital collection is not active and assignable: {identifier}")

    for app in applications["applications"]:
        for workspace in app.get("workspaces", []):
            label = workspace.get("label") or {}
            if not label.get("en") or not label.get("ar"):
                failures.append(
                    f"workspace is not bilingual: {app['id']}.{workspace['id']} - "
                    f"an administrator granting a role must be able to read where "
                    f"its holder works in either language"
                )

    application = next((item for item in applications["applications"] if item["id"] == "sekmet-authority"), {})
    if application.get("lifecycle") != "active":
        failures.append("Authority application is not active in the application registry")
    models = {item["id"]: item for item in authority_inventory["nativeAccessModels"]}
    if set(models) != {"authority.role.clerk", "authority.role.administrator"} or any(item.get("status") != "active" for item in models.values()):
        failures.append("Authority native role inventory is not exact and active")

    generated = secret_contract["generated"]
    if generated.get("SEKMET_AUTHORITY_CLIENT_SECRET") != {"owner": "keycloak", "kind": "client-secret"}:
        failures.append("OpenBao does not own the Authority client secret")
    if "SEKMET_AUTHORITY_CLIENT_UUID" not in generated:
        failures.append("OpenBao does not own the Authority client UUID")

    client = next((item for item in realm["clients"] if item.get("clientId") == "sekmet-authority"), {})
    if not client or client.get("serviceAccountsEnabled") is not True or client.get("publicClient") is not False:
        failures.append("confidential Authority client with service account is absent")
    if client.get("directAccessGrantsEnabled") is not False or client.get("implicitFlowEnabled") is not False:
        failures.append("Authority client enables a browser credential flow")
    if realm.get("adminPermissionsEnabled") is not True:
        failures.append("Keycloak native admin permissions are not enabled")
    unsupplied = unsupplied_realm_placeholders()
    if unsupplied:
        failures.append(f"realm placeholders no Keycloak import input supplies: {', '.join(unsupplied)}")
    if (realm.get("adminEventsEnabled") is not True
            or realm.get("adminEventsDetailsEnabled") is not True
            or realm.get("eventsExpiration") != 2592000
            or realm.get("attributes", {}).get("adminEventsExpiration") != "2592000"):
        failures.append("Keycloak bounded admin-event retention is not exact")
    realm_roles = set(keycloak_inventory.get("authorityServiceAccountRealmManagementRoles", []))
    if realm_roles != {"query-users", "query-groups", "query-clients", "view-events"}:
        failures.append("Authority service-account query-role inventory is not exact")
    if realm_roles.intersection({"realm-admin", "manage-users"}):
        failures.append("Authority service account inventory contains a forbidden broad role")
    if '"realm-admin"' not in reconcile or '"manage-users"' not in reconcile or "violate least privilege" not in reconcile:
        failures.append("reconciler does not fail closed on broad realm-management roles")
    if "/scope-mappings/clients/" not in reconcile or "fullScopeAllowed" not in reconcile:
        failures.append("Authority client scope is not explicitly narrowed for its service-account token")
    for marker in ("scope-mappings/clients", "query_roles=4", "admin_events=allowed", "user_query=allowed", "client_query=allowed", "managed_root_view=allowed"):
        if marker not in text("tools/verify-sekmet-authority.py"):
            failures.append(f"Authority runtime token readback marker absent: {marker}")
    for marker in ("adminPermissionsEnabled", "resourceType\": \"Users", "resourceType\": \"Groups", "resourceType\": \"Clients", "logic\": \"NEGATIVE"):
        if marker not in reconcile:
            failures.append(f"fine-grained reconciliation marker absent: {marker}")
    for marker in ('"name": "sekmet-authority-root"', '"scopes": ["view"]', '"resources": [root["id"]]'):
        if marker not in reconcile:
            failures.append(f"managed SEKMET root view permission marker absent: {marker}")
    for marker in (
        'ensure_client_role(admin, authority["id"], "sekmet-authority-runtime")',
        'policy_name = "sekmet-authority-runtime-role"',
        'system_resources = sorted({branches["system-collections"]["id"]',
        '"name": "sekmet-authority-approved-clients"',
        '"resources": sorted(set(client_resources))',
        'prune_permissions(admin, permissions["id"]',
    ):
        if marker not in reconcile:
            failures.append(f"effective Authority FGAP marker absent: {marker}")
    # A wildcard group permission forces a counterbalancing manage deny, and a
    # manage deny anywhere above a staff member denies managing that member.
    for marker in (
        '"name": "sekmet-authority-dynamic-local-groups"',
        '"name": "sekmet-authority-nonlocal-groups-deny"',
        '"resourceType": "Groups", "scopes": ["view", "manage", "view-members", "manage-members", "manage-membership"], "policies"',
    ):
        if marker in reconcile:
            failures.append(f"Authority FGAP regained a wildcard group grant or its deny: {marker}")
    for marker in ("approved_clients=6", "role_readback_clients=6"):
        if marker not in text("tools/verify-sekmet-authority.py"):
            failures.append(f"approved Authority client visibility marker absent: {marker}")
    # The launcher renders per person from the registry and holds no authority.
    for marker in (
        "def _viewer(",
        "application_by_client",
        "<!-- sekmet-app-cards -->",
        'data-card-state="unavailable"',
    ):
        if marker not in source:
            failures.append(f"launcher derivation marker absent: {marker}")
    for marker in ("_native_session", "JSESSIONID"):
        if marker in source:
            failures.append(f"launcher still identifies staff through OpenMRS: {marker}")
    launcher_lock = json.loads(text("contracts/sekmet-iam/inventory/launcher.lock.json"))
    if launcher_lock.get("nativeAccessModels") or launcher_lock.get("assignable") is not False:
        failures.append("launcher must declare no access models and remain unassignable")

    if ("def exact_group(" not in source or '"search": name' not in source
            or '"/sekmet/system-collections"' not in source or '"/sekmet/local-access-models"' not in source):
        failures.append("portal does not resolve managed branches through exact authorized search")
    response_contract_failure = check_authorization_response_contract()
    if response_contract_failure:
        failures.append(response_contract_failure)
    for marker in (
        "write_authority_client",
        "reconcile_authority_client",
        "client-id-mismatch client=sekmet-authority",
        "SEKMET_AUTHORITY_CLIENT_UUID",
        "SEKMET_AUTHORITY_CLIENT_SECRET",
        "Authority Clerk",
        "Authority Administrator",
    ):
        if marker not in identity_reconcile:
            failures.append(f"retained Authority identity convergence marker absent: {marker}")
    if 'echo "$SEKMET_AUTHORITY_CLIENT_SECRET"' in identity_reconcile:
        failures.append("retained identity reconciliation prints the Authority secret")
    for marker in (
        "SEKMET_AUTHORITY_CLIENT_UUID: ${SEKMET_AUTHORITY_CLIENT_UUID}",
        "SEKMET_AUTHORITY_CLIENT_SECRET: ${SEKMET_AUTHORITY_CLIENT_SECRET}",
        "SEKMET_AUTHORITY_CLIENT_UUID=${SEKMET_AUTHORITY_CLIENT_UUID}",
        "SEKMET_AUTHORITY_CLIENT_SECRET=${SEKMET_AUTHORITY_CLIENT_SECRET}",
    ):
        if marker not in keycloak_compose:
            failures.append(f"cold-import Authority substitution marker absent: {marker}")

    forbidden_source = ("sqlite", "redis", "javascript", "localStorage", "sessionStorage", "realm-admin", "manage-users")
    for marker in forbidden_source:
        if marker in source:
            failures.append(f"thin portal contains forbidden implementation marker: {marker}")
    for marker in ("ThreadingHTTPServer", "SESSION_COOKIE", "HttpOnly", "SameSite=Strict", "protected_user", "compile_role_union", "UPDATE_PASSWORD", '"enabled": False'):
        if marker not in source:
            failures.append(f"portal safety marker absent: {marker}")

    if "sekmet-authority:" not in compose or "SEKMET_AUTHORITY_CLIENT_SECRET" not in compose:
        failures.append("Authority Compose service or OpenBao input is absent")
    if "KEYCLOAK_PUBLIC_URL: ${SERVER_SCHEME}://${KEYCLOAK_HOSTNAME}" not in compose:
        failures.append("Authority browser issuer does not use the canonical public Keycloak route")
    if "self.settings.public_realm_url" not in source:
        failures.append("Authority browser login redirects to the internal Keycloak service URL")
    if "useradd --system --uid 10001" in dockerfile:
        failures.append("Authority image assigns application UID 10001 through the system UID range")
    for marker in (
        "groupadd --gid 10001 sekmet",
        "useradd --uid 10001 --gid 10001 --no-create-home",
        "USER 10001:10001",
    ):
        if marker not in dockerfile:
            failures.append(f"Authority image non-root identity marker absent: {marker}")
    if "deploy/compose/docker-compose-authority-sso.yml" not in compose_files:
        failures.append("Authority Compose topology is not loaded")
    if release_wrapper.count("keycloak|sekmet-authority|frontend|odoo") != 2:
        failures.append("Authority target is not routed by both planned and scoped Compose executors")
    if not re.search(
        r"compose_targets=\(\s*keycloak sekmet-authority frontend odoo env-substitution backup\s*\)",
        release_wrapper,
    ):
        failures.append("Authority target is not routed by the full Compose build executor")
    if "proxy_pass http://$sekmet_authority" not in proxy or "location /authority/" not in proxy:
        failures.append("existing portal hostname does not route the Authority surface")
    if "sekmet-authority" not in json.dumps(components) or "sekmet-authority" not in json.dumps(stack):
        failures.append("component or stack topology omits Authority")

    unit = subprocess.run(
        [sys.executable, "platform/sekmet-authority-portal/test_authority.py"],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    if unit.returncode != 0 or "OK" not in unit.stderr:
        failures.append("portal policy unit tests failed")

    source_paths = set(authority_inventory.get("sourcePaths", []))
    for path in (
        "platform/sekmet-authority-portal/authority.py",
        "platform/sekmet-authority-portal/Dockerfile",
        "tools/reconcile-sekmet-authority.py",
        "tools/verify-sekmet-authority.py",
    ):
        if path not in source_paths:
            failures.append(f"Authority inventory omits source: {path}")

    if failures:
        for failure in failures:
            print(f"SEKMET_AUTHORITY_PORTAL_ERROR: {failure}")
        return 1
    digest = hashlib.sha256((ROOT / "contracts/sekmet-iam/manifest.json").read_bytes()).hexdigest()
    print(
        f"SEKMET_AUTHORITY_PORTAL=PASS collections={len(collections)} "
        f"manifest_sha256={digest}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
