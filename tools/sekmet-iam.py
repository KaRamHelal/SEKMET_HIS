#!/usr/bin/env python3
"""Validate and operate the SEKMET organizational IAM manifest."""

from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from typing import Any


CONTRACT = Path("contracts/sekmet-iam")
ROOT_MANIFEST = CONTRACT / "manifest.json"
REQUIRED_MODULE_SURFACES = {
    "odoo-enabled-addons",
    "openmrs-o3-modules",
    "openmrs-omods",
    "senaite-local-distributions",
}
FOUNDATION_COLLECTIONS = frozenset({
    "doctor",
    "nurse",
    "pharmacist",
    "lab-manager",
    "lab-technician",
    "lab-reception-clerk",
    "registration-clerk",
    "finance-officer",
    "billing-cashier",
    "storekeeper",
    "inventory-manager",
    "procurement-officer",
    "analytics-viewer",
    "clinical-administrator",
    "radiology-technician",
    "hospital-it-clerk",
    "hospital-it-administrator",
})
ODOO_AUTHORITY_COLLECTION_GRANTS = {
    # One pharmacist dispenses against clinical prescriptions and runs the ERP
    # pharmacy stock and counter (HIS-0025-D-34).
    "pharmacist": {"openmrs.role.pharmacist", "odoo.group.pharmacist"},
    "finance-officer": {
        "odoo.group.finance-officer",
        "odoo.group.credit-control-manager",
        "odoo.group.financial-risk-manager",
    },
    "billing-cashier": {"odoo.group.billing-cashier"},
    "storekeeper": {"odoo.group.storekeeper"},
    "inventory-manager": {"odoo.group.inventory-manager"},
    "procurement-officer": {"odoo.group.procurement-officer"},
}
DEPRECATED_OPENMRS_BILLING_PRIVILEGES = frozenset({
    "Adjust Cashier Bills",
    "Approve Bill Discounts",
    "Approve Bill Refunds",
    "Complete Bill Refunds",
    "Manage Bill Discounts",
    "Manage Cashier Bills",
    "Manage Cashier Metadata",
    "Manage Cashier Timesheets",
    "Purge Cashier Bills",
    "Purge Cashier Metadata",
    "Purge Cashier Timesheets",
    "Refund Money",
    "Reprint Receipt",
    "Request Bill Refunds",
    "View Bill Discounts",
    "View Bill Refunds",
    "View Cashier Bills",
    "View Cashier Metadata",
    "View Cashier Timesheets",
})
NATIVE_CATALOGUES = {
    "openmrs": "inventory/openmrs-native.lock.json",
    "odoo": "inventory/odoo-native.lock.json",
    "senaite": "inventory/senaite-native.lock.json",
    "superset": "inventory/superset-native.lock.json",
    "orthanc": "inventory/orthanc-native.lock.json",
}


class ManifestError(RuntimeError):
    pass


