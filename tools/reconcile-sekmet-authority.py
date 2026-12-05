#!/usr/bin/env python3
"""Reconcile the manifest-owned SEKMET Keycloak organization and FGAP policy."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
IAM = ROOT / "contracts/sekmet-iam"
REALM = "sekmet"
CLIENT_ID = "sekmet-authority"
BRANCHES = ("system-collections", "local-access-models", "protected-profiles")
MODEL_ATTRIBUTE_PREFIX = "sekmet.model."
WORKPLACE_ATTRIBUTE = "sekmet.workplace"
# A retired supplied collection and the collection that absorbed it. Retained
# realms still hold the retired group; it is folded into its successor here.
RETIRED_COLLECTIONS = {"pharmacy-counter": "pharmacist"}  # HIS-0025-D-34


class ReconcileError(RuntimeError):
    pass


def load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ReconcileError(f"object required: {path}")
    return value


def canonical_digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def inventory_index() -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    applications = load(IAM / "applications.json")["applications"]
    for application in applications:
        inventory = load(IAM / application["inventory"])
        for model in inventory.get("nativeAccessModels", []):
            result[model["id"]] = {**model, "applicationId": application["id"]}
    return result


def projection(collection: dict[str, Any], models: dict[str, dict[str, Any]]) -> dict[str, list[str]]:
    if collection.get("status") != "active" or collection.get("assignable") is not True:
        return {}
    result: dict[str, set[str]] = {}
    for grant in collection["grants"]:
        model = models[grant]
        if model.get("status") != "active" or model.get("assignable") is not True:
            raise ReconcileError(f"active collection contains nonassignable native model: {grant}")
        projection = model.get("projection")
        if not isinstance(projection, dict) or set(projection) != {"clientId", "roleName"}:
            raise ReconcileError(f"active collection has no exact schema-owned projection: {grant}")
        if projection["roleName"] != model["name"]:
            raise ReconcileError(f"projection changes the canonical native role name: {grant}")
        result.setdefault(projection["clientId"], set()).add(projection["roleName"])
    if not result and collection["grants"]:
        raise ReconcileError(f"active collection projects no native application role: {collection['id']}")
    return {client: sorted(roles) for client, roles in sorted(result.items())}


def desired() -> dict[str, Any]:
    access = load(IAM / "access-models.json")
    models = inventory_index()
    groups = []
    for collection in access["collections"]:
        groups.append({
            "name": collection["id"],
            "attributes": {
                "sekmet.kind": ["supplied"],
                "sekmet.label.en": [collection["label"]["en"]],
                "sekmet.label.ar": [collection["label"]["ar"]],
                "sekmet.status": [collection["status"]],
                "sekmet.assignable": ["true" if collection.get("assignable") is True else "false"],
                "sekmet.managed": ["true"],
            },
            "clientRoles": projection(collection, models),
        })
    return {
        "schemaVersion": 1,
        "realm": REALM,
        "client": CLIENT_ID,
        "root": "sekmet",
        "branches": list(BRANCHES),
        "systemCollections": groups,
        "protectedProfiles": [profile["id"] for profile in access["protectedProfiles"]],
        "fineGrainedAdmin": {
            "serviceAccountRole": "sekmet-authority-runtime",
            "serviceAccountPolicy": "sekmet-authority-runtime-role",
            "queryRoles": ["query-users", "query-groups", "query-clients", "view-events"],
            "forbiddenRealmManagementRoles": ["realm-admin", "manage-users"],
            "userScopes": ["view", "manage", "reset-password", "manage-group-membership"],
            "managedRootScopes": ["view"],
            "managedSystemScopes": ["view", "view-members", "manage-members", "manage-membership"],
            "managedLocalScopes": ["view", "manage", "view-members", "manage-members", "manage-membership"],
            "approvedClientScopes": ["view"],
            "roleScopes": ["map-role"],
            "protectedTargetBehavior": "explicit-negative-permissions-plus-portal-denial",
        },
    }


class Admin:
    def __init__(self):
        self.base = os.getenv("KEYCLOAK_INTERNAL_URL", "http://keycloak:8080").rstrip("/")
        self.client_id = os.getenv("KEYCLOAK_RECONCILE_CLIENT_ID", "keycloak-admin-sa")
        self.client_secret = os.getenv("KEYCLOAK_ADMIN_SA_CLIENT_SECRET", "")
        if not self.client_secret:
            raise ReconcileError("KEYCLOAK_ADMIN_SA_CLIENT_SECRET is required")
        self.token = self._token()

    def request(self, method: str, path: str, body: object | None = None, expected: tuple[int, ...] = (200,)):
        headers = {"Accept": "application/json", "Authorization": f"Bearer {self.token}"}
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body, separators=(",", ":")).encode()
        request = urllib.request.Request(f"{self.base}{path}", data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                raw = response.read()
                result = json.loads(raw) if raw else None
                if response.status not in expected:
                    raise ReconcileError(f"Keycloak HTTP {response.status}: {path}")
                return result, {key.lower(): value for key, value in response.headers.items()}
        except urllib.error.HTTPError as exc:
            raise ReconcileError(f"Keycloak HTTP {exc.code} at {path}: {exc.read(512).decode('utf-8','replace')}") from exc

    def _token(self) -> str:
        data = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": self.client_id, "client_secret": self.client_secret}).encode()
        request = urllib.request.Request(f"{self.base}/realms/{REALM}/protocol/openid-connect/token", data=data, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return json.loads(response.read())["access_token"]
        except urllib.error.HTTPError as exc:
            raise ReconcileError(f"cannot authenticate reconciliation client: HTTP {exc.code}") from exc

    def admin(self, method: str, path: str, body: object | None = None, expected: tuple[int, ...] = (200,)):
        return self.request(method, f"/admin/realms/{REALM}{path}", body, expected)

    def client(self, client_id: str) -> dict[str, Any]:
        rows, _ = self.admin("GET", f"/clients?clientId={urllib.parse.quote(client_id)}")
        if len(rows) != 1:
            raise ReconcileError(f"expected one Keycloak client: {client_id}")
        return rows[0]

    def role(self, client_uuid: str, name: str) -> dict[str, Any]:
        role, _ = self.admin("GET", f"/clients/{client_uuid}/roles/{urllib.parse.quote(name, safe='')}")
        return role


def ensure_child(
    admin: Admin,
    parent_id: str | None,
    representation: dict[str, Any],
    preserve_prefixes: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Converge one managed group to its declared representation.

    Attributes are replaced, not merged, so a stale declared key cannot survive.
    `preserve_prefixes` names attributes this reconciler does not own: the saved
    combinations live on the local-access-models branch, and replacing its
    attributes wholesale erased every one of them on the second run.
    """
    if parent_id:
        rows, _ = admin.admin("GET", f"/groups/{parent_id}/children?briefRepresentation=false&max=500")
        create_path = f"/groups/{parent_id}/children"
    else:
        rows, _ = admin.admin("GET", "/groups?briefRepresentation=false&max=500")
        create_path = "/groups"
    current = next((row for row in rows if row["name"] == representation["name"]), None)
    attributes = dict(representation.get("attributes", {}))
    if current and preserve_prefixes:
        for name, values in (current.get("attributes") or {}).items():
            if name.startswith(preserve_prefixes):
                attributes[name] = values
    payload = {"name": representation["name"], "attributes": attributes}
    if current:
        admin.admin("PUT", f"/groups/{current['id']}", payload, expected=(204,))
        return {**current, **payload}
    _, headers = admin.admin("POST", create_path, payload, expected=(201,))
    identifier = headers.get("location", "").rstrip("/").rsplit("/", 1)[-1]
    if not identifier:
        raise ReconcileError(f"Keycloak did not announce created group {payload['name']}")
    return {"id": identifier, **payload}


