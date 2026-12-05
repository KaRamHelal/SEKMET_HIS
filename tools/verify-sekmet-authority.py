#!/usr/bin/env python3
"""Read-only runtime verification for the Keycloak-owned Authority surface."""

from __future__ import annotations

import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path


def request(url: str, token: str = ""):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=10) as response:
        raw = response.read()
        return json.loads(raw) if raw else None


def expect_denied(url: str, token: str) -> None:
    try:
        request(url, token)
    except urllib.error.HTTPError as exc:
        if exc.code == 403:
            return
        raise RuntimeError(f"expected HTTP 403, received HTTP {exc.code}: {url}") from exc
    raise RuntimeError(f"protected Authority target was accessible: {url}")


def exact_group(base: str, name: str, path: str, token: str) -> dict:
    query = urllib.parse.urlencode({
        "search": name,
        "exact": "true",
        "briefRepresentation": "false",
        "populateHierarchy": "false",
        "max": "2",
    })
    groups = request(f"{base}/admin/realms/sekmet/groups?{query}", token)
    matches = [group for group in groups if group.get("name") == name and group.get("path") == path]
    if len(matches) != 1:
        raise RuntimeError(f"Authority exact group visibility failed: {path}")
    return matches[0]


def client_token(base: str, client_id: str, client_secret: str) -> str:
    data = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": client_id, "client_secret": client_secret}).encode()
    token_request = urllib.request.Request(f"{base}/realms/sekmet/protocol/openid-connect/token", data=data, method="POST")
    with urllib.request.urlopen(token_request, timeout=10) as response:
        return json.loads(response.read())["access_token"]


