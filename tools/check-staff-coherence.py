#!/usr/bin/env python3
"""Every workspace has staff, and every staff workplace exists.

The hospital's basic promise is that its staff can work. That promise breaks in
two directions, and both have already happened here:

  * A workspace is assembled and nobody can work in it. The inpatient ward and
    bed management shipped with no collection whose workplace they are, so the
    only actor who could run a ward was the hospital administrator.
  * A collection points at a workplace that does not exist. A card that leads
    nowhere is worse than no card, because it reads as an entitlement.

So this refuses both. When a department is implemented - emergency, theatre,
recovery - declaring its workspace without declaring who staffs it fails here,
at contract time, instead of being discovered by a person who cannot do their
job. Leaving a workspace deliberately unstaffed stays possible, but it must be
written down with a reason rather than forgotten.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTRACTS = ROOT / "contracts/sekmet-iam"


def load(name: str) -> dict:
    return json.loads((CONTRACTS / name).read_text(encoding="utf-8"))


def main() -> int:
    applications = load("applications.json")
    access = load("access-models.json")

    declared: dict[tuple[str, str], str] = {}
    by_path: dict[tuple[str, str], str] = {}
    for app in applications["applications"]:
        for workspace in app.get("workspaces", []):
            declared[(app["id"], workspace["id"])] = workspace["path"]
            by_path[(app["id"], workspace["path"])] = workspace["id"]

    ownership = access.get("workspaceOwnership", {})
    collections_by_id = {c["id"]: c for c in access["collections"]}
    failures: list[str] = []

    # Direction 1: every collection's workplace must exist.
    claimed: set[tuple[str, str]] = set()
    for collection in access["collections"]:
        if collection.get("assignable") is not True or collection.get("status") != "active":
            continue
        workplaces = collection.get("workplaces") or []
        if not workplaces:
            failures.append(f"collection {collection['id']} declares no workplace")
            continue
        for workplace in workplaces:
            application = workplace.get("application")
            path = workplace.get("path")
            if not application or not path:
                failures.append(f"collection {collection['id']} has an incomplete workplace")
                continue
            key = (application, path)
            if key not in by_path:
                failures.append(
                    f"collection {collection['id']} works at {application}{path}, "
                    f"which no application declares as a workspace"
                )
                continue
            claimed.add((application, by_path[key]))

    # Direction 2: every declared workspace must have staff, or a recorded reason.
    for (application, workspace_id) in sorted(declared):
        if (application, workspace_id) in claimed:
            continue
        record = ownership.get(f"{application}.{workspace_id}")
        if not record:
            failures.append(
                f"workspace {application}.{workspace_id} has no staff: no collection "
                f"declares it as a workplace, and it is not recorded in "
                f"workspaceOwnership as within a workplace or deliberately unstaffed"
            )
            continue
        within = record.get("within")
        if within and within not in collections_by_id:
            failures.append(
                f"workspace {application}.{workspace_id} is recorded within "
                f"{within}, which is not a collection"
            )
        elif within:
            # "within" means reachable from a workplace its holder already has.
            # If that collection has no workplace in this application it cannot
            # reach the workspace at all, and the record is a false assurance -
            # which is what splitting the pharmacist quietly created.
            owner = collections_by_id[within]
            if application not in {w.get("application") for w in owner.get("workplaces") or []}:
                failures.append(
                    f"workspace {application}.{workspace_id} is recorded within "
                    f"{within}, which has no workplace in {application}"
                )
        elif not within and not record.get("unstaffed"):
            failures.append(
                f"workspace {application}.{workspace_id} records neither an owning "
                f"collection nor a reason for having no staff"
            )

    # Direction 3: a grant that reaches an application must declare a workplace
    # there. A collection whose access spans two systems and names a workplace in
    # only one leaves its holder with no door into the other - which is how the
    # pharmacist silently lost their Odoo workplace and the clinical
    # administrator lost their IAM one.
    inventory: dict[str, str] = {}
    for lock in sorted((CONTRACTS / "inventory").glob("*.lock.json")):
        for model in json.loads(lock.read_text(encoding="utf-8")).get("nativeAccessModels", []):
            client = (model.get("projection") or {}).get("clientId")
            if client:
                inventory[model["id"]] = client
    client_to_application = {
        app["keycloakClientId"]: app["id"]
        for app in applications["applications"]
        if app.get("keycloakClientId")
    }
    for collection in access["collections"]:
        if collection.get("assignable") is not True or collection.get("status") != "active":
            continue
        reached = {
            client_to_application[inventory[grant]]
            for grant in collection["grants"]
            if grant in inventory and inventory[grant] in client_to_application
        }
        declared_here = {w.get("application") for w in collection.get("workplaces") or []}
        for application in sorted(reached - declared_here):
            failures.append(
                f"collection {collection['id']} grants access to {application} "
                f"but declares no workplace there"
            )

    # Direction 4: staff must be able to do the job once they arrive. A
    # workplace that exists, is staffed and is reachable still fails its purpose
    # if its holder cannot work there - the outpatient clerk could book a
    # patient and not take their payment, and every earlier check passed.
    #
    # An OpenMRS requirement names a privilege; every other system names the
    # native role the work runs under. A staffed workspace that declares nothing
    # is itself a failure, because a requirement nobody wrote down is a
    # requirement nobody checks.
    import csv as _csv

    privileges: dict[str, set[str]] = {}
    roles_csv = ROOT / "ozone/ozone/distro/configs/openmrs/initializer_config/roles/roles.csv"
    if roles_csv.is_file():
        for row in _csv.DictReader(roles_csv.open(encoding="utf-8")):
            privileges[row["Role name"]] = {
                item.strip() for item in row["Privileges"].split(";") if item.strip()
            }

    native_name: dict[str, str] = {}
    for lock in sorted((CONTRACTS / "inventory").glob("*.lock.json")):
        for model in json.loads(lock.read_text(encoding="utf-8")).get("nativeAccessModels", []):
            native_name[model["id"]] = model.get("name", "")

    required_by: dict[tuple[str, str], list[str]] = {}
    for app in applications["applications"]:
        for workspace in app.get("workspaces", []):
            if workspace.get("requires"):
                required_by[(app["id"], workspace["id"])] = workspace["requires"]

    for collection in access["collections"]:
        if collection.get("assignable") is not True or collection.get("status") != "active":
            continue
        roles_held = {native_name.get(grant, "") for grant in collection["grants"]}
        privileges_held: set[str] = set()
        for role in roles_held:
            privileges_held |= privileges.get(role, set())
        capability = roles_held | privileges_held
        for workplace in collection.get("workplaces") or []:
            application = workplace.get("application")
            workspace_id = by_path.get((application, workplace.get("path")))
            if workspace_id is None:
                continue
            if application == "launcher" and workspace_id == "staff-home" and not collection["grants"]:
                # A department-only job has an authenticated staff identity,
                # not a native application permission to prove here.
                continue
            needed = required_by.get((application, workspace_id))
            # A screen states what it takes to open it. What a person does once
            # inside is a fact about the job, not about the screen: the front
            # desk books anyone with anyone and takes the fee, while the doctor
            # moves his own slots. Holding both to the screen's own requirement
            # made it the union of everybody's job, which is how a doctor came
            # to "need" a cash drawer to look at his clinic list.
            also = workplace.get("alsoRequires") or []
            for item in also:
                if item not in capability:
                    failures.append(
                        f"collection {collection['id']} works at "
                        f"{application}.{workspace_id} but lacks {item!r}, "
                        f"which its job there requires"
                    )
            if needed is None:
                failures.append(
                    f"workspace {application}.{workspace_id} is staffed by "
                    f"{collection['id']} but declares no requirements, so nothing "
                    f"checks whether its holder can do the job"
                )
                continue
            # A requirement satisfied by any one of several equivalent native
            # roles - a workspace two collections share at different authority.
            if any(item in capability for item in needed) and len(needed) > 1 and application != "openmrs":
                continue
            for item in needed:
                if item not in capability:
                    failures.append(
                        f"collection {collection['id']} works at "
                        f"{application}.{workspace_id} but lacks {item!r}, "
                        f"which that workspace requires"
                    )

    # The Odoo SSO adapter resolves native Home Actions from declared desk IDs.
    # Keep its small native-action lookup aligned with the one IAM registry.
    import ast as _ast

    sso_source = ROOT / "erp/odoo-sso-user-roles/models/res_users.py"
    tree = _ast.parse(sso_source.read_text(encoding="utf-8"))
    action_nodes = [node.value for node in tree.body if isinstance(node, _ast.Assign)
                    and any(isinstance(target, _ast.Name) and target.id == "ODOO_WORKSPACE_ACTIONS"
                            for target in node.targets)]
    if len(action_nodes) != 1:
        failures.append("Odoo SSO has no single declared workplace Home Action lookup")
    else:
        actions = _ast.literal_eval(action_nodes[0])
        odoo = next(item for item in applications["applications"] if item["id"] == "odoo")
        odoo_desks = {item["id"]: item["path"] for item in odoo["workspaces"]}
        for desk, action in actions.items():
            if odoo_desks.get(desk) != f"/web#action={action}":
                failures.append(f"Odoo Home Action for {desk} differs from its declared workplace")
        for application, desk in claimed:
            if application == "odoo" and desk not in actions:
                failures.append(f"staffed Odoo workplace {desk} has no native Home Action")

    # Direction 6: O3's own home route must agree with the contract.
    #
    # The launcher card opens a declared workplace directly, so a person who
    # arrives that way lands where the contract says. Inside the application
    # they can still reach /home, which redirects by first match over the
    # session's role array - arbitrary for anyone holding more than one role,
    # and the reason the clinical administrator used to land somewhere nobody
    # chose. defaultDashboardPerRole is O3's own mechanism for deciding that,
    # and it was unset, so the package default sent almost everyone to the
    # check-in queue.
    #
    # It lives in four standalone deployment variants, which would be four
    # unowned copies of a fact the contract already states. This derives the
    # map from the contract and requires every variant to match it exactly.
    import glob as _glob

    role_by_grant: dict[str, str] = {}
    for lock in sorted((CONTRACTS / "inventory").glob("*.lock.json")):
        for model in json.loads(lock.read_text(encoding="utf-8")).get("nativeAccessModels", []):
            projection = model.get("projection") or {}
            if projection.get("clientId") == "sekmet-clinical":
                role_by_grant[model["id"]] = projection["roleName"]

    home_prefix = "/openmrs/spa/home/"
    expected: dict[str, str] = {}
    for collection in access["collections"]:
        if collection.get("assignable") is not True or collection.get("status") != "active":
            continue
        here = [w for w in collection.get("workplaces") or [] if w.get("application") == "openmrs"]
        if not here or not str(here[0].get("path", "")).startswith(home_prefix):
            continue
        dashboard = here[0]["path"][len(home_prefix):]
        for grant in collection["grants"]:
            if grant in role_by_grant:
                expected[role_by_grant[grant]] = dashboard

    for config in sorted(_glob.glob(str(ROOT / "ozone/ozone/distro/configs/openmrs/frontend_config/ozone-frontend-config*.json"))):
        name = Path(config).name
        variant = json.loads(Path(config).read_text(encoding="utf-8"))
        actual = (variant.get("@openmrs/esm-home-app") or {}).get("defaultDashboardPerRole")
        if actual is None:
            failures.append(
                f"{name} does not set defaultDashboardPerRole, so O3 sends staff "
                f"to its own fallback instead of the workplace the contract declares"
            )
        elif actual != expected:
            failures.append(
                f"{name} defaultDashboardPerRole disagrees with the declared "
                f"workplaces: expected {expected}, found {actual}"
            )

    # A recorded exemption must refer to something real.
    for key in sorted(ownership):
        application, _, workspace_id = key.partition(".")
        if (application, workspace_id) not in declared:
            failures.append(f"workspaceOwnership names {key}, which no application declares")

    for failure in failures:
        print(f"STAFF_COHERENCE=FAIL {failure}", file=sys.stderr)
    if failures:
        print(f"STAFF_COHERENCE=FAIL failures={len(failures)}", file=sys.stderr)
        return 1
    print(
        f"STAFF_COHERENCE=PASS workspaces={len(declared)} staffed={len(claimed)} "
        f"recorded={len(ownership)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