def replace_group_roles(admin: Admin, group: dict[str, Any], desired_roles: dict[str, list[str]]) -> None:
    all_clients, _ = admin.admin("GET", "/clients?max=500")
    clients = {client["clientId"]: client for client in all_clients if client.get("clientId", "").startswith("sekmet-")}
    for client_id, client in clients.items():
        roles, _ = admin.admin("GET", f"/groups/{group['id']}/role-mappings/clients/{client['id']}")
        if roles:
            admin.admin("DELETE", f"/groups/{group['id']}/role-mappings/clients/{client['id']}", roles, expected=(204,))
    for client_id, role_names in desired_roles.items():
        client = admin.client(client_id)
        target = [admin.role(client["id"], name) for name in role_names]
        if target:
            admin.admin("POST", f"/groups/{group['id']}/role-mappings/clients/{client['id']}", target, expected=(204,))
        readback, _ = admin.admin("GET", f"/groups/{group['id']}/role-mappings/clients/{client['id']}")
        if {role["name"] for role in readback} != set(role_names):
            raise ReconcileError(f"role mapping readback failed for {group['name']}")


def retire_collections(admin: Admin, branch: dict[str, Any], system_groups: list[dict[str, Any]]) -> None:
    """Fold each retained retired collection group into its successor.

    The portal refuses a supplied group the release catalogue does not declare,
    so a retired group cannot be left behind. Its members join the successor,
    a primary desk chosen under the retired job moves with them, and the group
    is deleted.
    """
    successors = {group["name"]: group for group in system_groups}
    children, _ = admin.admin("GET", f"/groups/{branch['id']}/children?briefRepresentation=false&max=500")
    for group in children:
        successor_name = RETIRED_COLLECTIONS.get(group["name"])
        if successor_name is None:
            continue
        successor = successors[successor_name]
        members, _ = admin.admin("GET", f"/groups/{group['id']}/members?briefRepresentation=true&max=1000")
        for member in members:
            admin.admin("PUT", f"/users/{member['id']}/groups/{successor['id']}", expected=(204,))
            user, _ = admin.admin("GET", f"/users/{member['id']}")
            attributes = user.get("attributes") or {}
            desk = (attributes.get(WORKPLACE_ATTRIBUTE) or [""])[0]
            if desk.startswith(f"{group['name']}/"):
                attributes[WORKPLACE_ATTRIBUTE] = [successor_name + desk[len(group["name"]):]]
                admin.admin("PUT", f"/users/{member['id']}", {**user, "attributes": attributes}, expected=(204,))
        admin.admin("DELETE", f"/groups/{group['id']}", expected=(204,))
    remaining, _ = admin.admin("GET", f"/groups/{branch['id']}/children?briefRepresentation=false&max=500")
    if any(group["name"] in RETIRED_COLLECTIONS for group in remaining):
        raise ReconcileError("a retired supplied collection group survived reconciliation")