def main() -> int:
    base = os.getenv("KEYCLOAK_INTERNAL_URL", "http://keycloak:8080").rstrip("/")
    secret = os.getenv("KEYCLOAK_ADMIN_SA_CLIENT_SECRET", "")
    if not secret:
        raise RuntimeError("KEYCLOAK_ADMIN_SA_CLIENT_SECRET is required")
    token = client_token(base, "keycloak-admin-sa", secret)
    realm = request(f"{base}/admin/realms/sekmet", token)
    if (realm.get("adminEventsEnabled") is not True
            or realm.get("adminEventsDetailsEnabled") is not True
            or realm.get("attributes", {}).get("adminEventsExpiration") != "2592000"):
        raise RuntimeError("bounded Keycloak admin-event retention readback failed")
    clients = request(f"{base}/admin/realms/sekmet/clients?clientId=sekmet-authority", token)
    if (len(clients) != 1 or clients[0].get("serviceAccountsEnabled") is not True
            or clients[0].get("fullScopeAllowed") is not False):
        raise RuntimeError("Authority client readback failed")
    realm_management_clients = request(f"{base}/admin/realms/sekmet/clients?clientId=realm-management", token)
    if len(realm_management_clients) != 1:
        raise RuntimeError("realm-management client readback failed")
    scoped_roles = request(
        f"{base}/admin/realms/sekmet/clients/{clients[0]['id']}/scope-mappings/clients/{realm_management_clients[0]['id']}",
        token,
    )
    runtime_realm_roles = {"query-users", "query-groups", "query-clients", "view-events"}
    if {role["name"] for role in scoped_roles} != runtime_realm_roles:
        raise RuntimeError("Authority client scope mapping is not exact")
    authority_roles = request(
        f"{base}/admin/realms/sekmet/clients/{clients[0]['id']}/roles?max=500",
        token,
    )
    runtime_roles = [role for role in authority_roles if role["name"] == "sekmet-authority-runtime"]
    if len(runtime_roles) != 1:
        raise RuntimeError("Authority runtime service-account role is not exact")
    authority_scoped_roles = request(
        f"{base}/admin/realms/sekmet/clients/{clients[0]['id']}/scope-mappings/clients/{clients[0]['id']}",
        token,
    )
    if {role["name"] for role in authority_scoped_roles} != {"sekmet-authority-runtime"}:
        raise RuntimeError("Authority runtime role scope mapping is not exact")
    client_secret = request(f"{base}/admin/realms/sekmet/clients/{clients[0]['id']}/client-secret", token)["value"]
    authority_token = client_token(base, "sekmet-authority", client_secret)
    padded = authority_token.split(".")[1] + "==="
    claims = json.loads(base64.urlsafe_b64decode(padded).decode())
    token_roles = set(claims.get("resource_access", {}).get("realm-management", {}).get("roles", []))
    if token_roles != runtime_realm_roles:
        raise RuntimeError(f"Authority runtime token role set is not exact: {sorted(token_roles)}")
    authority_token_roles = set(claims.get("resource_access", {}).get("sekmet-authority", {}).get("roles", []))
    if authority_token_roles != {"sekmet-authority-runtime"}:
        raise RuntimeError(f"Authority private runtime role set is not exact: {sorted(authority_token_roles)}")
    expected_clients = {
        "sekmet-analytics",
        "sekmet-authority",
        "sekmet-clinical",
        "sekmet-erp",
        "sekmet-laboratory",
        "sekmet-pacs",
    }
    visible_clients = request(f"{base}/admin/realms/sekmet/clients?max=500", authority_token)
    visible_client_ids = {client.get("clientId") for client in visible_clients}
    if visible_client_ids != expected_clients:
        raise RuntimeError(f"Authority approved client visibility is not exact: {sorted(visible_client_ids)}")
    ordinary_users = request(f"{base}/admin/realms/sekmet/users?max=1", authority_token)
    if not isinstance(ordinary_users, list):
        raise RuntimeError("Authority service account cannot query ordinary users")
    events = request(f"{base}/admin/realms/sekmet/admin-events?max=1", authority_token)
    if not isinstance(events, list):
        raise RuntimeError("Authority service account cannot read bounded admin events")
    service_user = request(
        f"{base}/admin/realms/sekmet/clients/{clients[0]['id']}/service-account-user", token,
    )
    recent = request(
        f"{base}/admin/realms/sekmet/admin-events?resourceTypes=USER&resourceTypes=GROUP&max=200&direction=desc",
        token,
    )
    if not isinstance(recent, list):
        raise RuntimeError("native delegated Admin Event query is unavailable")
    delegated = []
    for event in recent:
        details = event.get("details") or {}
        if not isinstance(details, dict) or not details.get("sekmet.delegatedActorId"):
            continue
        delegated.append(event)
        if (not details.get("sekmet.delegatedActorUsername")
                or not details.get("sekmet.correlationId")
                or details.get("sekmet.outcome") != "success"
                or (event.get("authDetails") or {}).get("userId") != service_user.get("id")
                or not event.get("resourcePath") or not event.get("operationType")
                or event.get("error") or event.get("representation")):
            raise RuntimeError("delegated Admin Event actor, action, outcome or data minimization readback failed")
        try:
            if str(uuid.UUID(details["sekmet.correlationId"], version=4)) != details["sekmet.correlationId"]:
                raise ValueError("noncanonical correlation")
            if str(uuid.UUID(event.get("id", ""), version=4)) != event.get("id"):
                raise ValueError("noncanonical event nonce")
        except (ValueError, TypeError) as exc:
            raise RuntimeError("delegated Admin Event UUID readback failed") from exc
    if delegated:
        oldest = min(event.get("time", 0) for event in delegated)
        for event in recent:
            if ((event.get("authDetails") or {}).get("userId") == service_user.get("id")
                    and event.get("time", 0) >= oldest
                    and not (event.get("details") or {}).get("sekmet.delegatedActorId")):
                raise RuntimeError("recent Authority mutation lacks delegated human attribution")
    print(f"SEKMET_DELEGATED_AUDIT_READBACK=PASS events={len(delegated)}")
    visible_users = request(f"{base}/admin/realms/sekmet/users?max=100", authority_token)
    direct_user = next((user for user in visible_users if not user.get("username", "").startswith("service-account-")), None)
    if not direct_user:
        raise RuntimeError("Authority service account cannot resolve an ordinary user for role readback")
    request(f"{base}/admin/realms/sekmet/users/{direct_user['id']}", authority_token)
    for client in visible_clients:
        request(
            f"{base}/admin/realms/sekmet/users/{direct_user['id']}/role-mappings/clients/{client['id']}/composite",
            authority_token,
        )
    authority_groups = request(
        f"{base}/admin/realms/sekmet/groups?briefRepresentation=false&max=500",
        authority_token,
    )
    authority_root = next((group for group in authority_groups if group["name"] == "sekmet"), None)
    if not authority_root:
        raise RuntimeError("Authority service account cannot view the SEKMET group root")
    request(f"{base}/admin/realms/sekmet/groups/{authority_root['id']}", authority_token)
    authority_system = exact_group(base, "system-collections", "/sekmet/system-collections", authority_token)
    exact_group(base, "local-access-models", "/sekmet/local-access-models", authority_token)
    groups = request(f"{base}/admin/realms/sekmet/groups?briefRepresentation=false&max=500", token)
    root = next((group for group in groups if group["name"] == "sekmet"), None)
    if not root:
        raise RuntimeError("SEKMET group root is absent")
    children = request(f"{base}/admin/realms/sekmet/groups/{root['id']}/children?briefRepresentation=false&max=500", token)
    branches = {group["name"]: group for group in children}
    if set(branches) != {"system-collections", "local-access-models", "protected-profiles"}:
        raise RuntimeError("SEKMET group branch readback is not exact")
    supplied = request(f"{base}/admin/realms/sekmet/groups/{branches['system-collections']['id']}/children?briefRepresentation=false&max=500", token)
    access = json.loads((Path(__file__).resolve().parents[1] / "contracts/sekmet-iam/access-models.json").read_text(encoding="utf-8"))
    expected = sorted(collection["id"] for collection in access["collections"] if collection.get("assignable") is True and collection.get("status") == "active")
    if len(supplied) != len(expected):
        raise RuntimeError("the supplied collection groups were not read back in full")
    assignable = sorted(group["name"] for group in supplied if group.get("attributes", {}).get("sekmet.assignable") == ["true"])
    if assignable != expected:
        raise RuntimeError(f"unexpected assignable collection set: {assignable}")
    authority_supplied = request(
        f"{base}/admin/realms/sekmet/groups/{authority_system['id']}/children?briefRepresentation=false&max=500",
        authority_token,
    )
    if sorted(group["name"] for group in authority_supplied) != expected:
        raise RuntimeError("Authority runtime cannot view the exact supplied collection children")
    protected_query = urllib.parse.urlencode({"search": "protected-profiles", "exact": "true", "max": "2"})
    if request(f"{base}/admin/realms/sekmet/groups?{protected_query}", authority_token):
        raise RuntimeError("Authority runtime can discover the protected profile branch")
    expect_denied(
        f"{base}/admin/realms/sekmet/groups/{branches['protected-profiles']['id']}",
        authority_token,
    )
    with urllib.request.urlopen("http://sekmet-authority:8080/healthz", timeout=5) as response:
        if response.read().decode().strip() != "SEKMET_AUTHORITY=OK":
            raise RuntimeError("Authority health evidence marker is absent")
    print(
        f"SEKMET_AUTHORITY_RUNTIME=PASS clients=1 groups={len(supplied)} "
        f"assignable={len(assignable)} protected=denied query_roles=4 "
        f"runtime_role=present admin_events=allowed user_query=allowed "
        f"client_query=allowed approved_clients=6 role_readback_clients=6 "
        f"managed_root_view=allowed managed_children={len(authority_supplied)}"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, urllib.error.URLError, json.JSONDecodeError) as exc:
        print(f"SEKMET_AUTHORITY_RUNTIME_ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