def _json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ManifestError(f"cannot read JSON {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ManifestError(f"JSON root must be an object: {path}")
    return value


def _acceptance_digest(value: object) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _catalogue(application_id: str, runtime: dict[str, str], **payload: object) -> dict[str, Any]:
    return {
        "schemaVersion": 2,
        "applicationId": application_id,
        "runtime": runtime,
        **payload,
    }


def _tsv(path: Path) -> list[list[str]]:
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            return [row for row in csv.reader(handle, delimiter="\t") if row]
    except OSError as exc:
        raise ManifestError(f"cannot read runtime inventory {path}: {exc}") from exc


def _closure(root: str, edges: dict[str, set[str]]) -> list[str]:
    result: set[str] = set()
    pending = [root]
    while pending:
        current = pending.pop()
        if current in result:
            continue
        result.add(current)
        pending.extend(edges.get(current, set()))
    return sorted(result)


OPENMRS_SPECIALITY_SOURCES = (
    "platform/openmrs-content-referenceapplication-demo/configuration/backend_configuration/appointmentspecialities/specialities-core_demo.csv",
    "ozone/ozone/distro/configs/openmrs/initializer_config/appointmentspecialities/specialities-sekmet.csv",
)


def _openmrs_source_specialities(root: Path) -> list[dict[str, Any]]:
    sources = [root / relative for relative in OPENMRS_SPECIALITY_SOURCES]
    result: dict[str, dict[str, Any]] = {}
    names: set[str] = set()
    for source in sources:
        with source.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                uuid = row["Uuid"].strip()
                name = row["Name"].strip()
                if not uuid or not name or uuid in result or name in names:
                    raise ManifestError("native Appointments speciality source is ambiguous")
                result[uuid] = {"name": name, "uuid": uuid, "retired": bool(row["Void/Retire"].strip())}
                names.add(name)
    return sorted(result.values(), key=lambda item: item["name"])


def _openmrs_runtime_catalogue(path: Path, runtime: dict[str, str], candidate_roles: Path | None = None,
                               source_specialities: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    roles: dict[str, str] = {}
    privileges: set[str] = set()
    inherited: dict[str, set[str]] = defaultdict(set)
    grants: dict[str, set[str]] = defaultdict(set)
    provider_roles: list[dict[str, Any]] = []
    for row in _tsv(path):
        if row[0] == "ROLE" and len(row) == 3:
            roles[row[1]] = row[2]
        elif row[0] == "PRIV" and len(row) == 2:
            privileges.add(row[1])
        elif row[0] == "INHERIT" and len(row) == 3:
            inherited[row[1]].add(row[2])
        elif row[0] == "GRANT" and len(row) == 3:
            grants[row[1]].add(row[2])
        elif row[0] == "PROVIDER_ROLE" and len(row) == 4 and row[3] in {"0", "1"}:
            provider_roles.append({"name": row[1], "uuid": row[2], "retired": row[3] == "1"})
        else:
            raise ManifestError(f"invalid OpenMRS runtime inventory row: {row[:3]}")
    if candidate_roles is not None:
        with candidate_roles.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                name = row["Role name"]
                roles[name] = row["Uuid"] or roles.get(name, "")
                inherited[name] = set(filter(None, (item.strip() for item in row["Inherited roles"].split(";"))))
                grants[name] = set(filter(None, (item.strip() for item in row["Privileges"].split(";"))))
        runtime = {**runtime, "candidateRoleOverlay": str(candidate_roles)}
    unknown_roles = (set(inherited) | {parent for values in inherited.values() for parent in values} | set(grants)) - set(roles)
    unknown_privileges = {item for values in grants.values() for item in values} - privileges
    if unknown_roles or unknown_privileges:
        raise ManifestError("OpenMRS runtime inventory contains dangling role or privilege references")
    containers = []
    for name in sorted(roles):
        effective_roles = _closure(name, inherited)
        effective_privileges = sorted({item for role in effective_roles for item in grants.get(role, set())})
        if "System Developer" in effective_roles:
            effective_privileges = sorted(privileges)
        containers.append({
            "nativeId": name,
            "uuid": roles[name],
            "directContainers": sorted(inherited.get(name, set())),
            "directPrimitives": sorted(grants.get(name, set())),
            "effectiveContainers": effective_roles,
            "effectivePrimitives": effective_privileges,
            "nativeSuperuser": "System Developer" in effective_roles,
        })
    return _catalogue(
        "openmrs", runtime,
        lifecycle="active",
        primitiveKind="privilege",
        primitives=[{"nativeId": name} for name in sorted(privileges)],
        containerKind="role",
        implicitSessionRoles=["Anonymous", "Authenticated"],
        containers=containers,
        providerRoleClassification={
            "owner": "OpenMRS Core ProviderRole",
            "authorizationSemantics": "classification-only",
            "source": "platform/openmrs-core/api/src/main/java/org/openmrs/ProviderRole.java",
            "containers": sorted(provider_roles, key=lambda role: role["uuid"]),
        },
        **({"sourceDeclaredSpecialities": source_specialities} if source_specialities is not None else {}),
        enforcementConsumers=[
            "OpenMRS service privilege checks",
            "OpenMRS REST resources",
            "O3 privilege and role gates",
            "LegacyUI administration",
        ],
        counts={"roles": len(roles), "privileges": len(privileges), "inheritance": sum(map(len, inherited.values())), "directGrants": sum(map(len, grants.values()))},
    )


def _odoo_runtime_catalogue(path: Path, runtime: dict[str, str]) -> dict[str, Any]:
    groups: dict[str, str] = {}
    implied: dict[str, set[str]] = defaultdict(set)
    primitives: list[dict[str, Any]] = []
    by_group: dict[str, set[str]] = defaultdict(set)
    for row in _tsv(path):
        kind = row[0]
        if kind == "GROUP" and len(row) == 3:
            groups[row[1]] = row[2]
        elif kind == "IMPLIED" and len(row) == 3:
            implied[row[1]].add(row[2])
        elif kind == "ACL" and len(row) == 7:
            primitive = {"kind": "acl", "nativeId": row[1], "name": row[2], "model": row[3], "container": row[4], "crud": row[5], "active": row[6] == "1"}
            if row[6] not in {"0", "1"}:
                raise ManifestError(f"invalid Odoo ACL row: {row[:3]}")
            primitives.append(primitive)
            by_group[row[4]].add(f"acl:{row[1]}")
        elif kind == "RULE" and len(row) == 8:
            primitive = {"kind": "record-rule", "nativeId": row[1], "name": row[2], "model": row[3], "containers": [] if row[4] == "GLOBAL" else row[4].split(","), "domain": row[5], "crud": row[6], "active": row[7] == "1"}
            primitives.append(primitive)
            for group in primitive["containers"] or ["GLOBAL"]:
                by_group[group].add(f"record-rule:{row[1]}")
        elif kind == "GATE" and len(row) == 4:
            primitive = {"kind": f"{row[1]}-gate", "nativeId": row[2], "container": row[3]}
            primitives.append(primitive)
            by_group[primitive["container"]].add(f"{primitive['kind']}:{primitive['nativeId']}")
        else:
            raise ManifestError(f"invalid Odoo runtime inventory row: {row[:3]}")
    normalized: dict[str, dict[str, Any]] = {}
    for primitive in primitives:
        key = f"{primitive['kind']}:{primitive['nativeId']}"
        containers = set(primitive.pop("containers", []))
        direct_container = primitive.pop("container", None)
        if direct_container and direct_container != "GLOBAL":
            containers.add(direct_container)
        candidate = {**primitive, "containers": sorted(containers)}
        current = normalized.get(key)
        if current is None:
            normalized[key] = candidate
        else:
            comparable_current = {name: value for name, value in current.items() if name != "containers"}
            comparable_candidate = {name: value for name, value in candidate.items() if name != "containers"}
            if comparable_current != comparable_candidate:
                raise ManifestError(f"Odoo native primitive identity collision: {key}")
            current["containers"] = sorted(set(current["containers"]) | set(candidate["containers"]))
    primitives = list(normalized.values())
    referenced = set(implied) | {item for values in implied.values() for item in values}
    referenced |= {group for primitive in primitives for group in ([primitive.get("container")] if primitive.get("container") else primitive.get("containers", [])) if group != "GLOBAL"}
    if referenced - set(groups):
        raise ManifestError(f"Odoo runtime inventory references unknown groups: {sorted(referenced - set(groups))}")
    containers = []
    for native_id, name in sorted(groups.items()):
        effective = _closure(native_id, implied)
        effective_primitives = sorted(set(by_group.get("GLOBAL", set())).union(*(by_group.get(item, set()) for item in effective)))
        containers.append({"nativeId": native_id, "name": name, "directContainers": sorted(implied.get(native_id, set())), "effectiveContainers": effective, "effectivePrimitiveIds": effective_primitives})
    primitives.sort(key=lambda item: (item["kind"], item["nativeId"]))
    return _catalogue(
        "odoo", runtime, lifecycle="active", primitiveKinds=["acl", "record-rule", "menu-gate", "window-action-gate", "server-action-gate", "view-gate"],
        containerKind="res.groups", containers=containers, primitives=primitives,
        enforcementConsumers=["Odoo model ACL engine", "Odoo record-rule engine", "Odoo menu and action visibility"],
        counts={"groups": len(groups), "impliedGroups": sum(map(len, implied.values())), "primitives": len(primitives)},
    )


def _superset_runtime_catalogue(path: Path, runtime: dict[str, str]) -> dict[str, Any]:
    roles: dict[str, list[str]] = defaultdict(list)
    resources: dict[str, list[dict[str, str]]] = defaultdict(list)
    primitives: list[dict[str, Any]] = []
    for row in _tsv(path):
        if row[0] == "ROLE" and len(row) == 2:
            roles.setdefault(row[1], [])
        elif row[0] == "PERMISSION_VIEW" and len(row) == 4:
            primitive_id = f"{row[2]}|{row[3]}"
            roles[row[1]].append(primitive_id)
            primitives.append({"kind": "permission-view", "nativeId": primitive_id, "container": row[1]})
        elif row[0] in {"DATABASE", "DATASET", "DASHBOARD_ROLE", "RLS"}:
            resources[row[0].lower()].append({"nativeId": row[1], "values": row[2:]})
        else:
            raise ManifestError(f"invalid Superset runtime inventory row: {row[:3]}")
    bindings: dict[str, set[str]] = defaultdict(set)
    for primitive in primitives:
        bindings[primitive["nativeId"]].add(primitive["container"])
    primitives = [{"kind": "permission-view", "nativeId": native_id, "containers": sorted(containers)} for native_id, containers in sorted(bindings.items())]
    return _catalogue(
        "superset", runtime, lifecycle="active", containerKind="FAB role",
        containers=[{"nativeId": name, "effectivePrimitives": sorted(values)} for name, values in sorted(roles.items())],
        primitiveKind="permission-view", primitives=primitives, resources=dict(sorted(resources.items())),
        enforcementConsumers=["Flask AppBuilder security manager", "Superset datasource and dashboard access", "Superset row-level security"],
        counts={"roles": len(roles), "permissionViews": len(primitives), "permissionViewBindings": sum(map(len, roles.values())), "resources": sum(map(len, resources.values()))},
    )


def _senaite_source_catalogue(root: Path) -> dict[str, Any]:
    rolemaps = [
        root / "lab/senaite.core/src/bika/lims/profiles/default/rolemap.xml",
        root / "lab/senaite.core/src/senaite/core/profiles/default/rolemap.xml",
    ]
    roles: set[str] = set()
    assignments: list[dict[str, Any]] = []
    permissions: set[str] = set()
    for path in rolemaps:
        document = ET.parse(path).getroot()
        roles.update(item.get("name", "") for item in document.findall("./roles/role"))
        for item in document.findall("./permissions/permission"):
            name = item.get("name", "")
            permissions.add(name)
            assigned = sorted(role.get("name", "") for role in item.findall("./role"))
            roles.update(assigned)
            assignments.append({
                "source": path.relative_to(root).as_posix(),
                "nativeId": name,
                "acquired": item.get("acquire") == "True",
                "containers": assigned,
            })
    workflows = []
    workflow_paths = sorted((root / "lab/senaite.core/src/senaite/core/profiles/default/workflows").glob("*/definition.xml"))
    for path in workflow_paths:
        document = ET.parse(path).getroot()
        states = []
        for state in document.findall("./state"):
            maps = []
            for permission_map in state.findall("./permission-map"):
                name = permission_map.get("name", "")
                permissions.add(name)
                mapped_roles = sorted(item.text or "" for item in permission_map.findall("./permission-role"))
                roles.update(mapped_roles)
                maps.append({"nativeId": name, "acquired": permission_map.get("acquired") == "True", "containers": mapped_roles})
            states.append({"nativeId": state.get("state_id"), "permissionMaps": maps})
        transitions = []
        for transition in document.findall("./transition"):
            guard_roles = sorted(item.text or "" for item in transition.findall("./guard-role"))
            guard_permissions = sorted(item.text or "" for item in transition.findall("./guard-permission"))
            roles.update(guard_roles)
            permissions.update(guard_permissions)
            transitions.append({"nativeId": transition.get("transition_id"), "guardContainers": guard_roles, "guardPrimitives": guard_permissions})
        workflows.append({
            "nativeId": document.get("workflow_id"),
            "source": path.relative_to(root).as_posix(),
            "managedPrimitives": sorted(item.text or "" for item in document.findall("./permission")),
            "states": states,
            "transitions": transitions,
        })
    role_permissions: dict[str, set[str]] = defaultdict(set)
    for assignment in assignments:
        for role in assignment["containers"]:
            role_permissions[role].add(assignment["nativeId"])
    override_path = root / "lab/senaite.monkeypatches/src/senaite/monkeypatches/security.py"
    override_tree = ast.parse(override_path.read_text(encoding="utf-8"), filename=str(override_path))
    overrides = []
    for node in ast.walk(override_tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute) or node.func.attr != "manage_permission":
            continue
        if len(node.args) < 2:
            raise ManifestError("SENAITE permission override has no exact role list")
        permission = ast.literal_eval(node.args[0])
        assigned_roles = sorted(ast.literal_eval(node.args[1]))
        acquire = next((ast.literal_eval(item.value) for item in node.keywords if item.arg == "acquire"), None)
        if not isinstance(permission, str) or not all(isinstance(role, str) for role in assigned_roles) or acquire not in {0, 1, False, True}:
            raise ManifestError("SENAITE permission override is not a static native mapping")
        permissions.add(permission)
        roles.update(assigned_roles)
        for role in roles:
            role_permissions[role].discard(permission)
        for role in assigned_roles:
            role_permissions[role].add(permission)
        overrides.append({
            "source": override_path.relative_to(root).as_posix(),
            "nativeId": permission,
            "acquired": bool(acquire),
            "containers": assigned_roles,
        })
    return _catalogue(
        "senaite", {"mode": "source-and-runtime-readback-required"}, lifecycle="active",
        containerKind="Plone/SENAITE role",
        containers=[{"nativeId": role, "directPrimitives": sorted(role_permissions.get(role, set()))} for role in sorted(roles) if role],
        primitiveKind="permission",
        primitives=[{"nativeId": permission} for permission in sorted(permissions) if permission],
        acquisitionAssignments=sorted(assignments, key=lambda item: (item["nativeId"], item["source"])),
        runtimeOverrides=sorted(overrides, key=lambda item: item["nativeId"]),
        enforcementConsumers=workflows,
        counts={"roles": len([role for role in roles if role]), "permissions": len([item for item in permissions if item]), "rolemapAssignments": len(assignments), "runtimeOverrides": len(overrides), "workflows": len(workflows)},
    )


def _senaite_runtime_catalogue(
    path: Path,
    runtime: dict[str, str],
    source_catalogue: dict[str, Any],
) -> dict[str, Any]:
    roles: set[str] = set()
    permissions: set[str] = set()
    grants: dict[str, set[str]] = defaultdict(set)
    for row in _tsv(path):
        if row[0] == "ROLE" and len(row) == 2:
            roles.add(row[1])
        elif row[0] == "PERMISSION" and len(row) == 2:
            permissions.add(row[1])
        elif row[0] == "GRANT" and len(row) == 3:
            grants[row[1]].add(row[2])
        else:
            raise ManifestError(f"invalid SENAITE runtime inventory row: {row[:3]}")
    unknown_roles = set(grants) - roles
    unknown_permissions = {
        permission for values in grants.values() for permission in values
    } - permissions
    if unknown_roles or unknown_permissions:
        raise ManifestError(
            "SENAITE runtime inventory contains dangling role or permission references"
        )
    if not roles or not permissions or not grants:
        raise ManifestError("SENAITE runtime inventory is incomplete")
    source_roles = {
        item["nativeId"] for item in source_catalogue.get("containers", [])
    }
    missing_source_roles = source_roles - roles
    if missing_source_roles:
        raise ManifestError(
            f"SENAITE assembled runtime omits source-declared roles: {sorted(missing_source_roles)}"
        )
    return _catalogue(
        "senaite",
        {**runtime, "mode": "assembled-runtime-with-source-provenance"},
        lifecycle="active",
        containerKind="Plone/SENAITE role",
        containers=[
            {
                "nativeId": role,
                "directPrimitives": sorted(grants.get(role, set())),
            }
            for role in sorted(roles)
        ],
        primitiveKind="permission",
        primitives=[{"nativeId": permission} for permission in sorted(permissions)],
        sourceDeclaredContainers=source_catalogue["containers"],
        sourceDeclaredPrimitives=source_catalogue["primitives"],
        acquisitionAssignments=source_catalogue["acquisitionAssignments"],
        runtimeOverrides=source_catalogue["runtimeOverrides"],
        enforcementConsumers=source_catalogue["enforcementConsumers"],
        counts={
            "roles": len(roles),
            "permissions": len(permissions),
            "directGrants": sum(map(len, grants.values())),
            "sourceRolemapAssignments": source_catalogue["counts"]["rolemapAssignments"],
            "runtimeOverrides": source_catalogue["counts"]["runtimeOverrides"],
            "workflows": source_catalogue["counts"]["workflows"],
        },
    )


def _validate_realm_collection_groups(
    realm_source: str,
    collections: list[dict[str, Any]],
    models: dict[str, dict[str, Any]],
) -> None:
    """The realm seed restates every collection; nothing compared the two.

    Cold import and reconciliation are two paths to the same Keycloak state. The
    seed hardcodes each collection group's label, status, assignability and
    client-role composite, so a contract change that misses the seed diverges
    silently until a fresh database is imported.
    """
    for collection in collections:
        if collection.get("status") != "active" or collection.get("assignable") is not True:
            continue
        name = collection["id"]
        needle = '"name":"%s","path":"/sekmet/system-collections/%s"' % (name, name)
        lines = [line for line in realm_source.splitlines() if needle in line]
        if len(lines) != 1:
            raise ManifestError(f"realm seed omits or duplicates the collection group: {name}")
        group = lines[0]
        expected_roles: dict[str, set[str]] = {}
        for grant in collection["grants"]:
            projection = models[grant].get("projection") or {}
            expected_roles.setdefault(projection["clientId"], set()).add(projection["roleName"])
        seeded = dict(re.findall(r'"(sekmet-[a-z]+)":\s*\[([^\]]*)\]', group))
        actual_roles = {
            client: set(re.findall(r'"([^"]+)"', names))
            for client, names in seeded.items()
        }
        if actual_roles != {client: names for client, names in expected_roles.items()}:
            raise ManifestError(f"realm seed client roles differ from the contract: {name}")
        for attribute, value in (
            ("sekmet.label.en", collection["label"]["en"]),
            ("sekmet.label.ar", collection["label"]["ar"]),
            ("sekmet.status", collection["status"]),
            ("sekmet.assignable", "true"),
        ):
            if f'"{attribute}":["{value}"]' not in group:
                raise ManifestError(f"realm seed {attribute} differs from the contract: {name}")


def hospital_union(root: Path, orthanc_enabled: bool) -> set[str]:
    """Every client role the active assignable collections project.

    This is the one derivation. The profile generator, its checker and the
    identity reconciler each carried a near-verbatim copy, and they had already
    drifted from one another.
    """
    access = _json(root / CONTRACT / "access-models.json")
    applications = _json(root / CONTRACT / "applications.json")["applications"]
    models: dict[str, Any] = {}
    for application in applications:
        inventory = _json(root / CONTRACT / application["inventory"])
        for model in inventory.get("nativeAccessModels", []):
            models[model["id"]] = model
    roles: set[str] = set()
    for collection in access["collections"]:
        if collection.get("status") != "active" or collection.get("assignable") is not True:
            continue
        for grant in collection["grants"]:
            projection = models[grant]["projection"]
            if projection["clientId"] == "sekmet-pacs" and not orthanc_enabled:
                continue
            roles.add("%s|%s" % (projection["clientId"], projection["roleName"]))
    return roles


def _strip_json_comments(value: str) -> str:
    return re.sub(r"//[^\n]*", "", value)


def _orthanc_source_catalogue(root: Path) -> dict[str, Any]:
    config_path = root / "deploy/config/orthanc/permissions.json"
    config = _json(config_path)
    parser_path = root / "imaging/orthanc-authorization/Plugin/DefaultConfiguration.json"
    parser_text = parser_path.read_text(encoding="utf-8")
    routes = []
    permissions: set[str] = set()
    for method, pattern, expression in re.findall(r'\[\s*"(get|post|put|delete)"\s*,\s*"([^"]+)"\s*,\s*"([^"]*)"\s*\]', parser_text, re.IGNORECASE):
        any_of = sorted(filter(None, expression.split("|")))
        permissions.update(any_of)
        routes.append({"method": method.lower(), "pattern": pattern, "anyOfPrimitives": any_of})
    containers = []
    for name, role in sorted(config.get("roles", {}).items()):
        direct = sorted(role.get("permissions", []))
        permissions.update(direct)
        containers.append({"nativeId": name, "directPrimitives": direct, "authorizedLabels": sorted(role.get("authorized-labels", []))})
    return _catalogue(
        "orthanc", {"mode": "source-declared-active"}, lifecycle="active",
        containerKind="Orthanc authorization role", containers=containers,
        primitiveKind="route permission", primitives=[{"nativeId": item} for item in sorted(permissions)],
        enforcementConsumers=routes,
        availableLabels=sorted(config.get("available-labels", [])),
        counts={"roles": len(containers), "permissions": len(permissions), "routeRules": len(routes)},
    )


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _refresh_native_catalogues(root: Path, args: argparse.Namespace) -> dict[str, Any]:
    runtime = {"releaseId": args.release_id, "sourceRevision": args.source_revision, "capturedAt": args.captured_at}
    senaite_source = _senaite_source_catalogue(root)
    documents = {
        "openmrs": _openmrs_runtime_catalogue(args.openmrs_tsv, runtime,
                                                source_specialities=_openmrs_source_specialities(root)),
        "odoo": _odoo_runtime_catalogue(args.odoo_tsv, runtime),
        "senaite": _senaite_runtime_catalogue(args.senaite_tsv, runtime, senaite_source),
        "superset": _superset_runtime_catalogue(args.superset_tsv, runtime),
        "orthanc": _orthanc_source_catalogue(root),
    }
    if args.write:
        for application_id, document in documents.items():
            _write_json(root / CONTRACT / NATIVE_CATALOGUES[application_id], document)
    return {
        "candidateOnly": not args.write,
        "catalogues": {application_id: {"path": NATIVE_CATALOGUES[application_id], "counts": document["counts"]} for application_id, document in sorted(documents.items())},
    }


def _unique(entries: list[dict[str, Any]], key: str, label: str) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for entry in entries:
        identifier = entry.get(key)
        if not isinstance(identifier, str) or not identifier:
            raise ManifestError(f"{label} has no {key}")
        if identifier in result:
            raise ManifestError(f"duplicate {label} {identifier}")
        result[identifier] = entry
    return result


def _unique_paths(entries: object, label: str) -> set[str]:
    if not isinstance(entries, list) or not entries:
        raise ManifestError(f"{label} must be a non-empty array")
    if not all(isinstance(item, str) and item for item in entries):
        raise ManifestError(f"{label} must contain only non-empty paths")
    paths = {str(item) for item in entries}
    if len(paths) != len(entries):
        raise ManifestError(f"{label} contains duplicate paths")
    return paths


def _module_ids_from_assembly(root: Path, assembly: dict[str, Any]) -> set[str]:
    if not isinstance(assembly, dict):
        raise ManifestError("module assembly declaration must be an object")
    kind = assembly.get("kind")
    if kind == "component-lock":
        source = assembly.get("source")
        json_path = assembly.get("jsonPath")
        if not isinstance(source, str) or not isinstance(json_path, str):
            raise ManifestError("component-lock module assembly needs source and jsonPath")
        value: object = _json(root / source)
        for segment in json_path.split("."):
            if not isinstance(value, dict) or segment not in value:
                raise ManifestError(f"module assembly path does not exist: {source}#{json_path}")
            value = value[segment]
        if isinstance(value, dict):
            identifiers = list(value)
        elif isinstance(value, list):
            identifiers = value
        else:
            raise ManifestError(f"module assembly must be an array or object: {source}#{json_path}")
    else:
        raise ManifestError(f"unknown module assembly kind {kind}")
    if not all(isinstance(identifier, str) and identifier for identifier in identifiers):
        raise ManifestError("module assembly contains an empty or non-string identifier")
    if len(identifiers) != len(set(identifiers)):
        raise ManifestError("module assembly contains duplicate identifiers")
    return set(identifiers)


def _validate_module_specialties(
    root: Path,
    applications: dict[str, dict[str, Any]],
    models: dict[str, dict[str, Any]],
    model_apps: dict[str, str],
    touchpoints: dict[str, dict[str, Any]],
) -> tuple[int, int]:
    document = _json(root / CONTRACT / "module-specialties.json")
    if document.get("schemaVersion") != 1 or document.get("contractId") != "sekmet-module-specialties":
        raise ManifestError("module specialty contract identity or schemaVersion is invalid")
    surfaces = _unique(document.get("surfaces", []), "id", "module specialty surface")
    missing_surfaces = sorted(REQUIRED_MODULE_SURFACES - set(surfaces))
    if missing_surfaces:
        raise ManifestError(f"module specialty surfaces omit required boundaries: {missing_surfaces}")
    declared_models: dict[str, str] = {}
    assembled_count = 0
    for surface_id, surface in surfaces.items():
        application_id = surface.get("applicationId")
        if application_id not in applications:
            raise ManifestError(f"module specialty surface {surface_id} references unknown application {application_id}")
        assembled = _module_ids_from_assembly(root, surface.get("assembly", {}))
        if surface_id == "openmrs-omods":
            assembly_source = surface["assembly"].get("source")
            component_lock = _json(root / assembly_source)
            policies = component_lock.get("assemblies", {}).get("openmrsOmodPolicies")
            if not isinstance(policies, dict) or set(policies) != assembled:
                raise ManifestError("OpenMRS mandatory policy inventory differs from the exact assembled OMOD set")
            for module_id, policy in policies.items():
                if not isinstance(policy, dict) or policy.get("mandatory") is not False:
                    raise ManifestError(f"OpenMRS OMOD {module_id} mandatory status changed from false")
                expected_execution = "manual-only" if module_id == "referencedemodata" else None
                if policy.get("executionPolicy") != expected_execution:
                    raise ManifestError(f"OpenMRS OMOD {module_id} execution policy drift")
        specialty = _unique(surface.get("specialtyModules", []), "id", f"{surface_id} specialty module")
        delegated = surface.get("delegatedModules")
        if not isinstance(delegated, list) or not all(isinstance(item, str) and item for item in delegated):
            raise ManifestError(f"module specialty surface {surface_id} needs delegatedModules")
        if len(delegated) != len(set(delegated)):
            raise ManifestError(f"module specialty surface {surface_id} has duplicate delegated modules")
        overlap = set(specialty) & set(delegated)
        if overlap:
            raise ManifestError(f"module specialty surface {surface_id} classifies modules twice: {sorted(overlap)}")
        declared = set(specialty) | set(delegated)
        missing = sorted(assembled - declared)
        stale = sorted(declared - assembled)
        if missing:
            raise ManifestError(f"module specialty surface {surface_id} has undeclared assembled modules: {missing}")
        if stale:
            raise ManifestError(f"module specialty surface {surface_id} declares unassembled modules: {stale}")
        coverage = surface.get("modelCoverage")
        if coverage not in {"complete", "presentation-only"}:
            raise ManifestError(f"module specialty surface {surface_id} has invalid modelCoverage {coverage}")
        if coverage == "presentation-only" and specialty:
            raise ManifestError(f"presentation-only surface {surface_id} cannot claim authorization models")
        surface_models: set[str] = set()
        for module_id, module in specialty.items():
            module_models = module.get("models")
            if not isinstance(module_models, list) or not module_models:
                raise ManifestError(f"specialty module {surface_id}/{module_id} has no inventory models")
            if len(module_models) != len(set(module_models)):
                raise ManifestError(f"specialty module {surface_id}/{module_id} repeats an inventory model")
            module_touchpoints = module.get("touchpoints")
            if not isinstance(module_touchpoints, list) or not module_touchpoints:
                raise ManifestError(f"specialty module {surface_id}/{module_id} has no propagation touchpoints")
            unknown_touchpoints = sorted(set(module_touchpoints) - set(touchpoints))
            if unknown_touchpoints:
                raise ManifestError(
                    f"specialty module {surface_id}/{module_id} references unknown touchpoints {unknown_touchpoints}"
                )
            for model_id in module_models:
                if model_id not in models:
                    raise ManifestError(f"specialty module {surface_id}/{module_id} references unknown model {model_id}")
                if model_apps[model_id] != application_id:
                    raise ManifestError(
                        f"specialty module {surface_id}/{module_id} model {model_id} belongs to "
                        f"{model_apps[model_id]}, not {application_id}"
                    )
                if model_id in declared_models:
                    raise ManifestError(
                        f"native access model {model_id} is claimed by both {declared_models[model_id]} "
                        f"and {surface_id}/{module_id}"
                    )
                declared_models[model_id] = f"{surface_id}/{module_id}"
                surface_models.add(model_id)
        if coverage == "complete":
            expected_models = {model_id for model_id, owner in model_apps.items() if owner == application_id}
            missing_models = sorted(expected_models - surface_models)
            extra_models = sorted(surface_models - expected_models)
            if missing_models:
                raise ManifestError(
                    f"module specialty surface {surface_id} has unclassified native access models: {missing_models}"
                )
            if extra_models:
                raise ManifestError(
                    f"module specialty surface {surface_id} claims foreign native access models: {extra_models}"
                )
        assembled_count += len(assembled)
    return len(surfaces), assembled_count


def validate_repository(root: Path) -> dict[str, Any]:
    root = root.resolve()
    manifest = _json(root / ROOT_MANIFEST)
    if manifest.get("schemaVersion") != 3 or manifest.get("manifestId") != "sekmet-iam":
        raise ManifestError("manifest identity or schemaVersion is invalid")
    if manifest.get("status") not in {"implementation", "active"}:
        raise ManifestError("manifest status must be implementation or active")

    file_entries = _unique_paths(manifest.get("files"), "manifest files")
    required = {
        "schema.json",
        "applications.json",
        "access-models.json",
        "module-specialties.json",
        "touchpoints.json",
    }
    if not required.issubset(file_entries):
        raise ManifestError(f"manifest file list omits {sorted(required - set(file_entries))}")
    for relative in file_entries:
        path = root / CONTRACT / relative
        if not path.is_file():
            raise ManifestError(f"manifest file does not exist: {relative}")
    discovered_files = {
        path.relative_to(root / CONTRACT).as_posix()
        for path in (root / CONTRACT).rglob("*.json")
        if path != root / ROOT_MANIFEST
    }
    if file_entries != discovered_files:
        raise ManifestError(
            "manifest file list differs from contract files: "
            f"missing={sorted(discovered_files - file_entries)} "
            f"unknown={sorted(file_entries - discovered_files)}"
        )

    applications_doc = _json(root / CONTRACT / "applications.json")
    access_doc = _json(root / CONTRACT / "access-models.json")
    touchpoint_doc = _json(root / CONTRACT / "touchpoints.json")
    applications = _unique(applications_doc.get("applications", []), "id", "application")
    touchpoints = _unique(touchpoint_doc.get("touchpoints", []), "id", "touchpoint")
    if len(touchpoints) < 19:
        raise ManifestError("touchpoint ledger must contain TP01 through TP19")
    for number in range(1, 20):
        identifier = f"TP{number:02d}"
        if identifier not in touchpoints:
            raise ManifestError(f"touchpoint ledger omits {identifier}")
        for field in ("source", "hops", "consumer", "readback", "failure", "rollback"):
            if not touchpoints[identifier].get(field):
                raise ManifestError(f"{identifier} omits {field}")

    models: dict[str, dict[str, Any]] = {}
    model_apps: dict[str, str] = {}
    catalogue_containers: dict[str, dict[str, dict[str, Any]]] = {}
    # The Keycloak client each application projects into is declared by the
    # application registry, not restated here. `publicClient` is a short label
    # and must never be joined on: `lab` against the real `sekmet-laboratory`.
    expected_clients = {
        application_id: application.get("keycloakClientId")
        for application_id, application in applications.items()
    }
    for application_id, application in applications.items():
        inventory_path = application.get("inventory")
        if not isinstance(inventory_path, str) or not inventory_path.startswith("inventory/"):
            raise ManifestError(f"application {application_id} has no inventory lock")
        if inventory_path not in file_entries:
            raise ManifestError(f"manifest omits inventory lock {inventory_path}")
        inventory = _json(root / CONTRACT / inventory_path)
        if inventory.get("applicationId") != application_id:
            raise ManifestError(f"inventory identity mismatch for {application_id}")
        declared_client = application.get("keycloakClientId")
        if declared_client is not None and not str(declared_client).startswith("sekmet-"):
            raise ManifestError(f"application {application_id} declares a foreign Keycloak client")
        if any(
            model.get("assignable") is True
            for model in inventory.get("nativeAccessModels", [])
        ) and not declared_client:
            raise ManifestError(f"application {application_id} projects assignable models but declares no Keycloak client")
        if application_id in NATIVE_CATALOGUES:
            catalogue_path = inventory.get("nativeCatalogue")
            if catalogue_path != NATIVE_CATALOGUES[application_id]:
                raise ManifestError(f"{application_id} does not reference its canonical native catalogue")
            if catalogue_path not in file_entries:
                raise ManifestError(f"manifest omits native catalogue {catalogue_path}")
            catalogue = _json(root / CONTRACT / catalogue_path)
            if catalogue.get("schemaVersion") != 2 or catalogue.get("applicationId") != application_id:
                raise ManifestError(f"native catalogue identity mismatch for {application_id}")
            if application_id == "openmrs" and catalogue.get("sourceDeclaredSpecialities") != _openmrs_source_specialities(root):
                raise ManifestError("OpenMRS Appointments speciality source catalogue drift")
            containers = _unique(catalogue.get("containers", []), "nativeId", f"{application_id} native container")
            primitives = catalogue.get("primitives")
            if not isinstance(primitives, list) or not primitives:
                raise ManifestError(f"{application_id} native catalogue has no primitives")
            primitive_ids = [item.get("nativeId") for item in primitives]
            if not all(isinstance(item, str) and item for item in primitive_ids) or len(primitive_ids) != len(set(primitive_ids)):
                raise ManifestError(f"{application_id} native primitive inventory is invalid")
            catalogue_containers[application_id] = containers
        for source in inventory.get("sourcePaths", []):
            if not isinstance(source, str) or not (root / source).exists():
                raise ManifestError(f"{application_id} inventory source does not exist: {source}")
        for model in inventory.get("nativeAccessModels", []):
            model_id = model.get("id")
            if not isinstance(model_id, str) or not model_id:
                raise ManifestError(f"{application_id} has an access model without id")
            if model_id in models:
                raise ManifestError(f"duplicate native access model {model_id}")
            models[model_id] = model
            model_apps[model_id] = application_id
            native_container = model.get("nativeContainerId")
            if native_container is not None and application_id in NATIVE_CATALOGUES:
                if application_id not in catalogue_containers or native_container not in catalogue_containers[application_id]:
                    raise ManifestError(f"{model_id} references absent native container {native_container}")
            if model.get("assignable") is True:
                projection = model.get("projection")
                if not isinstance(projection, dict):
                    raise ManifestError(f"assignable model {model_id} has no projection")
                if projection.get("clientId") != expected_clients.get(application_id):
                    raise ManifestError(f"assignable model {model_id} has the wrong projection client")
                if projection.get("roleName") != model.get("name"):
                    raise ManifestError(f"assignable model {model_id} projection changes its native name")

    internal_inventory = _json(
        root / CONTRACT / applications["internal-services"]["inventory"]
    )
    if internal_inventory.get("schemaVersion") != 2:
        raise ManifestError("internal-services machine-principal schema is invalid")
    machine_principals = _unique(
        internal_inventory.get("machinePrincipals", []), "id", "machine principal"
    )
    if set(machine_principals) != {"eip"}:
        raise ManifestError("the exact eip machine principal is required")
    eip_principal = machine_principals["eip"]
    expected_machine_identity = {
        "clientId": "eip",
        "serviceAccountClientId": "eip",
        "serviceAccountUsername": "service-account-eip",
        "status": "active",
        "assignable": False,
        "portalVisible": False,
        "enabledBy": "orthanc",
        "tokenRoleSourceClientId": "sekmet-pacs",
        "tokenClaim": "realm_access.roles",
    }
    for field, expected in expected_machine_identity.items():
        if eip_principal.get(field) != expected:
            raise ManifestError(
                f"eip machine principal has invalid {field}: {eip_principal.get(field)!r}"
            )
    if eip_principal.get("grants") != ["orthanc.role.radiology-technician"]:
        raise ManifestError("eip machine principal must grant only Orthanc Radiology Technician")
    if eip_principal.get("touchpoints") != ["TP14"]:
        raise ManifestError("eip machine principal must use only TP14")
    for model_id in eip_principal["grants"]:
        model = models.get(model_id)
        if model is None or model_apps.get(model_id) != "orthanc":
            raise ManifestError(f"eip machine principal references unknown Orthanc model {model_id}")
        if model.get("status") != "active":
            raise ManifestError(f"eip machine principal references non-active model {model_id}")
        projection = model.get("projection")
        if projection != {
            "clientId": eip_principal["tokenRoleSourceClientId"],
            "roleName": model.get("name"),
        }:
            raise ManifestError("eip machine principal changes the native Orthanc role projection")
        if model.get("name") in {"Admin", "Hospital Administrator"}:
            raise ManifestError("eip machine principal receives a forbidden privileged Orthanc role")
    realm_source = (
        root / "ozone/ozone/distro/configs/keycloak/realms/sekmet-realm.json"
    ).read_text(encoding="utf-8")
    for fragment in (
        '"clientId": "eip"',
        '"username": "service-account-eip"',
        '"serviceAccountClientId": "eip"',
    ):
        if fragment not in realm_source:
            raise ManifestError(f"eip machine principal source omits {fragment}")

    expected_senaite = _senaite_source_catalogue(root)
    actual_senaite = _json(root / CONTRACT / NATIVE_CATALOGUES["senaite"])
    source_provenance = {
        "sourceDeclaredContainers": expected_senaite["containers"],
        "sourceDeclaredPrimitives": expected_senaite["primitives"],
        "acquisitionAssignments": expected_senaite["acquisitionAssignments"],
        "runtimeOverrides": expected_senaite["runtimeOverrides"],
        "enforcementConsumers": expected_senaite["enforcementConsumers"],
    }
    if any(actual_senaite.get(key) != value for key, value in source_provenance.items()):
        raise ManifestError("SENAITE native source catalogue drift")
    expected_source_counts = expected_senaite["counts"]
    actual_senaite_counts = actual_senaite.get("counts", {})
    if (
        actual_senaite_counts.get("sourceRolemapAssignments")
        != expected_source_counts["rolemapAssignments"]
        or actual_senaite_counts.get("runtimeOverrides")
        != expected_source_counts["runtimeOverrides"]
        or actual_senaite_counts.get("workflows")
        != expected_source_counts["workflows"]
    ):
        raise ManifestError("SENAITE native source catalogue count drift")
    expected_orthanc = _orthanc_source_catalogue(root)
    if _json(root / CONTRACT / NATIVE_CATALOGUES["orthanc"]) != expected_orthanc:
        raise ManifestError("Orthanc native source catalogue drift")
    openmrs_catalogue = _json(root / CONTRACT / NATIVE_CATALOGUES["openmrs"])
    openmrs_primitives = {item["nativeId"] for item in openmrs_catalogue["primitives"]}
    invented = sorted(item for item in openmrs_primitives if item.startswith("SEKMET: Place "))
    if invented:
        raise ManifestError(f"invented OpenMRS order privileges are prohibited: {invented}")
    openmrs_roles = {item["nativeId"]: item for item in openmrs_catalogue["containers"]}
    for role in ("Organizational: Doctor", "Organizational: Nurse", "Organizational: Registration Clerk", "Organizational: Pharmacist"):
        forbidden = set(openmrs_roles[role]["effectiveContainers"]) & {"Privilege Level: High", "Privilege Level: Full", "System Developer"}
        if forbidden:
            raise ManifestError(f"ordinary OpenMRS role {role} inherits protected roles {sorted(forbidden)}")
    if "Add Orders" not in openmrs_roles["Organizational: Doctor"]["effectivePrimitives"]:
        raise ManifestError("Doctor must retain native Add Orders")
    if "Add Orders" in openmrs_roles["Organizational: Nurse"]["effectivePrimitives"]:
        raise ManifestError("Nurse must not receive undifferentiated native order authority")
    hospital_admin = openmrs_roles["Hospital Administrator"]
    deprecated_hospital_roles = set(hospital_admin["effectiveContainers"]) & {"Stock Administrator"}
    deprecated_billing = set(hospital_admin["effectivePrimitives"]) & DEPRECATED_OPENMRS_BILLING_PRIVILEGES
    if deprecated_hospital_roles or deprecated_billing:
        raise ManifestError(
            "Hospital Administrator retains deprecated OpenMRS finance or stock authority: "
            f"roles={sorted(deprecated_hospital_roles)} privileges={sorted(deprecated_billing)}"
        )
    required_financial_reads = {
        "View Patient Financial Status",
        "Get ERP objects",
        "Get ChargeItemDefinition",
        "Get InventoryItem",
    }
    if not required_financial_reads <= set(hospital_admin["effectivePrimitives"]):
        raise ManifestError("Hospital Administrator lost the narrow Odoo/FHIR financial read boundary")
    pharmacist = openmrs_roles["Organizational: Pharmacist"]
    if "Inventory Dispensing" in pharmacist["effectiveContainers"]:
        raise ManifestError("Pharmacist retains deprecated OpenMRS Stock authority")
    required_dispensing = {
        "Get Medication Dispense",
        "Edit Medication Dispense",
        "Task: dispensing.create.dispense",
        "Task: dispensing.create.dispense.allowSubstitutions",
        "Task: dispensing.edit.dispense",
    }
    if not required_dispensing <= set(pharmacist["effectivePrimitives"]):
        raise ManifestError("Pharmacist lacks the native clinical medication fulfillment closure")
    forbidden_dispensing = {
        "Task: dispensing.delete.dispense",
        "Task: dispensing.delete.dispense.ifCreator",
    }
    if forbidden_dispensing & set(pharmacist["effectivePrimitives"]):
        raise ManifestError("Pharmacist has destructive native clinical medication fulfillment authority")

    collections = _unique(access_doc.get("collections", []), "id", "collection")
    if not FOUNDATION_COLLECTIONS <= set(collections):
        raise ManifestError("the supplied hospital foundation collections are required")
    departments = _unique(access_doc.get("departments", []), "id", "department")
    if not departments:
        raise ManifestError("the bilingual hospital department catalogue is required")
    declared_workspaces = {
        (application_id, workspace["path"]): workspace["id"]
        for application_id, application in applications.items()
        for workspace in application.get("workspaces", [])
    }
    for department_id, department in departments.items():
        label = department.get("label")
        if not isinstance(label, dict) or not label.get("en") or not label.get("ar"):
            raise ManifestError(f"department {department_id} needs English and Arabic labels")
    for collection_id, expected_grants in ODOO_AUTHORITY_COLLECTION_GRANTS.items():
        if set(collections[collection_id].get("grants", [])) != expected_grants:
            raise ManifestError(f"authoritative Odoo collection grant drift: {collection_id}")
    for collection_id, collection in collections.items():
        status = collection.get("status")
        if status not in {"planned", "active", "dormant", "archived"}:
            raise ManifestError(f"collection {collection_id} has invalid status {status}")
        label = collection.get("label")
        if not isinstance(label, dict) or not label.get("en") or not label.get("ar"):
            raise ManifestError(f"collection {collection_id} needs English and Arabic labels")
        if collection.get("assignmentTier", "ordinary") not in {"ordinary", "administrator"}:
            raise ManifestError(f"collection {collection_id} needs an assignment tier")
        grants = collection.get("grants")
        if not isinstance(grants, list):
            raise ManifestError(f"collection {collection_id} grants must be a list")
        if not grants and collection.get("workplaces") != [{"application": "launcher", "path": "/apps"}]:
            raise ManifestError(f"collection {collection_id} has no native grants and must use staff home only")
        allowed_departments = collection.get("departments")
        if not isinstance(allowed_departments, list) or not allowed_departments or len(allowed_departments) != len(set(allowed_departments)):
            raise ManifestError(f"collection {collection_id} needs distinct allowed departments")
        if set(allowed_departments) - set(departments):
            raise ManifestError(f"collection {collection_id} references unknown department")
        if not collection.get("workplaces"):
            raise ManifestError(f"collection {collection_id} needs a workplace")
        for workplace in collection["workplaces"]:
            if (workplace.get("application"), workplace.get("path")) not in declared_workspaces:
                raise ManifestError(f"collection {collection_id} references an undeclared workplace")
        for model_id in grants:
            if model_id not in models:
                raise ManifestError(f"collection {collection_id} references unknown model {model_id}")
            app_status = applications[model_apps[model_id]].get("lifecycle")
            if app_status == "default-off":
                raise ManifestError(f"collection {collection_id} references default-off model {model_id}")
            if status == "active" and models[model_id].get("status") != "active":
                raise ManifestError(f"active collection {collection_id} references non-active model {model_id}")
            if status == "active" and models[model_id].get("assignable") is not True:
                raise ManifestError(f"active collection {collection_id} references nonassignable model {model_id}")
            if status == "active" and not models[model_id].get("projection"):
                raise ManifestError(f"active collection {collection_id} has an unprojected grant {model_id}")
        for touchpoint in collection.get("touchpoints", []):
            if touchpoint not in touchpoints:
                raise ManifestError(f"collection {collection_id} references unknown touchpoint {touchpoint}")
        if status != "active" and collection.get("assignable") is True:
            raise ManifestError(f"non-active collection {collection_id} cannot be assignable")
        if status == "active" and collection.get("assignable") is not True:
            raise ManifestError(f"active collection {collection_id} must be assignable")
    # Runs once every grant above has been proved to resolve and project.
    _validate_realm_collection_groups(realm_source, list(collections.values()), models)
    if any(item.get("status") != "active" or item.get("assignable") is not True for item in collections.values()):
        raise ManifestError("every supplied hospital collection must be active and assignable")

    protected = _unique(access_doc.get("protectedProfiles", []), "id", "protected profile")
    overlap = set(collections) & set(protected)
    if overlap:
        raise ManifestError(f"supplied collections collide with protected profiles: {sorted(overlap)}")
    for profile_id, profile in protected.items():
        if profile.get("assignableInPortal") is not False:
            raise ManifestError(f"protected profile {profile_id} must remain portal-inassignable")

    specialty_surfaces, assembled_modules = _validate_module_specialties(
        root, applications, models, model_apps, touchpoints
    )

    documentation = _unique_paths(manifest.get("documentation"), "manifest documentation")
    for relative in documentation:
        path = root / relative
        if not relative.startswith("docs/") or not path.is_file():
            raise ManifestError(f"required documentation does not exist: {relative}")

    return {
        "applications": len(applications),
        "models": len(models),
        "collections": len(collections),
        "machinePrincipals": len(machine_principals),
        "touchpoints": len(touchpoints),
        "moduleSpecialtySurfaces": specialty_surfaces,
        "assembledModules": assembled_modules,
        "status": manifest["status"],
    }


def _collection_plan(root: Path, requested: list[str]) -> dict[str, Any]:
    validate_repository(root)
    access = _json(root / CONTRACT / "access-models.json")
    collections = _unique(access["collections"], "id", "collection")
    selected = requested or sorted(collections)
    unknown = sorted(set(selected) - set(collections))
    if unknown:
        raise ManifestError(f"unknown collections: {unknown}")
    rows = [collections[item] for item in selected]
    plan = {
        "collections": selected,
        "actionable": all(row.get("status") == "active" and row.get("assignable") is True for row in rows),
        "changes": [
            {"collection": row["id"], "status": row["status"], "grants": row["grants"]}
            for row in rows
        ],
    }
    plan["acceptDigest"] = _acceptance_digest(plan)
    return plan


def _discover(root: Path) -> dict[str, Any]:
    validate_repository(root)
    applications = _json(root / CONTRACT / "applications.json")["applications"]
    return {
        "candidateOnly": True,
        "applications": [
            {
                "id": app["id"],
                "lifecycle": app["lifecycle"],
                "inventory": app["inventory"],
            }
            for app in applications
        ],
    }


def _diff(root: Path, against: Path) -> dict[str, Any]:
    current = _json(root / CONTRACT / "access-models.json")
    previous = _json(against)
    current_ids = {entry["id"] for entry in current.get("collections", [])}
    previous_ids = {entry["id"] for entry in previous.get("collections", [])}
    return {"addedCollections": sorted(current_ids - previous_ids), "removedCollections": sorted(previous_ids - current_ids)}


def _print(value: object) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True))


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(description=__doc__)
    value.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    commands = value.add_subparsers(dest="command", required=True)
    commands.add_parser("validate")
    commands.add_parser("discover")
    projection = commands.add_parser("projection")
    projection.add_argument("--orthanc", choices=("true", "false"), default="true")
    refresh = commands.add_parser("refresh-native-catalogues")
    refresh.add_argument("--openmrs-tsv", type=Path, required=True)
    refresh.add_argument("--odoo-tsv", type=Path, required=True)
    refresh.add_argument("--senaite-tsv", type=Path, required=True)
    refresh.add_argument("--superset-tsv", type=Path, required=True)
    refresh.add_argument("--release-id", required=True)
    refresh.add_argument("--source-revision", required=True)
    refresh.add_argument("--captured-at", required=True)
    refresh.add_argument("--write", action="store_true")
    diff = commands.add_parser("diff")
    diff.add_argument("--against", type=Path, required=True)
    reconcile = commands.add_parser("reconcile")
    reconcile.add_argument("--collection", action="append", default=[])
    readback = commands.add_parser("readback")
    readback.add_argument("--runtime", action="store_true")
    readback.add_argument("--scope", choices=("live",))
    return value


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    root = args.root.resolve()
    try:
        if args.command == "validate":
            result = validate_repository(root)
            print(
                "SEKMET_IAM=PASS "
                f"applications={result['applications']} models={result['models']} "
                f"collections={result['collections']} touchpoints={result['touchpoints']}"
            )
            _print(result)
        elif args.command == "discover":
            _print(_discover(root))
        elif args.command == "projection":
            for value in sorted(hospital_union(root, args.orthanc == "true")):
                print(value)
            return 0
        elif args.command == "refresh-native-catalogues":
            _print(_refresh_native_catalogues(root, args))
        elif args.command == "diff":
            _print(_diff(root, args.against.resolve()))
        elif args.command == "reconcile":
            plan = _collection_plan(root, args.collection)
            _print(plan)
        elif args.command == "readback":
            plan = _collection_plan(root, [])
            if args.runtime:
                if not args.scope:
                    raise ManifestError("runtime readback requires --scope live")
                runtime_env = {**os.environ, "SRX_DEPLOYMENT_SCOPE": args.scope}
                subprocess.run(
                    ["bash", "tools/verify-sekmet-access-profiles.sh", "--scope", args.scope],
                    cwd=root,
                    check=True,
                    env=runtime_env,
                )
            elif args.scope:
                raise ManifestError("--scope requires --runtime")
            _print({"runtime": args.runtime, "expected": plan})
    except (ManifestError, subprocess.CalledProcessError) as exc:
        print(f"SEKMET_IAM=FAIL {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