def retire_model_collections(names: list[str]) -> list[str]:
    return sorted({RETIRED_COLLECTIONS.get(name, name) for name in names})


def migrate_local_models(admin: Admin, branch: dict[str, Any], system_groups: list[dict[str, Any]]) -> dict[str, Any]:
    """Fold any retained local-model group into a named list on the branch.

    A saved combination is only "these supplied collections together". Creating
    a Keycloak group for it at runtime is what forced a wildcard group
    permission, whose counterbalancing deny then denied management of every
    staff member. The list carries the same meaning and creates nothing.
    """
    supplied = {group["name"] for group in system_groups}
    children, _ = admin.admin("GET", f"/groups/{branch['id']}/children?briefRepresentation=false&max=500")
    attributes = {
        name: values
        for name, values in (branch.get("attributes") or {}).items()
        if not name.startswith(MODEL_ATTRIBUTE_PREFIX)
    }
    for name, values in (branch.get("attributes") or {}).items():
        if name.startswith(MODEL_ATTRIBUTE_PREFIX):
            try:
                entry = json.loads(values[0]) if len(values) == 1 else {}
            except ValueError:
                entry = {}
            if isinstance(entry, dict) and any(item in RETIRED_COLLECTIONS for item in entry.get("collections", [])):
                entry["collections"] = retire_model_collections(entry["collections"])
                values = [json.dumps(entry, sort_keys=True)]
            attributes[name] = values
    for group in children:
        group_attributes = group.get("attributes") or {}
        if group_attributes.get("sekmet.archived") == ["true"]:
            admin.admin("DELETE", f"/groups/{group['id']}", expected=(204,))
            continue
        values = group_attributes.get("sekmet.collection.ids", [])
        names = retire_model_collections(list(filter(None, values[0].split(",")))) if len(values) == 1 else []
        if not names or any(name not in supplied for name in names):
            raise ReconcileError(f"retained local model has an unavailable source collection: {group['name']}")
        slug = model_slug(group["name"])
        attributes[MODEL_ATTRIBUTE_PREFIX + slug] = [json.dumps({"name": group["name"], "collections": names}, sort_keys=True)]
        admin.admin("DELETE", f"/groups/{group['id']}", expected=(204,))
    body = {**branch, "attributes": attributes}
    admin.admin("PUT", f"/groups/{branch['id']}", body, expected=(204,))
    readback, _ = admin.admin("GET", f"/groups/{branch['id']}")
    if (readback.get("attributes") or {}) != attributes:
        raise ReconcileError("local access-model list readback is not exact")
    remaining, _ = admin.admin("GET", f"/groups/{branch['id']}/children?briefRepresentation=false&max=500")
    if remaining:
        raise ReconcileError("local access models must not exist as Keycloak groups")
    return readback


def model_slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")[:64]
    if not slug:
        raise ReconcileError(f"local access model has no usable name: {name!r}")
    return slug


def upsert_policy(admin: Admin, client_uuid: str, policy_type: str, payload: dict[str, Any]) -> str:
    base = f"/clients/{client_uuid}/authz/resource-server/policy/{policy_type}"
    rows, _ = admin.admin("GET", base)
    current = next((row for row in rows if row.get("name") == payload["name"]), None)
    if current:
        payload = {**payload, "id": current["id"]}
        admin.admin("PUT", f"{base}/{current['id']}", payload, expected=(201,))
        return current["id"]
    created, headers = admin.admin("POST", base, payload, expected=(201, 200))
    return (created or {}).get("id") or headers.get("location", "").rstrip("/").rsplit("/", 1)[-1]


def upsert_permission(admin: Admin, client_uuid: str, payload: dict[str, Any]) -> None:
    base = f"/clients/{client_uuid}/authz/resource-server/permission/scope"
    rows, _ = admin.admin(
        "GET",
        f"{base}/search?name={urllib.parse.quote(payload['name'])}",
        expected=(200, 204),
    )
    current = rows[0] if isinstance(rows, list) and rows else rows if isinstance(rows, dict) and rows.get("id") else None
    if current:
        admin.admin("PUT", f"{base}/{current['id']}", {**payload, "id": current["id"]}, expected=(201,))
    else:
        admin.admin("POST", base, payload, expected=(201, 200))


def replace_client_scope_roles(
    admin: Admin,
    client_uuid: str,
    role_client_uuid: str,
    desired: list[dict[str, Any]],
) -> None:
    path = f"/clients/{client_uuid}/scope-mappings/clients/{role_client_uuid}"
    current, _ = admin.admin("GET", path)
    if current:
        admin.admin("DELETE", path, current, expected=(204,))
    if desired:
        admin.admin("POST", path, desired, expected=(204,))
    readback, _ = admin.admin("GET", path)
    if {role["name"] for role in readback} != {role["name"] for role in desired}:
        raise ReconcileError("Authority client scope mapping readback is not exact")


def ensure_client_role(admin: Admin, client_uuid: str, name: str) -> dict[str, Any]:
    roles, _ = admin.admin("GET", f"/clients/{client_uuid}/roles?max=500")
    if not any(role["name"] == name for role in roles):
        admin.admin("POST", f"/clients/{client_uuid}/roles", {"name": name}, expected=(201,))
    return admin.role(client_uuid, name)


def replace_user_client_roles(
    admin: Admin,
    user_id: str,
    client_uuid: str,
    desired: list[dict[str, Any]],
) -> None:
    path = f"/users/{user_id}/role-mappings/clients/{client_uuid}"
    current, _ = admin.admin("GET", path)
    if current:
        admin.admin("DELETE", path, current, expected=(204,))
    if desired:
        admin.admin("POST", path, desired, expected=(204,))
    readback, _ = admin.admin("GET", path)
    if {role["name"] for role in readback} != {role["name"] for role in desired}:
        raise ReconcileError("Authority service-account role mapping readback is not exact")


def configure_fgap(
    admin: Admin,
    root: dict[str, Any],
    branches: dict[str, dict[str, Any]],
    system_groups: list[dict[str, Any]],
    client_resources: list[str],
) -> None:
    realm, _ = admin.admin("GET", "")
    realm["adminPermissionsEnabled"] = True
    realm["adminEventsEnabled"] = True
    realm["adminEventsDetailsEnabled"] = True
    realm["eventsEnabled"] = True
    realm["eventsExpiration"] = 2592000
    realm.setdefault("attributes", {})["adminEventsExpiration"] = "2592000"
    admin.admin("PUT", "", realm, expected=(204,))
    readback, _ = admin.admin("GET", "")
    if (readback.get("adminEventsEnabled") is not True
            or readback.get("adminEventsDetailsEnabled") is not True
            or readback.get("attributes", {}).get("adminEventsExpiration") != "2592000"):
        raise ReconcileError("Keycloak admin-event retention readback did not match")
    authority = admin.client(CLIENT_ID)
    if authority.get("fullScopeAllowed") is not False:
        raise ReconcileError("Authority client must retain fullScopeAllowed=false")
    service, _ = admin.admin("GET", f"/clients/{authority['id']}/service-account-user")
    realm_management = admin.client("realm-management")
    runtime_realm_roles = {"query-users", "query-groups", "query-clients", "view-events"}
    query_roles = [admin.role(realm_management["id"], name) for name in sorted(runtime_realm_roles)]
    admin.admin("POST", f"/users/{service['id']}/role-mappings/clients/{realm_management['id']}", query_roles, expected=(204,))
    effective, _ = admin.admin("GET", f"/users/{service['id']}/role-mappings/clients/{realm_management['id']}/composite")
    names = {role["name"] for role in effective}
    if names.intersection({"realm-admin", "manage-users"}) or names != runtime_realm_roles:
        raise ReconcileError("Authority service account realm-management roles violate least privilege")
    replace_client_scope_roles(admin, authority["id"], realm_management["id"], query_roles)
    clinical = admin.client("sekmet-clinical")
    admission_roles = [admin.role(clinical["id"], name) for name in ("Hospital Administrator", "System Developer")]
    replace_client_scope_roles(admin, authority["id"], clinical["id"], admission_roles)

    runtime_role = ensure_client_role(admin, authority["id"], "sekmet-authority-runtime")
    replace_user_client_roles(admin, service["id"], authority["id"], [runtime_role])
    replace_client_scope_roles(admin, authority["id"], authority["id"], [runtime_role])

    permissions = admin.client("admin-permissions")
    policy_name = "sekmet-authority-runtime-role"
    negative_name = "sekmet-authority-protected-runtime-deny"
    role_definition = [{"id": runtime_role["id"], "required": True}]
    upsert_policy(admin, permissions["id"], "role", {"name": policy_name, "logic": "POSITIVE", "roles": role_definition})
    upsert_policy(admin, permissions["id"], "role", {"name": negative_name, "logic": "NEGATIVE", "roles": role_definition})

    system_resources = sorted({branches["system-collections"]["id"], *(group["id"] for group in system_groups)})
    protected_ids = sorted(collect_group_ids(admin, branches["protected-profiles"]["id"]) | {branches["protected-profiles"]["id"]})

    # Keycloak resolves user management through the member's group ancestry, so
    # a `manage` deny anywhere above a staff member denies managing that member.
    # Nothing here denies `manage` inside the assignable tree; the service
    # account simply never receives it, which is denial enough. The protected
    # branch keeps its deny precisely so that its members stay unwritable.
    desired: list[dict[str, Any]] = [
        {"name": "sekmet-authority-ordinary-users", "resourceType": "Users",
         "scopes": ["view", "manage", "reset-password", "manage-group-membership"],
         "policies": [policy_name], "decisionStrategy": "UNANIMOUS"},
        {"name": "sekmet-authority-root", "resourceType": "Groups", "resources": [root["id"]],
         "scopes": ["view"], "policies": [policy_name], "decisionStrategy": "UNANIMOUS"},
        {"name": "sekmet-authority-system-collections", "resourceType": "Groups", "resources": system_resources,
         "scopes": ["view", "view-members", "manage-members", "manage-membership"],
         "policies": [policy_name], "decisionStrategy": "UNANIMOUS"},
        {"name": "sekmet-authority-local-access-models", "resourceType": "Groups",
         "resources": [branches["local-access-models"]["id"]],
         "scopes": ["view", "manage"], "policies": [policy_name], "decisionStrategy": "UNANIMOUS"},
        {"name": "sekmet-authority-protected-groups-deny", "resourceType": "Groups", "resources": protected_ids,
         "scopes": ["manage", "manage-members", "manage-membership"],
         "policies": [negative_name], "decisionStrategy": "UNANIMOUS"},
    ]
    if client_resources:
        desired.append({"name": "sekmet-authority-approved-clients", "resourceType": "Clients",
                        "resources": sorted(set(client_resources)), "scopes": ["view"],
                        "policies": [policy_name], "decisionStrategy": "UNANIMOUS"})
    for payload in desired:
        upsert_permission(admin, permissions["id"], payload)
    prune_permissions(admin, permissions["id"], {payload["name"] for payload in desired})


def collect_group_ids(admin: Admin, parent_id: str | None = None) -> set[str]:
    path = f"/groups/{parent_id}/children?briefRepresentation=false&max=500" if parent_id else "/groups?briefRepresentation=false&max=500"
    groups, _ = admin.admin("GET", path)
    ids: set[str] = set()
    for group in groups:
        ids.add(group["id"])
        if group.get("subGroupCount", 0) > 0:
            ids.update(collect_group_ids(admin, group["id"]))
    return ids


def prune_permissions(admin: Admin, client_uuid: str, keep: set[str]) -> None:
    """Delete every SEKMET permission this reconciler no longer declares.

    Earlier revisions deleted one obsolete permission by name, so their residue
    survived and kept denying what current source intends to allow.
    """
    base = f"/clients/{client_uuid}/authz/resource-server/permission"
    rows, _ = admin.admin("GET", f"{base}?max=500")
    for row in rows:
        name = str(row.get("name", ""))
        if not name.startswith("sekmet-authority-") or name in keep:
            continue
        admin.admin("DELETE", f"{base}/{row['type']}/{row['id']}", expected=(204,))


def apply(plan: dict[str, Any]) -> dict[str, Any]:
    admin = Admin()
    root = ensure_child(admin, None, {"name": "sekmet", "attributes": {"sekmet.managed": ["true"]}})
    branches = {
        name: ensure_child(
            admin,
            root["id"],
            {"name": name, "attributes": {"sekmet.managed": ["true"]}},
            preserve_prefixes=(MODEL_ATTRIBUTE_PREFIX,) if name == "local-access-models" else (),
        )
        for name in BRANCHES
    }
    client_resources: list[str] = []
    system_groups: list[dict[str, Any]] = []
    for desired_group in plan["systemCollections"]:
        group = ensure_child(admin, branches["system-collections"]["id"], desired_group)
        system_groups.append(group)
        replace_group_roles(admin, group, desired_group["clientRoles"])
        for client_id in desired_group["clientRoles"]:
            client_resources.append(admin.client(client_id)["id"])
    for profile in plan["protectedProfiles"]:
        ensure_child(admin, branches["protected-profiles"]["id"], {"name": profile, "attributes": {"sekmet.protected": ["true"], "sekmet.assignable": ["false"]}})
    retire_collections(admin, branches["system-collections"], system_groups)
    branches["local-access-models"] = migrate_local_models(admin, branches["local-access-models"], system_groups)
    configure_fgap(admin, root, branches, system_groups, client_resources)
    return {"digest": canonical_digest(plan), "groups": len(plan["systemCollections"]), "readback": "exact", "fgap": "enabled"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--accept-digest")
    arguments = parser.parse_args()
    plan = desired()
    digest = canonical_digest(plan)
    if not arguments.apply:
        print(json.dumps({"candidateOnly": True, "acceptDigest": digest, "plan": plan}, ensure_ascii=False, indent=2))
        return 0
    if arguments.accept_digest != digest:
        raise ReconcileError("--apply requires the exact announced --accept-digest")
    print(json.dumps(apply(plan), sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ReconcileError, KeyError, ValueError, json.JSONDecodeError) as exc:
        print(f"SEKMET_AUTHORITY_RECONCILE_ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
